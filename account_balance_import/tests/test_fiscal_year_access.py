from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestFiscalYearAccess(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.other_company = cls.env["res.company"].create({"name": "Fiscal year other company"})
        cls.manager = new_test_user(
            cls.env,
            login="fy_manager",
            groups="base.group_user,account.group_account_manager",
            company_id=cls.company.id,
            company_ids=[(6, 0, cls.company.ids)],
        )
        cls.portal = new_test_user(cls.env, login="fy_portal", groups="base.group_portal")

    def _wizard_of(self, user):
        wizard = self.env["account.financial.year.op"].with_user(user).sudo().create({"company_id": user.company_id.id})
        return wizard.sudo(False)

    def test_portal_cannot_open_fiscal_year_setup(self):
        with self.assertRaises(AccessError):
            self.env["account.import.summary"].with_user(self.portal).action_open_fiscal_year_setup()

    def test_portal_cannot_write_fiscal_year(self):
        wizard = self._wizard_of(self.portal)
        last_month = self.other_company.fiscalyear_last_month
        with self.assertRaises(AccessError):
            wizard.write({"company_id": self.other_company.id})
        with self.assertRaises(AccessError):
            wizard.write({"fiscalyear_last_day": 30, "fiscalyear_last_month": "6"})
        self.assertEqual(self.other_company.fiscalyear_last_month, last_month)

    def test_manager_cannot_move_wizard_to_other_company(self):
        wizard = self._wizard_of(self.manager)
        with self.assertRaises(AccessError):
            wizard.write({"company_id": self.other_company.id})

    def test_manager_sets_fiscal_year_of_own_company(self):
        wizard = self._wizard_of(self.manager)
        wizard.write({"fiscalyear_last_day": 30, "fiscalyear_last_month": "6"})
        self.assertEqual(self.company.fiscalyear_last_day, 30)
        self.assertEqual(self.company.fiscalyear_last_month, "6")
