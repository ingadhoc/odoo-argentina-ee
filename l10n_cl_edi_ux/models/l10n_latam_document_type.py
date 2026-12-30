from odoo import models


class L10nLatamDocumentType(models.Model):
    _inherit = "l10n_latam.document.type"

    def _get_caf_file(self, company_id, folio):
        # Every new document is stamped with its folio here, delivery guides included. Documents
        # already issued do not come through, so their status can still be asked to the SII.
        self.env["res.company"].browse(company_id)._l10n_cl_check_can_issue()
        return super()._get_caf_file(company_id, folio)
