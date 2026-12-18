##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models

SIRCIP_SALE_DOMAIN = [
    ("tax_line_id.type_tax_use", "=", "sale"),
    ("tax_line_id.l10n_ar_sircip_record_type", "!=", False),
]


class AccountReturnType(models.Model):
    _inherit = "account.return.type"

    def _get_l10n_ar_activity_domain(self):
        # Also the domain of the closing entry: SIRCIP debt goes in its own return, not in the SIRCAR one
        external_id = self.get_external_id().get(self.id)
        if external_id == "l10n_ar_sircip.ar_sircip_iibb_return_type":
            return SIRCIP_SALE_DOMAIN
        domain = super()._get_l10n_ar_activity_domain()
        if external_id == "l10n_ar_account_reports.ar_sircar_iibb_return_type":
            domain = [*domain, ("tax_line_id.l10n_ar_sircip_record_type", "=", False)]
        return domain

    @api.model
    def _generate_all_returns(self, country_code, main_company, tax_unit=None):
        super()._generate_all_returns(country_code, main_company, tax_unit=tax_unit)
        if country_code != "AR":
            return
        return_type = self.env.ref("l10n_ar_sircip.ar_sircip_iibb_return_type", raise_if_not_found=False)
        if not return_type or not return_type._can_return_exist(main_company, tax_unit):
            return
        # Same approach as the other gross income returns: activity in the current or the previous fiscal year
        today = fields.Date.context_today(self)
        current_fy = main_company.compute_fiscalyear_dates(today)
        previous_fy = main_company.compute_fiscalyear_dates(current_fy["date_from"] - relativedelta(days=1))
        company_ids = self.env["account.return"].sudo()._get_company_ids(main_company, tax_unit, return_type.report_id)
        has_activity = (
            self.env["account.move.line"]
            .sudo()
            .search_count(
                [
                    *SIRCIP_SALE_DOMAIN,
                    ("company_id", "in", company_ids.ids),
                    ("date", ">=", previous_fy["date_from"]),
                    ("date", "<=", current_fy["date_to"]),
                    ("parent_state", "=", "posted"),
                ],
                limit=1,
            )
        )
        if has_activity:
            return_type._try_create_returns_for_fiscal_year(main_company, tax_unit, bypass_period_check=True)
