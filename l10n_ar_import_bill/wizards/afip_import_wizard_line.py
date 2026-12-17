from odoo import _, api, fields, models
from odoo.exceptions import UserError


class AfipImportWizardLine(models.TransientModel):
    _name = "afip.import.wizard.line"
    _description = "Invoice Line Imported from Excel"

    wizard_id = fields.Many2one("afip.import.wizard", required=True, ondelete="cascade")
    invoice_number = fields.Char()
    partner_name = fields.Char()
    partner_vat = fields.Char("Partner VAT")
    partner_identification_type = fields.Char("Identification Type")
    date_invoice = fields.Date("Invoice Date")
    currency = fields.Char()
    currency_rate = fields.Float("Exchange Rate")
    amount_total = fields.Float("Total")
    document_type = fields.Char()
    move_type = fields.Char(string="Invoice Type")
    exists = fields.Boolean("Already Exists", compute="_compute_exists", store=True)
    iva_0 = fields.Float("VAT 0%")
    neto_grav_iva_0 = fields.Float("Net Taxable VAT 0%")
    iva_2_5 = fields.Float("VAT 2.5%")
    neto_grav_iva_2_5 = fields.Float("Net Taxable VAT 2.5%")
    iva_5 = fields.Float("VAT 5%")
    neto_grav_iva_5 = fields.Float("Net Taxable VAT 5%")
    iva_10_5 = fields.Float("VAT 10.5%")
    neto_grav_iva_10_5 = fields.Float("Net Taxable VAT 10.5%")
    iva_21 = fields.Float("VAT 21%")
    neto_grav_iva_21 = fields.Float("Net Taxable VAT 21%")
    iva_27 = fields.Float("VAT 27%")
    neto_grav_iva_27 = fields.Float("Net Taxable VAT 27%")
    no_gravado = fields.Float(string="Non-Taxable")
    otros_tributos = fields.Float(string="Other Taxes")
    exento = fields.Float(string="Exempt")
    cae = fields.Char("CAE")

    @api.depends("invoice_number", "partner_vat", "partner_identification_type")
    def _compute_exists(self):
        for line in self:
            # Determine move types based on journal type
            if line.wizard_id.journal_id.type == "sale":
                move_types = ["out_refund", "out_invoice"]
            else:
                move_types = ["in_refund", "in_invoice"]

            anonymous_partner = line._get_anonymous_final_consumer()
            if anonymous_partner:
                partner_domain = [("partner_id", "=", anonymous_partner.id)]
            else:
                partner_domain = [("partner_id.vat", "=", line.partner_vat)]

            existing_invoice = line.env["account.move"].search(
                [
                    ("move_type", "in", move_types),
                    ("display_name", "ilike", line.invoice_number),
                    ("company_id", "=", line.wizard_id.company_id.id),
                ]
                + partner_domain,
                limit=1,
            )

            line.exists = bool(existing_invoice)

    def _get_anonymous_final_consumer(self):
        """Return 'Consumidor Final Anónimo' when the receiver has ARCA document type 99, else an empty recordset."""
        self.ensure_one()
        try:
            # pandas may give the code as a float, which reaches this Char field as "99.0"
            is_anonymous = float(self.partner_identification_type) == 99
        except (TypeError, ValueError):
            is_anonymous = False
        if not is_anonymous:
            return self.env["res.partner"]
        # par_cfa is noupdate data, so it can be missing in some databases
        return self.env.ref("l10n_ar.par_cfa", raise_if_not_found=False) or self.env["res.partner"]

    def _get_partner_by_vat(self):
        """
        Busca el proveedor en la tabla de proveedores
        :param vat: CUIT del proveedor
        :return: id del proveedor
        """
        self.ensure_one()

        anonymous_partner = self._get_anonymous_final_consumer()
        if anonymous_partner:
            return anonymous_partner

        partner = self.env["res.partner"].search([("vat", "=", self.partner_vat)], limit=1)

        if not partner:
            identification_type = self.env["l10n_latam.identification.type"].search(
                [("name", "ilike", self.partner_identification_type)], limit=1
            )

            partner = self.env["res.partner"].create(
                {
                    "name": self.partner_name,
                    "vat": self.partner_vat,
                    "l10n_latam_identification_type_id": identification_type.id,
                    "company_type": "company",
                }
            )
            # Si el tipo de identificación es CUIT (código AFIP 80), actualizamos los datos desde AFIP
            if partner.l10n_latam_identification_type_id.l10n_ar_afip_code == 80:
                partner.button_update_partner_data_from_afip()

        return partner

    def _get_document_type(self):
        """
        Busca el tipo de factura en la tabla de tipos de documento
        :param invoice_type: Tipo de factura (A, B, C, etc)
        :return: id del tipo de documento
        """
        self.ensure_one()
        # Extract the number before the hyphen
        invoice_type_code = self.document_type.split(" - ")[0].strip()

        # Search for the document type in the model l10n_latam.document.type
        document_type = self.env["l10n_latam.document.type"].search(
            [("code", "=", invoice_type_code), ("country_id.code", "=", "AR")], limit=1
        )

        if not document_type:
            raise UserError(_("No document type found for code: %s") % invoice_type_code)

        return document_type

    def _get_currency(self):
        """
        Busca la moneda en la tabla de monedas
        :param currency: Moneda (ARS, USD, etc)
        :return: id de la moneda
        """
        # Extract the number before the hyphen
        if self.currency == "$":
            currency_id = self.env["res.currency"].search([("name", "=", "ARS")], limit=1)
        else:
            currency_id = self.env["res.currency"].search(
                ["|", ("name", "=", self.currency), ("symbol", "=", self.currency)], limit=1
            )

        if not currency_id:
            raise UserError(_("No currency found for code: %s") % self.currency)

        return currency_id

    def _get_move_type(self):
        """
        Compute the move_type based on the document type and journal type.
        :return: move_type string
        """
        move_type = False
        document_type = self._get_document_type()
        is_sale = self.wizard_id.journal_id.type == "sale"

        if document_type.internal_type in ["invoice", "debit_note"]:
            move_type = "out_invoice" if is_sale else "in_invoice"
        elif document_type.internal_type == "credit_note":
            move_type = "out_refund" if is_sale else "in_refund"
        return move_type

    def _neto_sin_iva(self):
        """Neto a imputar como costo sin IVA: el total menos "Otros Tributos"
        (que se agregan aparte con el wizard de impuestos). Se usa tanto en el
        fallback de RI como en el flujo de Exento / Monotributo."""
        self.ensure_one()
        base_amount = self.amount_total
        if self.otros_tributos > 0:
            base_amount -= self.otros_tributos
        return base_amount

    # Definimos la funcion que crea las lineas de factura
    # con el precio unitario y los impuestos correspondientes

    def _create_line(self, price_unit, tax_ids):
        partner = self._get_partner_by_vat()
        vals = {
            "name": _("Created by invoice import"),
            "quantity": 1.0,
            "price_unit": price_unit,
            "tax_ids": [(6, 0, tax_ids)],
            "partner_id": partner.id,
        }
        return (0, 0, vals)

    def action_remove(self):
        wizard = self.mapped("wizard_id")
        self.unlink()
        # Re-open the same wizard in a modal to refresh only its content (lines)
        view = self.env.ref("l10n_ar_import_bill.view_afip_import_wizard_form", raise_if_not_found=False)
        action = {
            "type": "ir.actions.act_window",
            "res_model": "afip.import.wizard",
            "res_id": wizard.id if wizard else False,
            "view_mode": "form",
            "target": "new",
        }
        if view:
            action.update({"view_id": view.id, "views": [(view.id, "form")]})
        return action
