from odoo import _, models
from odoo.exceptions import UserError


class ResCompany(models.Model):
    _inherit = "res.company"

    def _l10n_cl_get_root_company(self):
        """A branch that repeats the RUT of its parent is the same taxpayer, not another one.

        Odoo takes any declared RUT as a taxpayer apart, with its own certificate and folios.
        A range or a certificate of the branch itself still goes first.
        """
        company = self.sudo()
        if company._normalized_vat():
            return company.legal_entity_root_id
        return super()._l10n_cl_get_root_company()

    def _l10n_cl_check_can_issue(self):
        """An auxiliary company has no RUT, and Odoo would issue with the one of its parent."""
        for company in self:
            if company.parent_id and not company._normalized_vat():
                raise UserError(
                    _(
                        "«%(company)s» has no RUT, so it is an auxiliary company and cannot issue electronic "
                        "documents. If it is a real branch, set the RUT of its parent company on it.",
                        company=company.display_name,
                    )
                )
