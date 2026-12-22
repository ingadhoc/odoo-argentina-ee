##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from ..models.helpers import get_payment_total_company_currency, get_withholding_base_amount
from .common import TestL10nArAccountReportsCommon

DATE = "2035-02-10"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestTxtForeignCurrency(TestL10nArAccountReportsCommon):
    """Un pago a proveedor en dólares informa la retención en pesos.

    Desde 20.0 la base y el importe de la línea de retención están en la moneda
    del pago, y los valores en pesos —los que se calculan, se certifican y se
    presentan— quedan aparte (``l10n_ar_tax``). Los archivos tienen que informar
    los de pesos: con la base en dólares el archivo sale bien formado y ningún
    control lo frena, pero declara una base mil veces menor que la real.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.usd = cls.env.ref("base.USD")
        cls.usd.active = True
        cls.payment = cls._create_usd_payment(cls.tax_withholding_earnings + cls.withholding_taxes["B"])
        cls.earnings_line = cls._tax_move_lines(cls.payment.move_id, cls.tax_withholding_earnings)
        cls.pba_line = cls._tax_move_lines(cls.payment.move_id, cls.withholding_taxes["B"])
        # Cotización con la que se valuó el pago, en formato Odoo (USD por ARS).
        cls.rate = cls.payment.accounting_rate

    @classmethod
    def _create_usd_payment(cls, taxes, price_unit=1000.0):
        """Factura de proveedor y pago en dólares, con las retenciones indicadas."""
        invoice = cls._create_invoice(date=DATE, price_unit=price_unit, move_type="in_invoice", currency_id=cls.usd.id)
        payment = (
            cls.env["account.payment"]
            .with_context(**invoice.action_register_payment()["context"])
            .create(
                {
                    "journal_id": cls.journal_bank.id,
                    "currency_id": cls.usd.id,
                    "amount": invoice.amount_total,
                    "date": DATE,
                }
            )
        )
        payment.withholding_line_ids = [Command.clear()] + [
            Command.create({"tax_id": tax.id, "base_amount": price_unit}) for tax in taxes
        ]
        payment.withholding_line_ids._compute_base_amount()
        payment.withholding_line_ids._compute_amount()
        payment.action_post()
        cls.env.flush_all()
        return payment

    def _expected_base(self, move_line):
        """La base en pesos de la retención, con la que se calculó el importe."""
        withholding = move_line.withholding_id
        self.assertEqual(withholding.comodel_currency_id, self.usd, "el escenario tiene que dejar la línea en dólares")
        self.assertNotEqual(self.rate, 1.0, "el escenario tiene que tener cotización para el dólar")
        base = withholding.l10n_ar_base_amount
        self.assertAlmostEqual(
            base,
            withholding.base_amount / self.rate,
            places=2,
            msg="la base en pesos tiene que ser la de dólares a la cotización del pago",
        )
        return base

    def test_helper_devuelve_la_base_en_pesos(self):
        """Todos los archivos leen la base por el mismo helper."""
        for line in self.earnings_line + self.pba_line:
            self.assertEqual(get_withholding_base_amount(line), self._expected_base(line))

    def test_sicore_informa_base_e_importe_del_comprobante_en_pesos(self):
        handler = self.env["l10n_ar.sicore.report.handler"]
        records = [content for *_key, content in handler._get_sicore_withholding_content(self.earnings_line)]
        self.assertEqual(len(records), 1)
        record = records[0]
        # Importe del comprobante: el total del pago, en pesos.
        self.assertEqual(
            record[28:44], "%016.2f" % self.company_ri.currency_id.round(self.payment.payment_total / self.rate)
        )
        # Base de cálculo, en pesos.
        self.assertEqual(record[52:66], "%014.2f" % self._expected_base(self.earnings_line))
        # El importe retenido ya salía del apunte, en pesos.
        self.assertEqual(record[79:93], "%014.2f" % abs(self.earnings_line.balance))

    def test_pba_informa_la_base_en_pesos(self):
        handler = self.env["l10n_ar.pba.report.handler"]
        records = handler._get_pba_alta_ret_lote_a122r_txt_content_desde_01032026(self.pba_line)
        self.assertEqual(len(records), 1)
        # La base es el último campo del registro (16 posiciones antes del CRLF).
        self.assertEqual(records[0][-18:-2], "%016.2f" % self._expected_base(self.pba_line))

    def test_caba_informa_montos_en_pesos(self):
        """En CABA otros conceptos sale por diferencia entre el total y la base:
        si uno de los dos queda en dólares, el campo mezcla monedas."""
        handler = self.env["l10n_ar.caba.report.handler"]
        total, other_taxes, taxable = handler._complete_payment_content(
            self.pba_line, 3.0, False, self.payment, self.company_ri.currency_id
        )
        self.assertEqual(taxable, self._expected_base(self.pba_line))
        # El total del pago en pesos, sin sumar las líneas de base de las retenciones del asiento.
        self.assertEqual(total, self.company_ri.currency_id.round(self.payment.payment_total / self.rate))
        self.assertEqual(other_taxes, self.company_ri.currency_id.round(total - taxable))

    def test_linea_sin_retencion_informa_base_cero(self):
        """Un apunte de impuesto sin línea de retención (un asiento manual, una
        percepción) informa base 0, como antes, en vez de romper el archivo."""
        invoice = self._create_invoice(self.tax_perception_vat, DATE)
        line = self._tax_move_lines(invoice, self.tax_perception_vat)
        self.assertTrue(line)
        self.assertFalse(line.withholding_id)
        self.assertEqual(get_withholding_base_amount(line), 0.0)

    def test_total_de_pago_en_pesos_que_cancela_deuda_en_dolares(self):
        """Un diario en pesos que paga una factura en dólares: el total del pago
        queda en dólares (la moneda de la deuda) y se informa en pesos, que son
        los que salieron del banco."""
        invoice = self._create_invoice(date=DATE, move_type="in_invoice", currency_id=self.usd.id)
        payment = (
            self.env["account.payment"]
            .with_context(**invoice.action_register_payment()["context"])
            .create({"journal_id": self.journal_bank.id, "date": DATE})
        )
        payment.withholding_line_ids = [Command.clear()]
        payment.amount = abs(invoice.amount_total_signed)
        # Cotización pactada distinta de la del día: el total se pasa a pesos con la del pago, no con la de mercado.
        payment.counterpart_rate *= 1.2
        self.assertEqual(payment.currency_id, self.company_ri.currency_id, "el pago tiene que salir en pesos")
        self.assertEqual(payment.destination_currency_id, self.usd, "la deuda tiene que quedar en dólares")
        # Al peso: no se reconstruye desde el total en dólares, que ya viene redondeado
        # a centavos de dólar y al pasarlo a pesos el redondeo se multiplica por la cotización.
        self.assertEqual(get_payment_total_company_currency(payment), payment.amount)

    def test_retencion_sin_base_en_pesos_frena_el_archivo(self):
        """Una retención en dólares con base pero sin su base en pesos (datos migrados
        incompletos, un pago sin cotización) no se puede informar: el archivo frena en
        vez de informar base 0."""
        withholding = self.pba_line.withholding_id
        withholding.l10n_ar_base_amount = 0.0
        with self.assertRaises(UserError) as error:
            get_withholding_base_amount(self.pba_line)
        self.assertIn(withholding.display_name, str(error.exception))

    def test_retencion_sin_base_en_pesos_avisa_en_castellano(self):
        """El mensaje sale traducido: el helper no es un método de un modelo y la
        traducción se resuelve por el módulo desde el que se llama."""
        self.env["res.lang"].sudo()._activate_lang("es_AR")
        self.pba_line.withholding_id.l10n_ar_base_amount = 0.0
        line = self.pba_line.with_context(lang="es_AR")
        with self.assertRaises(UserError) as error:
            get_withholding_base_amount(line)
        self.assertIn("tiene base en USD pero no en ARS", str(error.exception))

    def test_total_de_un_pago_multiple_con_deuda_en_dolares(self):
        """El pago principal de un pago múltiple tiene importe 0: el total son los pagos
        vinculados (los de sentido opuesto restan) más las retenciones, en pesos."""
        Payment = self.env["account.payment"]
        if "is_main_payment" not in Payment._fields:
            self.skipTest("l10n_ar_payment_bundle is not installed")
        self.company_ri._create_payment_bundle_journal_if_needed()
        journal = self.env["account.journal"].browse(self.company_ri._get_bundle_journal("outbound"))
        invoice = self._create_invoice(date=DATE, move_type="in_invoice", currency_id=self.usd.id)
        main = Payment.with_context(**invoice.action_register_payment()["context"]).create(
            {
                "journal_id": journal.id,
                "payment_method_line_id": journal.outbound_payment_method_line_ids.filtered(
                    lambda x: x.code == "payment_bundle"
                ).id,
                "date": DATE,
                "amount": 0.0,
            }
        )
        # Cotización pactada, 250 pesos por dólar: los vinculados en dólares la toman del principal.
        main.counterpart_rate = 1 / 250
        tax = self.withholding_taxes["B"]
        main.withholding_line_ids = [Command.clear(), Command.create({"tax_id": tax.id})]
        self.assertTrue(main.is_main_payment)
        self.assertEqual(main.destination_currency_id, self.usd)
        linked_vals = {
            "main_payment_id": main.id,
            "partner_id": main.partner_id.id,
            "partner_type": "supplier",
            "company_id": main.company_id.id,
            "journal_id": self.journal_bank.id,
            "date": DATE,
        }
        Payment.create(
            [
                {**linked_vals, "payment_type": "outbound", "currency_id": self.usd.id, "amount": 500.0},
                {**linked_vals, "payment_type": "outbound", "amount": 60000.0},
                {**linked_vals, "payment_type": "inbound", "amount": 10000.0},
            ]
        )
        main.action_post()
        line = self._tax_move_lines(main.move_id, tax)
        self.assertTrue(line.balance)
        # 500 USD a 250 pesos + 60.000 - 10.000, más lo retenido.
        expected = 175000.0 + abs(line.balance)
        self.assertAlmostEqual(get_payment_total_company_currency(main), expected, places=2)

    def test_total_con_ajuste_y_cotizacion_pactada_coincide_con_el_asiento(self):
        """El ajuste (write-off) se contabiliza a la cotización del día aunque el pago tenga
        una pactada: el total informado es la deuda que cancela el asiento."""
        invoice = self._create_invoice(date=DATE, move_type="in_invoice", currency_id=self.usd.id)
        payment = (
            self.env["account.payment"]
            .with_context(**invoice.action_register_payment()["context"])
            .create({"journal_id": self.journal_bank.id, "date": DATE})
        )
        payment.withholding_line_ids = [Command.clear()]
        payment.counterpart_rate = 1 / 250
        payment.amount = 100000.0
        payment.write_off_type_id = self.env["account.write_off.type"].create(
            {
                "name": "Ajuste (test)",
                "account_id": self.company_data["default_account_expense"].id,
                "company_ids": [Command.set(self.company_ri.ids)],
            }
        )
        payment.write_off_amount = 10.0
        payment.action_post()
        payable = payment.move_id.line_ids.filtered(lambda x: x.account_id == payment.destination_account_id)
        # 100.000 pesos más 10 USD a los 200 del día, no a los 250 pactados.
        self.assertAlmostEqual(sum(payable.mapped("balance")), 102000.0, places=2)
        self.assertAlmostEqual(get_payment_total_company_currency(payment), 102000.0, places=2)

    def test_caba_pago_menor_que_la_base_no_informa_otros_conceptos_negativos(self):
        """AGIP pide otros conceptos >= 0 y base = total - IVA - otros conceptos."""
        invoice = self._create_invoice(date=DATE, move_type="in_invoice")
        payment = (
            self.env["account.payment"]
            .with_context(**invoice.action_register_payment()["context"])
            .create({"journal_id": self.journal_bank.id, "date": DATE})
        )
        tax = self.withholding_taxes["C"]
        payment.withholding_line_ids = [Command.clear(), Command.create({"tax_id": tax.id, "base_amount": 1000.0})]
        payment.withholding_line_ids._compute_amount()
        payment.amount = 100.0
        payment.action_post()
        line = self._tax_move_lines(payment.move_id, tax)
        self.assertLess(payment.payment_total, get_withholding_base_amount(line), "el pago tiene que ser menor")
        amounts = self.env["l10n_ar.caba.report.handler"]._complete_payment_content(
            line, 2.0, False, payment, self.company_ri.currency_id
        )
        self.assertEqual(amounts, (1000.0, 0.0, 1000.0))
