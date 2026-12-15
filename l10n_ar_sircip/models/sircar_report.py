##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import models


class L10n_ArSircarReportHandler(models.AbstractModel):
    _inherit = "l10n_ar.sircar.report.handler"

    def _sircar_get_txt_lines(self, options, file_type):
        # SIRCIP perceptions go in their own DDJJ. Surcharge ones carry the real province.
        return (
            super()
            ._sircar_get_txt_lines(options, file_type)
            .filtered(lambda line: not line.tax_line_id.l10n_ar_sircip_record_type)
        )
