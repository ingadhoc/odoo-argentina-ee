from odoo import models


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    def _reconcile_payments(self, to_process, edit_mode=False):
        if not self.env.context.get("l10n_ar_payslip_run_payment"):
            return super()._reconcile_payments(to_process, edit_mode=edit_mode)
        # Core links each payment to every payslip of its entry, which fails on an entry shared by the batch.
        res = super(AccountPaymentRegister, self.with_context(hr_payroll_payment_register=False))._reconcile_payments(
            to_process, edit_mode=edit_mode
        )
        for vals in to_process:
            payment = vals["payment"]
            slips = vals["to_reconcile"].move_id.payslip_ids.filtered(
                lambda s, p=payment: s.employee_id.work_contact_id == p.partner_id
            )
            payment.message_post_with_source(
                "mail.message_origin_link",
                render_values={"self": payment, "origin": slips},
                subtype_xmlid="mail.mt_note",
            )
            for slip in slips:
                slip.message_post(body=self.env._("Payment done at %s", payment._get_html_link()))
                if all(line.currency_id.is_zero(line.amount_residual_currency) for line in slip._l10n_ar_net_lines()):
                    slip.write({"state": "paid", "paid_date": self.payment_date})
        return res
