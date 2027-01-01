from odoo import Command
from odoo.addons.l10n_ar_edi.tests.common import TestArEdiCommon
from odoo.exceptions import UserError
from odoo.tests import tagged


@tagged("post_install", "post_install_l10n", "-at_install")
class TestFiscalLock(TestArEdiCommon):
    @classmethod
    @TestArEdiCommon.setup_afip_ws("wsfe")
    def setUpClass(cls):
        super().setUpClass()
        cls.journal = cls._create_journal("wsfe")

    def _accepted_invoice(self, result="A", environment="production"):
        """An invoice accepted by ARCA and reset to draft, the way users edit it."""
        invoice = self._create_invoice_ar(
            partner_id=self.res_partner_adhoc,
            journal_id=self.journal,
            invoice_line_ids=[self._prepare_invoice_line(product_id=self.product_iva_21, price_unit=100)],
        )
        invoice.write(
            {
                "name": "FA-A 00001-00000010",
                "l10n_ar_afip_auth_mode": "CAE",
                "l10n_ar_afip_auth_code": "76123456789012",
                "l10n_ar_afip_result": result,
            }
        )
        invoice.company_id.l10n_ar_afip_ws_environment = environment
        return invoice

    def test_fiscal_data_locked(self):
        invoice = self._accepted_invoice()
        line = invoice.invoice_line_ids
        for vals in (
            {"partner_id": self.partner_cf.id},
            {"name": "/"},
            {"invoice_date": "2020-01-01"},
            {"l10n_ar_afip_result": False},
            {"invoice_line_ids": [Command.update(line.id, {"price_unit": 200})]},
            {"invoice_line_ids": [Command.delete(line.id)]},
            {"invoice_line_ids": [Command.create({"product_id": self.product_iva_21.id, "price_unit": 50})]},
        ):
            with self.subTest(vals=vals), self.assertRaises(UserError):
                invoice.write(vals)
        with self.assertRaises(UserError):
            line.quantity = 3

    def test_non_fiscal_data_editable(self):
        invoice = self._accepted_invoice(result="O")
        invoice.ref = "Order 123"
        invoice.narration = "Note"
        invoice.invoice_line_ids.name = "Other description"
        self.assertEqual(invoice.ref, "Order 123")

    def test_not_locked_in_testing_or_without_arca_result(self):
        for result, environment in ((False, "production"), ("A", "testing")):
            invoice = self._accepted_invoice(result=result, environment=environment)
            with self.subTest(result=result, environment=environment):
                invoice.partner_id = self.partner_cf
                self.assertEqual(invoice.partner_id, self.partner_cf)
