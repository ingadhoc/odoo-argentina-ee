##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import Command
from odoo.addons.l10n_ar_account_reports.tests.common import TestL10nArAccountReportsCommon
from odoo.tests import tagged

DATE = "2035-02-10"
# Pesos por dólar del día del pago: la última cotización que carga el escenario de
# l10n_ar_withholding (0.005 USD por peso). Con una cotización redonda los importes
# en pesos se escriben a mano y el test no repite la cuenta de la implementación.
ARS_PER_USD = 200.0


@tagged("post_install_l10n", "post_install", "-at_install")
class TestSireForeignCurrency(TestL10nArAccountReportsCommon):
    """Un pago en dólares informa en pesos los importes de los dos archivos SIRE.

    Desde 20.0 la base de la línea de retención y el total del pago están en la
    moneda del pago (o de la deuda), y la retención se informa en pesos. En el F2004
    ARCA valida que la retención no supere la base: con la base en dólares el archivo
    se rechaza.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.usd = cls.env.ref("base.USD")
        cls.usd.active = True
        cls.tax_suss = cls._sire_tax("tax_group_withholding_sire_suss", "740")
        cls.tax_foreign_profits = cls._sire_tax("tax_group_withholding_sire_foreign_profits", "001")
        cls.partner_foreign = cls.env["res.partner"].create(
            {
                "name": "Foreign Consulting LLC",
                "vat": "US998877665",
                "country_id": cls.env.ref("base.us").id,
                "street": "1200 Brickell Ave",
                "city": "Miami",
                "l10n_ar_afip_responsibility_type_id": cls.env.ref("l10n_ar.res_EXT_Prov").id,
                "sire_person_type": "J",
            }
        )

    @classmethod
    def _sire_tax(cls, group_xml_id, regime):
        """Una retención en el grupo de SIRE del archivo, copiada de la de IVA del escenario."""
        group = cls.env["account.chart.template"].with_company(cls.company_ri).ref(group_xml_id)
        tax = cls.tax_withholding_vat.copy({"name": "SIRE %s" % group_xml_id, "tax_group_id": group.id, "amount": -2.0})
        # l10n_ar_code y la secuencia no se copian: sin secuencia el pago pide el número de certificado.
        tax.write({"l10n_ar_code": regime, "withholding_sequence_id": cls.tax_wth_seq.id})
        return tax

    @classmethod
    def _usd_payment(cls, partner, tax, price_unit=1000.0):
        """Factura de proveedor sin IVA y su pago en dólares, con la retención indicada."""
        invoice = cls.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": partner.id,
                "currency_id": cls.usd.id,
                "date": DATE,
                "invoice_date": DATE,
                "l10n_latam_document_type_id": cls.env.ref("l10n_ar.dc_a_f").id,
                "l10n_latam_document_number": cls._next_document_number(),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": cls.product_a.id,
                            "price_unit": price_unit,
                            "tax_ids": [Command.set(cls.tax_21.ids)],
                        }
                    )
                ],
            }
        )
        invoice.action_post()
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
        payment.withholding_line_ids = [Command.clear(), Command.create({"tax_id": tax.id, "base_amount": price_unit})]
        payment.withholding_line_ids._compute_base_amount()
        payment.withholding_line_ids._compute_amount()
        payment.action_post()
        cls.env.flush_all()
        return invoice, payment

    def _tax_line(self, payment, tax):
        self.assertAlmostEqual(
            1 / payment.accounting_rate, ARS_PER_USD, msg="el pago tiene que valuarse a la cotización del escenario"
        )
        line = payment.move_id.line_ids.filtered(lambda x: x.tax_line_id == tax)
        self.assertEqual(len(line), 1)
        self.assertEqual(line.withholding_id.comodel_currency_id, self.usd, "la retención tiene que quedar en dólares")
        return line

    def test_f2004_informa_la_base_en_pesos(self):
        _invoice, payment = self._usd_payment(self.partner_perceived, self.tax_suss)
        line = self._tax_line(payment, self.tax_suss)
        handler = self.env["l10n_ar.sire.report.handler"]
        [record] = handler._get_sire_suss_txt_content(line)
        base = float(record[84:98])
        withheld = float(record[98:112])
        # 1000 USD de base a 200 pesos por dólar.
        self.assertEqual(base, 200000.0)
        self.assertEqual(withheld, abs(line.balance))
        self.assertLessEqual(withheld, base, "ARCA rechaza una retención mayor que la base")

    def test_f2003_informa_el_importe_del_comprobante_en_pesos(self):
        invoice, payment = self._usd_payment(self.partner_foreign, self.tax_foreign_profits)
        payment.write({"es_sire": True, "sire_codigo_alicuota": "0012"})
        line = self._tax_line(payment, self.tax_foreign_profits)
        handler = self.env["l10n_ar.sire.report.handler"]
        [record] = handler._get_sire_foreign_profits_txt_content(line)
        self.assertEqual(float(record[84:98]), invoice.amount_total * ARS_PER_USD)
