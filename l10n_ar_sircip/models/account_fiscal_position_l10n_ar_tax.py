##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from dateutil.relativedelta import relativedelta
from odoo import _, api, models
from odoo.exceptions import UserError, ValidationError

from .account_tax import SIRCIP_RECORD_PERCEPTION, SIRCIP_RECORD_SURCHARGE
from .res_company_jurisdiction_padron import SIRCIP_LETTER_ALIQUOT

# Index of each jurisdiction in padron field 7 (campo 7): 25 digits read right to left, where the
# rightmost char (index 24) is always '0' and index = 924 - jurisdiction_code.
# Source: SIRCIP record design of the Comision Arbitral
SIRCIP_CAMPO7_POSITION = {
    "901": 23,  # CABA (code C)
    "902": 22,  # Buenos Aires (code B)
    "903": 21,  # Catamarca (code K)
    "904": 20,  # Córdoba (code X)
    "905": 19,  # Corrientes (code W)
    "906": 18,  # Chaco (code H)
    "907": 17,  # Chubut (code U)
    "908": 16,  # Entre Ríos (code E)
    "909": 15,  # Formosa (code P)
    "910": 14,  # Jujuy (code Y)
    "911": 13,  # La Pampa (code L)
    "912": 12,  # La Rioja (code F)
    "913": 11,  # Mendoza (code M)
    "914": 10,  # Misiones (code N)
    "915": 9,  # Neuquén (code Q)
    "916": 8,  # Río Negro (code R)
    "917": 7,  # Salta (code A)
    "918": 6,  # San Juan (code J)
    "919": 5,  # San Luis (code D)
    "920": 4,  # Santa Cruz (code Z)
    "921": 3,  # Santa Fe (code S)
    "922": 2,  # Santiago del Estero (code G)
    "923": 1,  # Tierra del Fuego (code V)
    "924": 0,  # Tucumán (code T)
}


