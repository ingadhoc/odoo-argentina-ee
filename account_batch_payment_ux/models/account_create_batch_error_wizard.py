from odoo import _, models


class AccountCreateBatchErrorWizard(models.TransientModel):
    _inherit = "account.create.batch.error.wizard"

    def _compute_error_message(self):
        """The enterprise names the valid state with a fixed "Paid", but account_ux renames the states."""
        payment = self.env["account.payment"]
        labels = dict(payment._fields["state"]._description_selection(self.env))
        valid_states = ", ".join(f'"{labels[state]}"' for state in payment._valid_payment_states())
        for wizard in self:
            wizard.error_message = _(
                "Only %s payments can be added to a batch. Invalid ones will be ignored.", valid_states
            )
