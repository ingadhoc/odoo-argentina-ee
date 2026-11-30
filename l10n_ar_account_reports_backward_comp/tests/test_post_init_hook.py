from odoo import Command
from odoo.addons.l10n_ar_account_reports_backward_comp.hooks import EARNINGS_APPLIED_XMLID_NAMES, post_init_hook
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPostInitHook(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.company"].create(
            {"name": "AR hook company", "chart_template": "ar_ri", "country_id": cls.env.ref("base.ar").id}
        )
        cls.tax_group = cls.env["account.tax.group"].create({"name": "Hook group", "company_id": cls.company.id})

    def _create_tax(self, name, xmlid_name=None, tag=None):
        tax = self.env["account.tax"].create(
            {
                "name": name,
                "amount_type": "percent",
                "amount": 0.0,
                "type_tax_use": "none",
                "tax_group_id": self.tax_group.id,
                "company_id": self.company.id,
                **self._repartition_vals(tag),
            }
        )
        if xmlid_name:
            self.env["ir.model.data"].create(
                {
                    "module": "l10n_ar_tax",
                    "name": f"{self.company.id}_{xmlid_name}",
                    "model": "account.tax",
                    "res_id": tax.id,
                }
            )
        return tax

    def _repartition_vals(self, tag):
        if not tag:
            return {}
        return {
            f"{kind}_repartition_line_ids": [
                Command.create({"document_type": kind, "repartition_type": "base"}),
                Command.create({"document_type": kind, "repartition_type": "tax", "tag_ids": [Command.set(tag.ids)]}),
            ]
            for kind in ("invoice", "refund")
        }

    def _create_partner_alicuot_tax(self, name, amount_type="partner_tax", to_date=None):
        tag = self.env["account.account.tag"].create({"name": name, "applicability": "taxes"})
        tax = self._create_tax(name, tag=tag)
        # partner_tax and the old aliquot table are not part of the current version
        self.env.cr.execute(
            "UPDATE account_tax SET amount_type = %s, type_tax_use = 'sale' WHERE id = %s", (amount_type, tax.id)
        )
        self.env.cr.execute("INSERT INTO res_partner_arba_alicuot (tag_id, to_date) VALUES (%s, %s)", (tag.id, to_date))
        tax.invalidate_recordset()
        return tax

    def _create_old_aliquot_table(self):
        self.env.cr.execute("CREATE TABLE IF NOT EXISTS res_partner_arba_alicuot (id SERIAL, tag_id INT, to_date DATE)")

    def test_archives_old_earnings_applied_tax(self):
        for xmlid_name in EARNINGS_APPLIED_XMLID_NAMES:
            tax = self._create_tax("Old earnings applied %s" % xmlid_name, xmlid_name)
            self.assertTrue(tax.active)
            self.assertFalse(tax.is_backward_tax)
            post_init_hook(self.env)
            self.assertFalse(tax.active)
            self.assertTrue(tax.is_backward_tax)

    def test_does_not_touch_other_taxes_and_is_idempotent(self):
        other = self._create_tax("Other tax")
        old = self._create_tax("Old earnings applied", EARNINGS_APPLIED_XMLID_NAMES[0])
        post_init_hook(self.env)
        post_init_hook(self.env)
        self.assertTrue(other.active)
        self.assertFalse(other.is_backward_tax)
        self.assertFalse(old.active)
        self.assertTrue(old.is_backward_tax)

    def test_flags_partner_alicuot_taxes(self):
        self._create_old_aliquot_table()
        current = self._create_partner_alicuot_tax("Partner tax current")
        expired = self._create_partner_alicuot_tax("Partner tax expired", to_date="2000-01-01")
        not_partner = self._create_partner_alicuot_tax("Percent tax", amount_type="percent")
        post_init_hook(self.env)
        post_init_hook(self.env)
        self.assertTrue(current.is_backward_tax)
        self.assertFalse(current.active)
        self.assertFalse(expired.is_backward_tax)
        self.assertFalse(not_partner.is_backward_tax)

    def test_flags_partner_alicuot_withholdings(self):
        self._create_old_aliquot_table()
        self.env.cr.execute("ALTER TABLE account_tax ADD COLUMN IF NOT EXISTS withholding_type VARCHAR")
        tax = self._create_partner_alicuot_tax("Partner withholding", amount_type="percent")
        self.env.cr.execute(
            "UPDATE account_tax SET withholding_type = 'partner_tax', type_tax_use = 'none', "
            "l10n_ar_withholding_payment_type = 'supplier' WHERE id = %s",
            (tax.id,),
        )
        tax.invalidate_recordset()
        post_init_hook(self.env)
        self.assertTrue(tax.is_backward_tax)
        self.assertFalse(tax.active)

    def test_flags_all_earnings_table_taxes(self):
        self.env.cr.execute("ALTER TABLE account_tax ADD COLUMN IF NOT EXISTS withholding_type VARCHAR")
        taxes = self._create_tax("Earnings table 1") | self._create_tax("Earnings table 2")
        self.env.cr.execute(
            "UPDATE account_tax SET withholding_type = 'tabla_ganancias' WHERE id IN %s", (tuple(taxes.ids),)
        )
        taxes.invalidate_recordset()
        post_init_hook(self.env)
        for tax in taxes:
            self.assertTrue(tax.is_backward_tax)
            self.assertFalse(tax.active)
            self.assertEqual(tax.l10n_ar_tax_type, "earnings")