class AccountFiscalPositionL10nArTax(models.Model):
    _inherit = "account.fiscal.position.l10n_ar_tax"

    def _get_sircip_state(self):
        return self.env.ref("l10n_ar_sircip.state_ar_sircip", raise_if_not_found=False)

    def _l10n_ar_is_sircip(self):
        self.ensure_one()
        sircip_state = self._get_sircip_state()
        return bool(sircip_state) and self.default_tax_id.l10n_ar_state_id == sircip_state

    @api.constrains("webservice", "default_tax_id")
    def _check_webservice_available(self):
        """Allow the 'padron' webservice on the SIRCIP pseudo-province line."""
        non_sircip_padron = self.filtered(lambda r: not (r.webservice == "padron" and r._l10n_ar_is_sircip()))
        return super(AccountFiscalPositionL10nArTax, non_sircip_padron)._check_webservice_available()

    @api.constrains("fiscal_position_id", "tax_type", "webservice", "default_tax_id")
    def _check_sircip_line(self):
        """SIRCIP lines, and every line of the SIRCIP fiscal position, must be perceptions read from the padron file."""
        for rec in self.filtered(lambda x: x._l10n_ar_is_sircip() or x.fiscal_position_id._l10n_ar_is_sircip_fp()):
            if rec.tax_type != "perception" or rec.webservice != "padron":
                raise ValidationError(
                    self.env._(
                        "The SIRCIP lines, and every line of the SIRCIP fiscal position, must be perceptions with "
                        "the 'Padron file' webservice (fiscal position %(fiscal_position)s).",
                        fiscal_position=rec.fiscal_position_id.display_name,
                    )
                )

    def _get_webservice_for_state(self, state):
        # EXTEND l10n_ar_tax
        sircip_state = self._get_sircip_state()
        if sircip_state and state == sircip_state:
            return "padron"
        return super()._get_webservice_for_state(state)

    def _sync_default_tax_from_ux_fields(self):
        # EXTEND l10n_ar_tax
        """A SIRCIP line always takes the "no inscripto" tax with the padron webservice: its perceptions come from
        the padron, not from the line aliquot."""
        sircip_state = self._get_sircip_state()
        sircip_lines = self.filtered(lambda x: sircip_state and sircip_state in x.tax_group_id.tax_ids.l10n_ar_state_id)
        for rec in sircip_lines:
            company = rec.fiscal_position_id.company_id or self.env.company
            default_tax = self.env.ref(
                "l10n_ar_sircip.tax_sircip_no_inscripto_%s" % company.id, raise_if_not_found=False
            )
            if default_tax:
                rec.default_tax_id = default_tax
                rec.webservice = "padron"
        return super(AccountFiscalPositionL10nArTax, self - sircip_lines)._sync_default_tax_from_ux_fields()

    def _get_tax_from_ws(self, partner, date):
        if not self._l10n_ar_is_sircip():
            return super()._get_tax_from_ws(partner, date)
        return self._sircip_get_taxes(partner, date)

    def _sircip_get_taxes(self, partner, date):
        """SIRCIP taxes of an invoice, from the padron and the delivery province.

        - In the padron: "Percepción SIRCIP" at the letter aliquot for any field 7 digit; letter A (0%) adds none.
        - Digit 2 in the delivery province: also the "falta de alta" surcharge, on a separate line.
        - Digit 4 in the delivery province: if the fiscal position has no line of that province, its aliquot loaded
          on the contact.
        - Not in the padron: 2% "no inscripto" only if the delivery is in an adhered province.

        The delivery partner comes from context (``l10n_ar_delivery_partner_id``), falling back to the partner.
        """
        self.ensure_one()
        partner = partner.commercial_partner_id
        delivery_id = self.env.context.get("l10n_ar_delivery_partner_id")
        delivery = self.env["res.partner"].browse(delivery_id) if delivery_id else partner
        delivery_state = delivery.state_id or partner.state_id

        data = self._sircip_get_padron_data(partner, date)
        taxes = self.env["account.tax"]
        if not data["in_padron"]:
            return self.default_tax_id if delivery_state.l10n_ar_is_sircip else taxes
        if data["aliquot"]:
            taxes |= self._sircip_get_perception_tax(data["aliquot"])
        digit = self._get_sircip_campo7_digit(data["campo7"], delivery_state)
        if digit == 2:
            taxes |= self._sircip_get_surcharge_tax(delivery_state)
        elif digit == 4:
            # The province perceives too: with no line of its own in the fiscal position, the aliquot of the contact
            fiscal_position = self.fiscal_position_id
            if not fiscal_position.l10n_ar_tax_ids.filtered(
                lambda x: x.tax_type == "perception" and x.default_tax_id.l10n_ar_state_id == delivery_state
            ):
                aliquots = fiscal_position._l10n_ar_sircip_partner_aliquots(partner, date, state=delivery_state)
                taxes |= aliquots.tax_id.filtered("amount")
        return taxes

    def _sircip_get_padron_data(self, partner, date):
        """Padron data of the partner for the month of ``date``.

        Cached once per partner and month in ``l10n_ar.partner.tax``, with CRC, letter and field 7 in the ref,
        because the taxes depend on each invoice's delivery province.
        """
        partner = partner.commercial_partner_id
        from_date = date + relativedelta(day=1)
        to_date = from_date + relativedelta(months=1, days=-1)
        cache = self.env["l10n_ar.partner.tax"].search(
            [
                ("partner_id", "=", partner.id),
                ("tax_id.tax_group_id", "=", self.default_tax_id.tax_group_id.id),
                ("from_date", "=", from_date),
                ("to_date", "=", to_date),
            ],
            limit=1,
        )
        if not cache:
            padron_file = self._search_padron_file(self._get_sircip_state(), date)
            if not padron_file:
                raise UserError(
                    _(
                        "No SIRCIP padron loaded for the period %(from)s to %(to)s. "
                        "Upload it at 'Accounting / Configuration / AFIP / Company Aliquot Padron' "
                        "using the 'SIRCIP' jurisdiction.",
                        **{"from": from_date, "to": to_date},
                    )
                )
            is_in_padron, aliquot, campo7, crc, letra = padron_file._get_sircip_aliquot(partner)
            if is_in_padron:
                tax = self._sircip_get_perception_tax(aliquot)
                ref = "SIRCIP | crc:%s | letra:%s | campo7:%s" % (crc, letra, campo7)
            else:
                tax = self.default_tax_id
                ref = "SIRCIP | no inscripto"
            cache = self.env["l10n_ar.partner.tax"].create(
                {
                    "partner_id": partner.id,
                    "tax_id": tax.id,
                    "from_date": from_date,
                    "to_date": to_date,
                    "ref": ref,
                }
            )
        return self._sircip_parse_ref(cache.ref)

    @api.model
    def _sircip_parse_ref(self, ref):
        """Parse the ref stored by _sircip_get_padron_data: 'SIRCIP | crc:XX | letra:F | campo7:YYY'."""
        values = {}
        for part in (ref or "").split("|"):
            key, sep, value = part.partition(":")
            if sep:
                values[key.strip()] = value.strip()
        letra = values.get("letra", "")
        return {
            "in_padron": bool(letra),
            "crc": values.get("crc", ""),
            "letra": letra,
            "campo7": values.get("campo7", ""),
            "aliquot": SIRCIP_LETTER_ALIQUOT.get(letra, 0.0),
        }

    def _get_sircip_campo7_digit(self, campo7, delivery_state):
        """Field 7 digit (1-5) for the delivery province, or 0 if it cannot be read."""
        if not campo7 or not delivery_state:
            return 0
        pos = SIRCIP_CAMPO7_POSITION.get(delivery_state.jurisdiction_code or "")
        if pos is None or pos >= len(campo7):
            return 0
        try:
            return int(campo7[pos])
        except ValueError:
            return 0

    def _sircip_find_or_copy_tax(self, record_type, domain, values):
        """Find the SIRCIP tax of this type and company, or copy it from the post_init_hook template."""
        company = self.fiscal_position_id.company_id
        Tax = self.env["account.tax"].with_context(active_test=False)
        base_domain = [
            ("company_id", "=", company.id),
            ("type_tax_use", "=", "sale"),
            ("tax_group_id", "=", self.default_tax_id.tax_group_id.id),
            ("l10n_ar_sircip_record_type", "=", record_type),
        ]
        tax = Tax.search(base_domain + domain, limit=1)
        if tax:
            if not tax.active:
                tax.active = True
            return tax
        template = Tax.search(base_domain, order="id", limit=1)
        if not template:
            raise UserError(_("SIRCIP tax template not found for company %(company)s.", company=company.display_name))
        return template.copy(default=dict(values, active=True))

    # Tax names are the legal wording required on the invoice: do not translate them.
    def _sircip_get_perception_tax(self, aliquot):
        return self._sircip_find_or_copy_tax(
            SIRCIP_RECORD_PERCEPTION,
            [("amount", "=", aliquot)],
            {"name": "Percepción SIRCIP %.2f%%" % aliquot, "amount": aliquot},
        )

    def _sircip_get_surcharge_tax(self, state):
        return self._sircip_find_or_copy_tax(
            SIRCIP_RECORD_SURCHARGE,
            [("l10n_ar_sircip_surcharge_state_id", "=", state.id)],
            {
                "name": "Percepción SIRCIP por falta de alta en %s" % state.name,
                "l10n_ar_sircip_surcharge_state_id": state.id,
            },
        )
