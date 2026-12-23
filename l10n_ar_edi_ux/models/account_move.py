import logging
from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning, UserError
from odoo.tools.misc import format_date
from requests.exceptions import RequestException
from zeep.exceptions import TransportError

_logger = logging.getLogger(__name__)

# Data ARCA already has for an accepted document: changing it in Odoo leaves both out of sync.
L10N_AR_FISCAL_FIELDS = (
    "partner_id",
    "invoice_date",
    "journal_id",
    "move_type",
    "l10n_latam_document_type_id",
    "currency_id",
    "invoice_currency_rate",
    "name",
    "l10n_ar_afip_auth_code",
    "l10n_ar_afip_result",
)
L10N_AR_FISCAL_LINE_FIELDS = ("quantity", "price_unit", "discount", "tax_ids")


class AccountMove(models.Model):
    _inherit = "account.move"

    l10n_ar_boarding_permission_ids = fields.Many2many(
        "l10n_ar.boarding_permission",
        string="Boarding Permission",
        check_company=True,
        ondelete="restrict",
        help="This information is only sent if the invoice is an export invoice and the 'AFIP Concept' is 'Products / Definitive export of goods'.",
    )

    # Esto se podria sugerir para hacerlo en odoo oficial
    l10n_ar_afip_service_start = fields.Date(copy=False)
    l10n_ar_afip_service_end = fields.Date(copy=False)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_l10n_ar_afip_authorized(self):
        authorized = self.filtered(lambda x: x.journal_id.l10n_ar_afip_ws and x.l10n_ar_afip_result in ("A", "O"))
        if authorized:
            raise UserError(
                _(
                    "You can't delete documents already authorized in ARCA (they have a CAE): %(documents)s.\n"
                    "Issue a credit note to cancel them. Deleting an authorized document puts the numbering "
                    "out of sync with ARCA and can cause errors in your tax returns.",
                    documents=", ".join(authorized.mapped("display_name")),
                )
            )

    def _l10n_ar_fiscal_locked(self):
        """Documents accepted by ARCA in production. Testing databases are left out so sequences can still be
        tried there. A CAE typed by hand has no ARCA result, so it is not locked either."""
        return self.filtered(
            lambda x: x.journal_id.l10n_ar_afip_ws
            and x.l10n_ar_afip_result in ("A", "O")
            and x.company_id.l10n_ar_afip_ws_environment == "production"
        )

    def _l10n_ar_check_fiscal_lock(self, labels):
        locked = self._l10n_ar_fiscal_locked()
        if locked:
            raise UserError(
                _(
                    "These documents were already accepted by ARCA, so their fiscal data can't be changed: "
                    "%(documents)s.\nFields: %(fields)s.\n\n"
                    "To correct them, issue a credit note and a new document.",
                    documents=", ".join(locked.mapped("display_name")),
                    fields=", ".join(labels),
                )
            )

    def write(self, vals):
        if changed := [name for name in L10N_AR_FISCAL_FIELDS if name in vals]:
            self._l10n_ar_check_fiscal_lock([self._fields[name]._description_string(self.env) for name in changed])
        return super().write(vals)

    def _found_related_invoice(self):
        """
        TODO borrar cuando se mezcle https://github.com/odoo/enterprise/pull/12972/files
        """
        res = super()._found_related_invoice()
        if (
            not res
            and self.l10n_latam_document_type_id.internal_type in ["credit_note", "debit_note"]
            and self.sudo().env.ref("base.module_sale").state == "installed"
        ):
            original_entry = (
                self.mapped("invoice_line_ids.sale_line_ids.invoice_lines")
                .filtered(
                    lambda x: (
                        x.move_id.l10n_latam_document_type_id.country_id.code == "AR"
                        and x.move_id.l10n_latam_document_type_id.internal_type
                        != self.l10n_latam_document_type_id.internal_type
                        and x.move_id.l10n_ar_afip_result in ["A", "O"]
                        and x.move_id.l10n_ar_afip_auth_code
                    )
                )
                .mapped("move_id")
            )
            return original_entry and original_entry[0] or res
        return res

    def _check_vat_condition(self):
        """Return the AFIP code of the VAT condition of the partner"""
        self.ensure_one()
        vat_condition = self.partner_id.l10n_ar_afip_responsibility_type_id.code
        if not vat_condition:
            raise UserError(
                _(
                    "The partner %s does not have an ARCA Responsibility configured. Please set the ARCA Responsibility Type in the partner's configuration to validate the invoice."
                )
                % self.partner_id.name
            )

    def _l10n_ar_do_afip_ws_request_cae(self, client, auth, transport):
        """Check if the partner has CondicionIVAReceptorId configured."""
        for inv in self.filtered(lambda x: x.journal_id.l10n_ar_afip_ws and not x.l10n_ar_afip_auth_code):
            inv._check_vat_condition()
        try:
            return super()._l10n_ar_do_afip_ws_request_cae(client, auth, transport)
        except (RequestException, TransportError) as error:
            connection = self.env["l10n_ar.afipws.connection"]
            kind = connection._l10n_ar_arca_error_kind(error, request_sent=True)
            if not kind:
                raise
            _logger.info("ARCA CAE request failed (%s): %r", kind, error)
            raise UserError(connection._l10n_ar_arca_error_message(kind)) from error

    def _l10n_ar_get_wrong_afip_dates(self):
        """Electronic sale documents in self dated before the last document of their journal and type
        authorized in ARCA, as a list of (move, last date). One query for the whole batch."""
        # ARCA's allowed date range (N-5 products, N-10 services, MiPyME N-5/N+1) is not checked on purpose:
        # it is a corner case; add it here if it turns out to be needed.
        moves = self.filtered(
            lambda x: x.journal_id.type == "sale"
            and x.journal_id.l10n_ar_afip_ws
            and x.l10n_latam_document_type_id
            and not x.l10n_ar_afip_auth_code
        )
        if not moves:
            return []
        last_dates = {
            (journal.id, document_type.id): last_date
            for journal, document_type, last_date in self._read_group(
                [
                    ("journal_id", "in", moves.journal_id.ids),
                    ("l10n_latam_document_type_id", "in", moves.l10n_latam_document_type_id.ids),
                    ("state", "=", "posted"),
                    ("l10n_ar_afip_auth_code", "!=", False),
                ],
                groupby=["journal_id", "l10n_latam_document_type_id"],
                aggregates=["invoice_date:max"],
            )
        }
        today = fields.Date.context_today(self)
        wrong = []
        for move in moves:
            last_date = last_dates.get((move.journal_id.id, move.l10n_latam_document_type_id.id))
            if last_date and last_date > (move.invoice_date or today):
                wrong.append((move, last_date))
        return wrong

    def _l10n_ar_check_afip_date_order(self):
        """ARCA rejects (error 10016) a document dated before the last one authorized for that type.

        All the wrong documents are reported at once, and the action only fixes and posts those."""
        wrong = self._l10n_ar_get_wrong_afip_dates()
        if not wrong:
            return
        today = fields.Date.context_today(self)
        moves = self.browse([move.id for move, _last_date in wrong])
        context = {"active_model": "account.move", "active_id": moves[0].id, "active_ids": moves.ids}
        action_id = self.env.ref("l10n_ar_edi_ux.action_l10n_ar_set_last_afip_date").id
        rate_note = ""
        if any(move.currency_id != move.company_currency_id for move in moves):
            rate_note = "\n\n" + _("In foreign currency documents the new date also updates the exchange rate.")
        if len(wrong) == 1:
            move, last_date = wrong[0]
            raise RedirectWarning(
                _(
                    "There is already a document %(document_type)s of journal %(journal)s dated %(last_date)s. "
                    "ARCA doesn't accept a document with an earlier date (%(date)s).",
                    document_type=move.l10n_latam_document_type_id.name,
                    journal=move.journal_id.name,
                    last_date=format_date(self.env, last_date),
                    date=format_date(self.env, move.invoice_date or today),
                )
                + rate_note,
                action_id,
                _("Set date to %s and post", format_date(self.env, last_date)),
                context,
            )
        lines = "\n".join(
            _(
                "* %(move)s (%(partner)s), dated %(date)s: there is already a %(document_type)s "
                "of journal %(journal)s dated %(last_date)s",
                move=move.display_name,
                partner=move.partner_id.display_name,
                date=format_date(self.env, move.invoice_date or today),
                document_type=move.l10n_latam_document_type_id.name,
                journal=move.journal_id.name,
                last_date=format_date(self.env, last_date),
            )
            for move, last_date in wrong
        )
        raise RedirectWarning(
            _(
                "These documents are dated before the last document of the same type already authorized in ARCA, "
                "and ARCA would reject them:\n%(lines)s\n\n"
                "None of the selected documents was posted.",
                lines=lines,
            )
            + rate_note,
            action_id,
            _("Fix the dates of these %s documents and post them", len(wrong)),
            context,
        )

    def l10n_ar_action_set_last_afip_date(self):
        """Set on each wrong draft the date of the last document of its journal and type, and post them."""
        by_date = defaultdict(lambda: self.browse())
        for move, last_date in self.filtered(lambda x: x.state == "draft")._l10n_ar_get_wrong_afip_dates():
            by_date[last_date] |= move
        moves = self.browse()
        for last_date, date_moves in by_date.items():
            date_moves.invoice_date = last_date
            moves |= date_moves
        moves.action_post()
        return {"type": "ir.actions.client", "tag": "soft_reload"}

    def _post(self, soft=True):
        """Be able to validate electronic vendor bills that are type ARCA POS"""
        # l10n_ar_edi numbers and sends documents in recordset order, which comes as 'date desc' from
        # the batch wizard: ARCA would reject (10016) every document after a later-dated one.
        if len(self) > 1 and any(move.journal_id.l10n_ar_afip_ws for move in self):
            today = fields.Date.context_today(self)
            self = self.sorted(lambda x: (x.invoice_date or today, x.id))
        purchase_ar_edi_invoices = self.filtered(
            lambda x: x.journal_id.type == "purchase" and x.journal_id.l10n_ar_is_pos and x.journal_id.l10n_ar_afip_ws
        )

        # Send invoices to ARCA and get the return info
        validated = error_vendor_bill = self.env["account.move"]
        for bill in purchase_ar_edi_invoices:
            # If we are on testing environment and we don't have certificates we validate only locally.
            # This is useful when duplicating the production database for training purpose or others
            if bill._is_dummy_afip_validation():
                bill._dummy_afip_validation()
                super(AccountMove, bill)._post(soft=soft)
                validated += bill
                continue

            client, auth, transport = bill.company_id._l10n_ar_get_connection(
                bill.journal_id.l10n_ar_afip_ws
            )._get_client(return_transport=True)
            super(AccountMove, bill)._post(soft=soft)
            return_info = bill._l10n_ar_do_afip_ws_request_cae(client, auth, transport)
            if return_info:
                error_vendor_bill = bill
                break
            validated += bill

            # If we get CAE from AFIP then we make commit because we need to save the information returned by AFIP
            # in Odoo for consistency, this way if an error ocurrs later in another invoice we will have the ones
            # correctly validated in AFIP in Odoo (CAE, Result, xml response/request).
            if not self.env.context.get("l10n_ar_invoice_skip_commit"):
                # TODO ver de utilizar savepoints: https://github.com/OCA/odoo-community.org/blob/master/website/Contribution/CONTRIBUTING.rst#never-commit-the-transaction
                self.env.cr.commit()  # pragma pylint: disable=invalid-commit

        if error_vendor_bill:
            msg = (
                _("We could not validate the vendor bill in AFIP")
                + (
                    _(' "%s" %s. ') % (error_vendor_bill.partner_id.name, error_vendor_bill.display_name)
                    if error_vendor_bill.exists()
                    else _(". ")
                )
                + _("This is what we get:\n%s\n\nPlease make the required corrections and try again") % (return_info)
            )
            # if we've already validate any invoice, we've commit and we want to inform which invoices were validated
            # which one were not and the detail of the error we get. This ins neccesary because is not usual to have a
            # raise with changes commited on databases
            if validated:
                unprocess = self - validated - error_vendor_bill
                msg = _(
                    "Some vendor bills where validated in AFIP but as we have an error with one vendor bill the batch validation was stopped\n"
                    "\n* These vendor bills were validated:\n   * %s\n"
                    % ("\n   * ".join(validated.mapped("name")))
                    + "\n* These vendor bills weren't validated:\n%s\n"
                    % (
                        "\n".join(
                            [
                                '   * %s: "%s" amount %s'
                                % (item.display_name, item.partner_id.name, item.amount_total_signed)
                                for item in unprocess
                            ]
                        )
                    )
                    + "\n\n\n"
                    + msg
                )
            raise UserError(msg)

        return super(AccountMove, self - purchase_ar_edi_invoices)._post(soft=soft)

    def _get_permissions(self):
        """Get 'permiso de embarque' for foreign invoices."""
        self.ensure_one()
        res = []
        invalid_permissions = self.check_valid_boarding_permission()
        if invalid_permissions:
            invalid_permissions_str = "\n".join(invalid_permissions)
            raise UserError(_("Invalid boarding permissions:\n %s") % invalid_permissions_str)
        for permiso in self.l10n_ar_boarding_permission_ids:
            res.append({"Id_permiso": permiso.number, "Dst_merc": permiso.dst_country.l10n_ar_afip_code})
        return res

    @api.model
    def wsfex_get_cae_request(self, last_id, client):
        """Set permiso de embarque to foreign invoice."""
        res = super(AccountMove, self).wsfex_get_cae_request(last_id, client)
        if int(self.l10n_latam_document_type_id.code) == 19 and int(self.l10n_ar_afip_concept) == 1:
            ArrayOfPermisions = client.get_type("ns0:ArrayOfPermiso")
            permisos = self._get_permissions()
            permiso_existente = "S" if permisos else "N"
            res.update({"Permisos": ArrayOfPermisions(permisos) if permisos else None})
            res.update({"Permiso_existente": permiso_existente})
        return res

    def _get_line_details(self, base_lines=None):
        """In wsfex, upstream sends Pro_qty 0 for down payment / negative lines but keeps the UoM code,
        so ARCA rejects the item (error 1780). Send 97 / 99 as Pro_umed, as ARCA expects."""
        details = super()._get_line_details(base_lines=base_lines)
        if self.journal_id.l10n_ar_afip_ws != "wsfex":
            return details
        for values, base_line in zip(details, base_lines):
            if values["Pro_umed"] in ("97", "99", "00"):
                continue
            line = base_line["record"]
            if line._get_downpayment_lines():
                values["Pro_umed"] = "97"
            elif line.price_unit < 0:
                values["Pro_umed"] = "99"
        return details

    def check_valid_boarding_permission(self):
        """This method is used to verify that the Permisos de embarque entered on the export invoice are valid. Receives the authentication credentials, cuit of the represented user, código de despacho and destination country and verifies their existence in the base de datos aduanera."""
        client, auth = self.company_id._l10n_ar_get_connection(self.journal_id.l10n_ar_afip_ws)._get_client()
        valid_permissions = []
        invalid_permissions = []
        for perm in self.l10n_ar_boarding_permission_ids:
            response = client.service["FEXCheck_Permiso"](
                auth, ID_Permiso=perm.number, Dst_merc=int(perm.dst_country.l10n_ar_afip_code)
            )
            permission_status = response["FEXResultGet"]["Status"]
            if permission_status == "OK":
                valid_permissions.append(perm.display_name)
            else:
                invalid_permissions.append(perm.display_name)
        valid_permissions_str = ", ".join(valid_permissions)
        invalid_permissions_str = ", ".join(invalid_permissions)
        msg = (
            _("Valid boarding permissions: %s") % valid_permissions_str
            + _(". Invalid boarding permissions: %s") % invalid_permissions_str
        )
        self.message_post(body=msg)
        return invalid_permissions

    def _is_dummy_afip_validation(self):
        # EXTENDS l10n_ar_edi
        """Original method was not compatible with the new branch approarch.

        With this extension we modify that logic: if we have not certificate, but have an ancestor
        (parent, grandparent, …) that has certificate and shares the same CUIT, we skip the dummy
        and force to continue with afip validation.  This supports multi-level branch hierarchies."""
        self.ensure_one()
        company = self.company_id
        if (
            company._get_environment_type() == "testing"
            and not company.sudo().l10n_ar_afip_ws_crt_id
            and company._l10n_ar_get_cert_ancestor()
        ):
            return False
        return super()._is_dummy_afip_validation()

    def action_post(self):
        for move in self.filtered(lambda x: x.journal_id.l10n_ar_is_pos and x.journal_id.l10n_ar_afip_ws):
            # If the related document (e.g., the source invoice of an electronic
            # credit/debit note) is still in draft state, it does not yet have a
            # definitive number or date, causing the AFIP related-document payload
            # generation to fail with a generic error. Validate this condition upfront
            # and provide a clear message indicating that the related document must be
            # posted first.
            related_inv = move._found_related_invoice()
            if related_inv and related_inv.state != "posted" and not self.env.context.get("invoice_gathering"):
                raise UserError(
                    _(
                        "Cannot electronically validate '%(move)s' because the related "
                        "document '%(related)s' is still in draft state. Please post the "
                        "related document before issuing the electronic credit/debit note.",
                        move=move.display_name,
                        related=related_inv.display_name,
                    )
                )

        self._l10n_ar_check_afip_date_order()
        return super().action_post()
