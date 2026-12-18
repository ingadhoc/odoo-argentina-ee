from odoo import models


def _period_distance(partner_tax, date):
    if partner_tax.from_date and date < partner_tax.from_date:
        return (partner_tax.from_date - date).days
    if partner_tax.to_date and date > partner_tax.to_date:
        return (date - partner_tax.to_date).days
    return 0


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _get_regime_tax(self):
        """Tax of the regime applied to a migrated earnings withholding of 16/17, if the line has one."""
        regime_code = self.withholding_id.regime_code
        earnings_types = ["earnings", "earnings_scale"]
        # only an earnings withholding has a regime: the IIBB and VAT reports ask for it line by line too
        if not regime_code or self.tax_line_id.l10n_ar_withholding_tax_type not in earnings_types:
            return self.env["account.tax"]
        return self.env["account.tax"].search(
            [
                *self.env["account.tax"]._check_company_domain(self.company_id),
                ("l10n_ar_code", "=", regime_code),
                ("l10n_ar_withholding_tax_type", "in", earnings_types),
                ("type_tax_use", "=", "purchase"),
            ],
            limit=1,
        )

    def _get_settlement_tax(self, date=None, nearest_period=False):
        # is_backward_tax lo usamos para partner aliquot
        if not self.tax_line_id.is_backward_tax:
            # migrated earnings withholding: the tax of the regime that was applied
            return self._get_regime_tax() or self.tax_line_id
        if self.tax_line_id.active:
            # Si el impuesto del apunte está activo entonces no fue migrado (el apunte fue creado en la nueva versión)
            # por lo tanto devolvemos el impuesto del apunte y no lo buscamos en el contacto
            return self.tax_line_id
        is_perception = self.move_id.is_invoice()
        partner_field = (
            self.partner_id.l10n_ar_partner_perception_ids if is_perception else self.partner_id.l10n_ar_partner_tax_ids
        )
        date = date or self.date
        earnings_types = ["earnings", "earnings_scale"]
        is_earnings = self.tax_line_id.l10n_ar_withholding_tax_type in earnings_types
        # the regime applied wins over the partner aliquot (the regime the partner has today)
        if regime_tax := self._get_regime_tax():
            return regime_tax
        if self.tax_line_id.l10n_ar_withholding_tax_type == "earnings":
            if partner_tax := partner_field.filtered(
                lambda x: x.company_id == self.company_id
                and not x.tax_id.l10n_ar_state_id
                and x.tax_id.l10n_ar_withholding_tax_type in ["earnings", "earnings_scale"]
                and (x.from_date <= date if x.from_date else True)
                and (x.to_date >= date if x.to_date else True)
            ):
                return partner_tax.tax_id
        jurisdiction_taxes = partner_field.filtered(
            lambda x: x.company_id == self.company_id
            and x.tax_id.l10n_ar_state_id == self.tax_line_id.l10n_ar_state_id
            # earnings taxes have no state, so other national aliquots (VAT, SUSS) would match too
            and (not is_earnings or x.tax_id.l10n_ar_withholding_tax_type in earnings_types)
        )
        if partner_tax := jurisdiction_taxes.filtered(
            lambda x: (x.from_date <= date if x.from_date else not x.from_date)
            and (x.to_date >= date if x.to_date else not x.to_date)
        ):
            return partner_tax.tax_id
        if nearest_period and jurisdiction_taxes:
            # migrated partner aliquots may not cover old dates: use the closest period
            return min(jurisdiction_taxes, key=lambda x: _period_distance(x, date)).tax_id
        return self.tax_line_id
