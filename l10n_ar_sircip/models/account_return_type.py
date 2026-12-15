##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import api, models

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
    def _get_l10n_ar_activity_return_xml_ids(self):
        return [*super()._get_l10n_ar_activity_return_xml_ids(), "l10n_ar_sircip.ar_sircip_iibb_return_type"]
