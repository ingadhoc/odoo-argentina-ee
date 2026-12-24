from odoo import models


class AccountMove(models.Model):
    _inherit = "account.move"

    def _l10n_cl_edi_post_validation(self):
        self.company_id._l10n_cl_check_can_issue()
        return super()._l10n_cl_edi_post_validation()
