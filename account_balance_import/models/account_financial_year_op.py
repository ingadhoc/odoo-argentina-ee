from odoo import _, models
from odoo.exceptions import AccessError


class FinancialYearOpeningWizard(models.TransientModel):
    _inherit = "account.financial.year.op"

    def _check_fiscal_year_access(self, company_id=False):
        """The sudo in write skips the core guard, so check it here: accounting manager
        on the wizard and only companies the user is allowed to work on."""
        if self.env.su:
            return
        self.check_access("write")
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(_("Only accounting managers can set the fiscal year."))
        companies = self.company_id | self.env["res.company"].browse(company_id)
        if companies - self.env.companies:
            raise AccessError(_("You can only set the fiscal year of your allowed companies."))

    def write(self, vals):
        """Lo hacemos con sudo porque el usuario contabilidad / admin no tiene permiso para escribir en res.company
        Hay en odoo una suerte de inconsietencia porque este modelo esta justamente para contabilida / admin.
        Se replica en odoo si se usa el onboarding del tax return"""
        self._check_fiscal_year_access(vals.get("company_id"))
        return super(FinancialYearOpeningWizard, self.sudo()).write(vals)

    def action_save_onboarding_fiscal_year(self):
        """Lo hacemos con sudo porque el usuario contabilidad / admin no tiene permiso para escribir en onboarding
        steps. Odoo tiene un sudo arriba pero no termina de funcionar, esto lo resuelve.
        Hay en odoo una suerte de inconsietencia porque este modelo esta justamente para contabilida / admin.
        """
        return super(FinancialYearOpeningWizard, self.sudo()).action_save_onboarding_fiscal_year()
