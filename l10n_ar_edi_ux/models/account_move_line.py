from odoo import _, api, models

from .account_move import L10N_AR_FISCAL_LINE_FIELDS


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _l10n_ar_check_fiscal_lock(self, labels):
        self.filtered(lambda x: x.display_type == "product").move_id._l10n_ar_check_fiscal_lock(labels)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._l10n_ar_check_fiscal_lock([_("Invoice lines")])
        return lines

    def write(self, vals):
        if changed := [name for name in L10N_AR_FISCAL_LINE_FIELDS if name in vals]:
            self._l10n_ar_check_fiscal_lock([self._fields[name]._description_string(self.env) for name in changed])
        return super().write(vals)

    def unlink(self):
        # Deleting the whole move: its own ondelete check stops it with a clearer message.
        if not self.env.context.get("dynamic_unlink"):
            self._l10n_ar_check_fiscal_lock([_("Invoice lines")])
        return super().unlink()
