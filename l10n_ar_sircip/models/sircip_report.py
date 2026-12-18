##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
import io
import zipfile

from odoo import _, fields, models
from odoo.addons.l10n_ar_account_reports.models.helpers import (
    get_line_tax_base,
    get_pos_and_number,
    get_standard_lines_domain,
)
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round

# ARCA document code -> SIRCIP DDJJ document code (field 8)
_DOCUMENT_CODES = {
    "4": 3,  # receipts A, B and C
    "9": 3,
    "15": 3,
    "5": 4,  # cash sale notes A and B
    "10": 4,
    "19": 5,  # export invoice
    "20": 6,  # export debit note
    "21": 106,  # export credit note
    "17": 7,  # settlements
    "18": 7,
    "27": 7,
    "28": 7,
    "29": 7,
    "63": 7,
    "64": 7,
}
# Fallback by Odoo document type; other debits go as 20 and other credits as 120
_DOCUMENT_TYPES = {
    "invoice": 1,
    "debit_note": 2,
    "credit_note": 102,
}

# Record type (field 5) with no tax of its own; the rest come from account.tax.l10n_ar_sircip_record_type
_RECORD_INFORMATIVE = "2"


class L10n_ArSircipReportHandler(models.AbstractModel):
    _name = "l10n_ar.sircip.report.handler"
    _inherit = ["account.tax.report.handler"]
    _description = "Argentinian SIRCIP Report Custom Handler"

    def _custom_options_initializer(self, report, options, previous_options):
        super()._custom_options_initializer(report, options, previous_options=previous_options)
        options["buttons"].append(
            {
                "name": "TXT SIRCIP",
                "sequence": 30,
                "action": "export_file",
                "action_param": "sircip_txt",
                "file_export_type": "ZIP",
                "branch_allowed": True,
            }
        )

    def sircip_txt(self, options):
        """SIRCIP DDJJ: a ZIP with a single TXT, as the portal takes it."""
        if options.get("all_entries"):
            raise UserError(
                _(
                    "Can only generate TXT files using posted entries."
                    " Please remove Include unposted entries filter and try again"
                )
            )
        company_ids = self.env["account.report"].get_report_company_ids(options)
        rows = self._sircip_get_txt_rows(options, company_ids)
        content = "".join(",".join(row) + "\r\n" for row in rows)
        date_from = fields.Date.to_date(options["date"]["date_from"])
        date_to = fields.Date.to_date(options["date"]["date_to"])
        months = sorted({date_from.strftime("%Y%m"), date_to.strftime("%Y%m")})
        name = "_".join(["SIRCIP_DDJJ", *months])
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as zip_file:
            zip_file.writestr("%s.txt" % name, content)
        return {
            "file_name": "%s.zip" % name,
            "file_content": stream.getvalue(),
            "file_type": "zip",
        }

    def _report_custom_engine_sircip_ddjj_count(
        self, expressions, options, date_scope, current_groupby, next_groupby, offset=0, limit=None, warnings=None
    ):
        rows = self._sircip_report_rows(options)
        return {"result": None if rows is None else len(rows)}

    def _report_custom_engine_sircip_ddjj_total(
        self, expressions, options, date_scope, current_groupby, next_groupby, offset=0, limit=None, warnings=None
    ):
        rows = self._sircip_report_rows(options)
        return {"result": None if rows is None else sum(float(row[13]) for row in rows)}

    def _sircip_report_rows(self, options):
        """The TXT rows, for the record count and total amount the portal asks to type by hand. None if the TXT
        can not be built: the button shows why."""
        company_ids = self.env["account.report"].get_report_company_ids(options)
        try:
            return self._sircip_get_txt_rows({**options, "all_entries": False}, company_ids)
        except UserError:
            return None

    def _sircip_get_txt_lines(self, options, company_ids):
        return self.env["account.move.line"].search(
            [
                # Only sales: a SIRCIP perception suffered on a vendor bill is declared in SIFERE
                ("tax_line_id.type_tax_use", "=", "sale"),
                ("tax_line_id.l10n_ar_sircip_record_type", "!=", False),
                *get_standard_lines_domain(company_ids, options),
            ]
        )

    def _sircip_get_txt_rows(self, options, company_ids):
        """SIRCIP DDJJ TXT: 17-field CSV, one record per perception.

        Fields: 1 CUIT, 2 period CRC, 3 date, 4 regime (always 1), 5 record type, 6 exempt operation code
        (always 0), 7 delivery jurisdiction, 8 document type, 9 letter, 10 point of sale, 11 number, 12 base,
        13 aliquot, 14 amount (12 x 13 / 100, rounded to 2), 15 original document (credit notes), 16 refund CRC
        (not used yet), 17 ABM (A).

        Record types 1, 4 and 5 come from the line tax, also on credit notes, which go with negative amounts and
        the original invoice. Type 2 (informative, letter A) comes from the period invoices to those customers.
        Type 3 (excluded) is not supported yet.
        Sources: the SIRCIP record design and operating guide of the Comision Arbitral.
        """
        rows = []
        for line in self._sircip_get_txt_lines(options, company_ids):
            tax = line.tax_line_id
            sign = -1 if line.move_id.move_type == "out_refund" else 1
            rows.append(
                self._sircip_ddjj_row(
                    line.move_id,
                    line.date,
                    tax.l10n_ar_sircip_record_type,
                    sign * abs(get_line_tax_base(line)),
                    tax.amount,
                )
            )
        return rows + self._sircip_informative_rows(options, company_ids)

    def _sircip_ddjj_row(self, move, date, record_type, base, aliquot):
        partner = move.commercial_partner_id
        delivery_state = (move.partner_shipping_id or move.partner_id).state_id or partner.state_id
        if not delivery_state.jurisdiction_code:
            raise ValidationError(
                _(
                    "The delivery province of %(move)s has no jurisdiction code, required by the SIRCIP DDJJ.",
                    move=move.display_name,
                )
            )
        doc_type = move.l10n_latam_document_type_id
        pos, number = get_pos_and_number(move.l10n_latam_document_number or "")
        crc = self._sircip_crc(move)
        original_number = ""
        if move.move_type == "out_refund":
            original = move.reversed_entry_id or (
                move._found_related_invoice() if hasattr(move, "_found_related_invoice") else move.browse()
            )
            if not original:
                raise ValidationError(
                    _(
                        "Credit note %(move)s has no original invoice. It is mandatory in the SIRCIP DDJJ.",
                        move=move.display_name,
                    )
                )
            original_type = original.l10n_latam_document_type_id
            original_pos, original_doc_number = get_pos_and_number(original.l10n_latam_document_number or "")
            original_number = "%03d%s%05d%08d" % (
                self._sircip_document_code(original),
                original_type.l10n_ar_letter or "",
                int(original_pos or 0),
                int(original_doc_number or 0),
            )
            crc = self._sircip_crc(original)
        return [
            partner.ensure_vat(),
            crc,
            date.strftime("%d/%m/%Y"),
            "1",
            record_type,
            "0",
            delivery_state.jurisdiction_code,
            str(self._sircip_document_code(move)),
            doc_type.l10n_ar_letter or "",
            str(int(pos or 0)),
            str(int(number or 0)),
            "%.2f" % base,
            "%.2f" % aliquot,
            "%.2f" % float_round(base * aliquot / 100.0, precision_digits=2),
            original_number,
            "",
            "A",
        ]

    def _sircip_document_code(self, move):
        """SIRCIP DDJJ document code (field 8) of the move."""
        doc_type = move.l10n_latam_document_type_id
        code = _DOCUMENT_CODES.get(doc_type.code) or _DOCUMENT_TYPES.get(doc_type.internal_type)
        if code:
            return code
        return 120 if move.move_type == "out_refund" else 20

    def _sircip_padron_data(self, move):
        """SIRCIP padron data stored on the partner for the month of the move."""
        cache = self.env["l10n_ar.partner.tax"].search(
            [
                ("partner_id", "=", move.commercial_partner_id.id),
                ("tax_id.l10n_ar_sircip_record_type", "!=", False),
                ("from_date", "<=", move.date),
                ("to_date", ">=", move.date),
            ],
            limit=1,
        )
        return self.env["account.fiscal.position.l10n_ar_tax"]._sircip_parse_ref(cache.ref)

    def _sircip_crc(self, move):
        return self._sircip_padron_data(move)["crc"]

    def _sircip_informative_rows(self, options, company_ids):
        """Type 2 records: invoices of the period to letter A (0%) customers, delivered in any province, which
        carry no perception but must be declared."""
        invoices = self.env["account.move"].search(
            [
                ("company_id", "in", company_ids),
                ("move_type", "=", "out_invoice"),
                ("state", "=", "posted"),
                ("date", ">=", options["date"]["date_from"]),
                ("date", "<=", options["date"]["date_to"]),
                ("fiscal_position_id.l10n_ar_tax_ids.default_tax_id.l10n_ar_sircip_record_type", "!=", False),
            ],
            order="date, id",
        )
        rows = []
        for move in invoices:
            data = self._sircip_padron_data(move)
            if data["in_padron"] and not data["aliquot"]:
                rows.append(
                    self._sircip_ddjj_row(move, move.date, _RECORD_INFORMATIVE, abs(move.amount_untaxed_signed), 0.0)
                )
        return rows
