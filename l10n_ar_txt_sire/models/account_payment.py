from odoo import api, fields, models

# El grupo del F2003, igual que en sire_report.py: los campos de abajo son suyos. Va por
# identificador y no por nombre, que es traducible.
SIRE_TAX_GROUP_F2003 = "tax_group_withholding_sire_foreign_profits"


class AccountPayment(models.Model):
    _inherit = "account.payment"

    sire_aplica_cdi = fields.Boolean(
        readonly=False, help="Campo para archivo txt Ganancias SIRE. Marcar si aplica CDI", store=True
    )
    sire_aplica_acrecentamiento = fields.Boolean(
        readonly=False, help="Campo para archivo txt Ganancias SIRE. Marcar si aplica acrecentamiento", store=True
    )
    sire_codigo_alicuota = fields.Char(readonly=False, size=4, store=True)
    es_sire = fields.Boolean(store=True)

    @api.onchange("withholding_line_ids", "partner_id")
    def _compute_sire_fields(self):
        """
        This method is triggered when the partner or tax withholding is changed.
        It computes the SIRE fields based on the partner's properties.
        """
        for payment in self:
            # Los datos de abajo los informa el F2003, así que se piden solo cuando el
            # pago tiene una retención de ese grupo.
            group = (
                self.env["account.chart.template"]
                .with_company(payment.company_id)
                .ref(SIRE_TAX_GROUP_F2003, raise_if_not_found=False)
            )
            has_sire_withholdings = group and payment.withholding_line_ids.filtered(
                lambda line: line.tax_id.tax_group_id == group
            )
            if has_sire_withholdings:
                payment.es_sire = True
                payment.sire_aplica_cdi = payment.partner_id.sire_aplica_cdi
                payment.sire_aplica_acrecentamiento = payment.partner_id.sire_aplica_acrecentamiento
                payment.sire_codigo_alicuota = payment.partner_id.sire_codigo_alicuota
            else:
                payment.es_sire = False
                payment.sire_aplica_cdi = False
                payment.sire_aplica_acrecentamiento = False
                payment.sire_codigo_alicuota = ""
