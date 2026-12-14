import re
import unicodedata

from odoo.addons.l10n_ar.tools.partner_identifiers import AR_CUIT_AFIP_CODE

#########
# helpers
#########


def is_identified_with_cuit(partner):
    """Whether the partner is identified with a CUIT, the only document some files take.

    Same rule as ``res.partner.ensure_vat()`` (``l10n_ar/models/res_partner.py``): the ARCA code
    of its identification is the CUIT one, and the number is set. The reports do not call
    ``ensure_vat`` because it raises on the first partner, and they report every offending
    document at once.
    """
    return partner.l10n_ar_afip_code == AR_CUIT_AFIP_CODE and bool(partner.vat)


# SIRTAC and SIRCIP suffered taxes have no state: they are found by their tax group name.
# Import dispatches (66/67) never carry them, so they are left out.
SIRTAC_SIRCIP_DOMAIN = [
    "&",
    "&",
    "&",
    ("tax_line_id.l10n_ar_state_id", "=", False),
    ("tax_line_id.country_code", "=", "AR"),
    "|",
    ("tax_line_id.tax_group_id.name", "ilike", "Sirtac"),
    ("tax_line_id.tax_group_id.name", "ilike", "Sircip"),
    "|",
    ("l10n_latam_document_type_id", "=", False),
    ("l10n_latam_document_type_id.code", "not in", ["66", "67"]),
]


def format_amount(amount, padding=15, decimals=2, sep=""):
    if amount < 0:
        template = "-{:0>%dd}" % (padding - 1 - len(sep))
    else:
        template = "{:0>%dd}" % (padding - len(sep))
    res = template.format(int(round(abs(amount) * 10**decimals, decimals)))
    if sep:
        res = f"{res[:-decimals]}{sep}{res[-decimals:]}"
    return res


def get_tax_rate(tax):
    """Rate of a tax as the files report it: always positive.

    Since 20.0 a withholding tax carries a negative ``amount``
    (``l10n_account_withholding_tax/models/account_tax.py``,
    ``_onchange_is_withholding_tax``), while a perception keeps it positive.
    The fiscal files report the rate without a sign, as in 19.
    """
    return abs(tax.amount)


def get_line_tax_base(move_line):
    tax = move_line.tax_line_id
    # Perceptions over part of the base (Santa Fe CM ratio) report the base stored when posting.
    if tax and tax._l10n_ar_get_perception_base_factor() != 1.0:
        return move_line.tax_base_amount
    return sum(move_line.move_id.line_ids.filtered(lambda x: tax in x.tax_ids).mapped("balance"))


def validate_document_numbers(move_lines):
    """Valida de una sola pasada el número de todos los comprobantes de `move_lines`.

    Llamarla antes de escribir un archivo: junta todos los comprobantes mal
    cargados y los informa juntos, en vez de cortar en el primero.

    No se mira `l10n_latam_document_type_id`: un comprobante cargado en un diario
    que no usa documentos se queda sin tipo, y aun así hay que informar su número
    (antes se colaba en el archivo con el campo vacío). Si ese es el caso, al no
    tener el formato adecuado de numeración probablemente lo capture
    `_validate_document_number_parts`.

    Se excluyen las líneas de un pago y no se pide `is_invoice()`: los archivos
    escriben el número de todas las líneas que no son de un pago, así que la
    validación tiene que cubrir ese mismo conjunto. Si no, un asiento manual con
    una línea de percepción se saltea la validación y termina reventando con el
    error crudo del parser, que es lo que este método viene a evitar. El pago sí
    queda afuera: informa el número del certificado de retención
    (`withholding_id.name`), no el de un comprobante.
    """
    moves = move_lines.filtered(lambda line: not line.payment_id).mapped("move_id")
    moves._validate_document_number_parts()
    return moves


def get_pos_and_number(full_number):
    """
    Para un numero nos fijamos si hay '-', si hay:
    * mas de 1, entonces devolvemos error
    * 1, entonces devolvemos las partes (solo parte númerica)
    * 0, entonces devolvemos '0' y parte númerica del número que se pasó
    """
    args = full_number.split("-")
    if len(args) == 1:
        # si no hay '-' tomamos punto de venta 0
        return ("0", re.sub("[^0-9]", "", args[0]))
    else:
        return re.sub("[^0-9]", "", args[0]), re.sub("[^0-9]", "", "".join(args[1:]))


def remove_accents_and_dieresis(input_str):
    """Suboptimal-but-better-than-nothing way to replace accented or dieresis-containing
    latin letters by an ASCII equivalent."""
    input_str = str(input_str)
    nkfd_form = unicodedata.normalize("NFKD", input_str)
    return "".join([c for c in nkfd_form if not unicodedata.combining(c)])


def get_standard_lines_domain(company_ids, options):
    domain = [("company_id", "in", company_ids)]
    state = options.get("all_entries") and "all" or "posted"
    if state and state.lower() != "all":
        domain += [("move_id.state", "=", state)]
    if options.get("date").get("date_to"):
        domain += [("date", "<=", options["date"]["date_to"])]
    if options.get("date").get("date_from"):
        domain += [("date", ">=", options["date"]["date_from"])]
    return domain
