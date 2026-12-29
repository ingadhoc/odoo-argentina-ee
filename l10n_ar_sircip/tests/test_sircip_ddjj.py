##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
import io
import zipfile

from odoo import Command, fields
from odoo.addons.l10n_ar_sircip.hooks import l10n_ar_sircip_uninstall_hook
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import float_round

from .common import TestSircipCommon

# 0-based positions of the DDJJ TXT fields
(
    CUIT,
    CRC,
    DATE,
    REGIME,
    RECORD,
    EXEMPT,
    JURISDICTION,
    DOC_TYPE,
    LETTER,
    POS,
    NUMBER,
    BASE,
    ALIQUOT,
    AMOUNT,
    ORIGINAL,
    REFUND_CRC,
    ABM,
) = range(17)


@tagged("post_install", "-at_install")
class TestSircipDdjj(TestSircipCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.env.ref("l10n_ar_sircip.l10n_ar_sircip_report")
        cls.handler = cls.env["l10n_ar.sircip.report.handler"]
        cls.sircar_report = cls.env.ref("l10n_ar_account_reports.l10n_ar_sircar_report")
        cls.return_type = cls.env.ref("l10n_ar_sircip.ar_sircip_iibb_return_type")
        cls.sircar_return_type = cls.env.ref("l10n_ar_account_reports.ar_sircar_iibb_return_type")

    def _options(self, report=None):
        """The month of the tests, asked to the report as the screen does."""
        return (report or self.report).get_options(
            previous_options={
                "date": {
                    "date_from": fields.Date.to_string(fields.Date.start_of(self.today, "month")),
                    "date_to": fields.Date.to_string(fields.Date.end_of(self.today, "month")),
                    "filter": "custom",
                    "mode": "range",
                },
            }
        )

    def _ddjj_rows(self):
        with zipfile.ZipFile(io.BytesIO(self.handler.sircip_txt(self._options())["file_content"])) as zip_file:
            content = zip_file.read(zip_file.namelist()[0]).decode()
        return [row.split(",") for row in content.split("\r\n") if row]

    def _rows_of(self, move, rows):
        pos, number = move.l10n_latam_document_number.split("-")
        return [row for row in rows if (row[POS], row[NUMBER]) == (str(int(pos)), str(int(number)))]

    def _report_move_lines(self, line_xmlid):
        """The move lines behind a report line, as its audit button shows them."""
        report_line = self.env.ref(line_xmlid)
        report = report_line.report_id
        options = self._options(report)
        expression = report_line.expression_ids.filtered(lambda expr: expr.label == "balance")
        move_lines = self.env["account.move.line"]
        for group_index in range(len(options["column_groups"])):
            move_lines |= move_lines.search(
                report._get_audit_line_domain(
                    report._get_column_group_options(options, group_index),
                    expression,
                    {"calling_line_dict_id": report._get_generic_line_id("account.report.line", report_line.id)},
                )
            )
        return move_lines

    def test_ddjj_zip(self):
        """The DDJJ is a ZIP with a single TXT named after the period, as the portal takes it."""
        self._sircip_invoice(self.partners["digit2"], post=True)
        self.assertIn("sircip_txt", [button.get("action_param") for button in self._options()["buttons"]])
        values = self.handler.sircip_txt(self._options())
        name = "SIRCIP_DDJJ_%s" % self.today.strftime("%Y%m")
        self.assertEqual(values["file_name"], "%s.zip" % name)
        with zipfile.ZipFile(io.BytesIO(values["file_content"])) as zip_file:
            self.assertEqual(zip_file.namelist(), ["%s.txt" % name])

    def test_ddjj_date_picked_by_hand(self):
        """Exporting before the report reloads, when the picked dates still carry time and timezone, gives the same
        records: perceptions and informative ones."""
        self._sircip_invoice(self.partners["digit2"], post=True)
        self._sircip_invoice(self.partners["letter_a"], post=True)
        options = self._options()
        expected = self.handler._sircip_get_txt_rows(options, self.company_ri.ids)
        self.assertIn("2", [row[RECORD] for row in expected])
        for key in ("date_from", "date_to"):
            options["date"][key] += "T00:00:00.000-03:00"
        self.assertEqual(self.handler._sircip_get_txt_rows(options, self.company_ri.ids), expected)

    def test_ddjj_records(self):
        """Each perception is declared with its record type, delivery jurisdiction and amount; letter A invoices
        go as informative and credit notes reference the original invoice."""
        surcharge = self._sircip_invoice(self.partners["digit2"], post=True)
        not_registered = self._sircip_invoice(self.partners["not_registered"], post=True)
        # No perception: its informative record comes from the period invoices
        letter_a = self._sircip_invoice(self.partners["letter_a"], price_unit=500.0, post=True)
        refund = surcharge._reverse_moves(
            [{"invoice_date": self.today, "l10n_latam_document_type_id": self.env.ref("l10n_ar.dc_a_nc").id}]
        )
        refund.action_post()
        rows = self._ddjj_rows()
        digit2_cuit = self.partners["digit2"].vat

        with self.subTest("fixed fields: regime 1, exempt code 0, ABM A, delivery jurisdiction and 17 fields"):
            for row in rows:
                self.assertEqual(len(row), 17)
                self.assertEqual(row[REGIME], "1")
                self.assertEqual(row[EXEMPT], "0")
                self.assertEqual(row[ABM], "A")
                self.assertEqual(row[JURISDICTION], "906")
                self.assertEqual(row[REFUND_CRC], "")
        with self.subTest("amount is base x aliquot / 100, rounded to 2"):
            for row in rows:
                expected = float_round(float(row[BASE]) * float(row[ALIQUOT]) / 100.0, precision_digits=2)
                self.assertEqual(row[AMOUNT], "%.2f" % expected)
        with self.subTest("digit 2: one type 1 and one type 5 record, with the padron CRC"):
            surcharge_rows = [row for row in self._rows_of(surcharge, rows) if row[DOC_TYPE] == "1"]
            self.assertEqual(sorted(row[RECORD] for row in surcharge_rows), ["1", "5"])
            for row in surcharge_rows:
                self.assertEqual((row[CUIT], row[CRC], row[LETTER]), (digit2_cuit, self.crc["digit2"], "A"))
        with self.subTest("not registered: type 4, no CRC"):
            (row,) = self._rows_of(not_registered, rows)
            self.assertEqual((row[CUIT], row[RECORD], row[CRC]), (self.partners["not_registered"].vat, "4", ""))
        with self.subTest("letter A: informative type 2, aliquot 0 and the invoice base"):
            (row,) = self._rows_of(letter_a, rows)
            self.assertEqual((row[RECORD], row[ALIQUOT], row[AMOUNT], row[BASE]), ("2", "0.00", "0.00", "500.00"))
        with self.subTest("credit note: the original record type, negative amounts and the original document"):
            pos, number = surcharge.l10n_latam_document_number.split("-")
            refund_rows = [row for row in rows if row[DOC_TYPE] == "102"]
            self.assertEqual(sorted(row[RECORD] for row in refund_rows), ["1", "5"])
            for row in refund_rows:
                self.assertEqual(row[CUIT], digit2_cuit)
                self.assertLess(float(row[BASE]), 0)
                self.assertLess(float(row[AMOUNT]), 0)
                self.assertEqual(row[ORIGINAL], "001A%05d%08d" % (int(pos), int(number)))
                self.assertEqual(row[CRC], self.crc["digit2"])

    def test_ddjj_delivery_jurisdiction(self):
        """The record goes with the jurisdiction of the delivery province, also for letter A in a non adhered one."""
        digit2 = self.partners["digit2"]
        salta = self._sircip_invoice(digit2, shipping=self._delivery(digit2, self.salta), post=True)
        letter_a = self.partners["letter_a"]
        corrientes = self._sircip_invoice(
            letter_a, shipping=self._delivery(letter_a, self.corrientes), price_unit=300.0, post=True
        )
        rows = self._ddjj_rows()
        self.assertEqual([(row[RECORD], row[JURISDICTION]) for row in self._rows_of(salta, rows)], [("1", "917")])
        self.assertEqual(
            [(row[RECORD], row[JURISDICTION], row[BASE]) for row in self._rows_of(corrientes, rows)],
            [("2", "905", "300.00")],
        )

    def test_ddjj_digit4(self):
        """Digit 4: its provincial perception is not declared, only the SIRCIP one."""
        partner = self.partners["digit4"]
        invoice = self._sircip_invoice(
            partner, post=True, fiscal_position=self._corrientes_fiscal_position(self._corrientes_tax(3.0))
        )
        self.assertEqual(
            [(row[RECORD], row[JURISDICTION]) for row in self._rows_of(invoice, self._ddjj_rows())],
            [("1", "905")],
        )

    def test_ddjj_credit_note_without_original(self):
        """A credit note without its original invoice is stopped, since the DDJJ would be rejected."""
        refund = self.env["account.move"].create(
            {
                "move_type": "out_refund",
                "partner_id": self.partners["digit1"].id,
                "journal_id": self.sale_journal.id,
                "invoice_date": self.today,
                "fiscal_position_id": self.fiscal_position.id,
                "invoice_line_ids": [Command.create({"product_id": self.product_iva_21.id, "price_unit": 100.0})],
            }
        )
        refund.action_post()
        with self.assertRaisesRegex(ValidationError, "original invoice"):
            self._ddjj_rows()

    def test_ddjj_without_suffered_perceptions(self):
        """SIRCIP perceptions suffered on vendor bills go to SIFERE, not to the DDJJ, not even with a purchase tax
        set with a SIRCIP record type by mistake."""
        suffered = self.env.ref("account.%s_ri_tax_percepcion_iibb_caba_sufrida" % self.company_ri.id).copy(
            {
                "name": "SIRCIP sufrida",
                "tax_group_id": self.env.ref("account.%s_tax_group_perc_sircip_suffered" % self.company_ri.id).id,
                "amount": 1.0,
            }
        )
        vat = self.env.ref("account.%s_ri_tax_vat_21_compras" % self.company_ri.id)
        misconfigured = suffered.copy({"name": "SIRCIP sufrida mal configurada", "l10n_ar_sircip_record_type": "1"})
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.partners["digit1"].id,
                "journal_id": self.company_data["default_journal_purchase"].id,
                "invoice_date": self.today,
                "l10n_latam_document_type_id": self.env.ref("l10n_ar.dc_a_f").id,
                "l10n_latam_document_number": "0001-00000101",
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": self.product_iva_21.id,
                            "price_unit": 1000.0,
                            "tax_ids": [Command.set((vat | suffered | misconfigured).ids)],
                        }
                    )
                ],
            }
        )
        bill.action_post()
        invoice = self._sircip_invoice(self.partners["digit1"], post=True)
        rows = self._ddjj_rows()
        self.assertEqual(self._rows_of(bill, rows), [])
        self.assertEqual(len(rows), len(self._rows_of(invoice, rows)))

    def test_report_ddjj_count_and_total(self):
        """The report shows the record count and total amount of the TXT, which the portal asks to type by hand:
        informative records count, and the total is the sum of field 14, not the tax balance."""
        self._sircip_invoice(self.partners["digit2"], post=True)
        self._sircip_invoice(self.partners["letter_a"], price_unit=500.0, post=True)
        rows = self._ddjj_rows()
        self.assertIn("2", [row[RECORD] for row in rows])
        lines = {line.name: line.columns[0].no_format for line in self.report._get_lines(self._options())}
        self.assertEqual(lines["DDJJ Number of Records"], len(rows))
        self.assertAlmostEqual(lines["DDJJ Total Amount"], sum(float(row[AMOUNT]) for row in rows), places=2)

    def test_ddjj_without_manual_entries(self):
        """A manual entry with a SIRCIP tax has no document to declare: it stays out of the TXT and does not stop it,
        even without a partner."""
        invoice = self._sircip_invoice(self.partners["digit1"], post=True)
        tax = invoice.line_ids.tax_line_id.filtered("l10n_ar_sircip_record_type")
        repartition = tax.invoice_repartition_line_ids.filtered(lambda line: line.repartition_type == "tax")
        entry = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": self.today,
                "journal_id": self.company_data["default_journal_misc"].id,
                "line_ids": [
                    Command.create(
                        {
                            "name": "Manual SIRCIP",
                            "account_id": self.sircip_account.id,
                            "tax_repartition_line_id": repartition.id,
                            "credit": 30.0,
                        }
                    ),
                    Command.create(
                        {
                            "name": "Counterpart",
                            "account_id": self.company_data["default_account_expense"].id,
                            "debit": 30.0,
                        }
                    ),
                ],
            }
        )
        entry.action_post()
        self.assertEqual(entry.line_ids.tax_line_id, tax)
        rows = self._ddjj_rows()
        self.assertEqual(rows, self._rows_of(invoice, rows))

    def test_closing_entry_account(self):
        """The closing entry leaves the SIRCIP debt in the account of the other gross income agent returns, not in
        the payable one of the partner."""
        invoice = self._sircip_invoice(self.partners["digit2"], post=True)
        sircip_lines = invoice.line_ids.filtered("tax_line_id.l10n_ar_sircip_record_type")
        tax_return = self.env["account.return"].create(
            {
                "name": "SIRCIP",
                "type_id": self.return_type.id,
                "company_id": self.company_ri.id,
                "date_from": fields.Date.start_of(self.today, "month"),
                "date_to": fields.Date.end_of(self.today, "month"),
            }
        )
        (vals,) = tax_return._generate_tax_closing_entries_create_values(tax_return._get_closing_report_options())
        move = self.env["account.move"].create(vals)
        account = self.env.ref("account.%s_ri_retencion_iibb_a_pagar" % self.company_ri.id)
        debt = move.line_ids.filtered(lambda line: line.partner_id == self.return_type.payment_partner_id)
        self.assertEqual(debt.account_id, account)
        self.assertAlmostEqual(debt.balance, sum(sircip_lines.mapped("balance")), places=2)

    def test_sircar_without_sircip(self):
        """SIRCIP perceptions, surcharge ones included, go in the SIRCIP return and not in the SIRCAR line, its TXT
        nor its closing entry; the provincial perceptions stay there."""
        invoice = self._sircip_invoice(self.partners["digit2"], post=True)
        corrientes = self._sircip_invoice(
            self.partners["digit4"],
            post=True,
            fiscal_position=self._corrientes_fiscal_position(self._corrientes_tax(3.0)),
        )
        sircip_lines = (invoice | corrientes).line_ids.filtered("tax_line_id.l10n_ar_sircip_record_type")
        provincial_lines = corrientes.line_ids.filtered(
            lambda line: line.tax_line_id and line.tax_line_id.l10n_ar_state_id == self.corrientes
        )
        # The SIRCIP pseudo-province would fall in the SIRCAR line without the record type
        self.assertEqual(sircip_lines.tax_line_id.l10n_ar_state_id, self.sircip_state)
        self.assertTrue(provincial_lines)
        self.assertEqual(self._report_move_lines("l10n_ar_sircip.l10n_ar_sircip_report_perceptions_line"), sircip_lines)
        self.assertEqual(
            self._report_move_lines("l10n_ar_account_reports.l10n_ar_sircar_report_sircar_perceptions_line"),
            provincial_lines,
        )
        self.assertEqual(
            self.env["l10n_ar.sircar.report.handler"]._sircar_get_txt_lines(self._options(self.sircar_report), "perc"),
            provincial_lines,
        )
        # The activity domain is also the one of the closing entry
        moves = invoice | corrientes
        AccountMoveLine = self.env["account.move.line"]
        self.assertEqual(
            AccountMoveLine.search([("move_id", "in", moves.ids), *self.return_type._get_l10n_ar_activity_domain()]),
            sircip_lines,
        )
        self.assertEqual(
            AccountMoveLine.search(
                [("move_id", "in", moves.ids), *self.sircar_return_type._get_l10n_ar_activity_domain()]
            ),
            provincial_lines,
        )

    def test_uninstall_restores_sircar_line(self):
        """The SIRCAR line keeps no reference to the record type field, which is removed with the module."""
        line = self.env.ref("l10n_ar_account_reports.l10n_ar_sircar_report_sircar_perceptions_line")
        self.assertIn("l10n_ar_sircip_record_type", line.expression_ids.formula)
        l10n_ar_sircip_uninstall_hook(self.env)
        self.assertEqual(
            line.expression_ids.formula,
            '[("tax_line_id.l10n_ar_state_id.code", "not in", ["C", "B", "T"]), '
            '("tax_line_id.l10n_ar_state_id.country_id.code", "=", "AR"), "&", '
            '("tax_line_id.is_withholding_tax", "=", False), ("tax_line_id.type_tax_use", "=", "sale")]',
        )
