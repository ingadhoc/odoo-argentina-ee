import re
import unicodedata

<<<<<<< bf5f69350ea4c4c2cf0fa900719a22594836fc18
from odoo.addons.l10n_ar.tools.partner_identifiers import AR_CUIT_AFIP_CODE
from odoo.exceptions import UserError
||||||| e81f13884c4b63351b3c89457e0f84cf7e5347c9
from odoo.tools import ustr
=======
from odoo import fields
from odoo.tools import ustr
>>>>>>> 1e9b945b4432efa726231b00aebea8653b4ac753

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


def get_withholding_base_amount(move_line):
    """Base of the withholding of a payment journal item, in company currency (ARS).

    Since 20.0 ``base_amount`` and ``amount`` of ``account.payment.withholding.line`` are in the
    payment currency (``l10n_account_withholding_tax``), while the files report the withholding
    in ARS, as it is computed and certified. ``_get_company_currency_amounts`` (``l10n_ar_tax``)
    gives the ARS values the journal item and the certificate use: the stored ones of an AR
    payment pro payment, or the line converted at the rate of the payment.

    A withholding already in ARS reports its base as is, so a payment in pesos reports what it
    always did. A journal item without a withholding line (a manual entry, the reversal of a
    payment entry) reports a base of 0, as reading ``withholding_id.base_amount`` did.

    A line in another currency with a base and no ARS value for it (left empty, as in incomplete
    migrated data) would report a base of 0 without anyone noticing, so it raises instead.
    """
    withholding = move_line.withholding_id
    if not withholding:
        return 0.0
    if withholding.comodel_currency_id == withholding.comodel_company_currency_id:
        return withholding.base_amount
    base_amount = withholding._get_company_currency_amounts()["base_amount"]
    if withholding.comodel_company_currency_id.is_zero(base_amount) and not withholding.comodel_currency_id.is_zero(
        withholding.base_amount
    ):
        payment = withholding.payment_id
        raise UserError(
            move_line.env._(
                "The withholding '%(withholding)s' of payment '%(payment)s' (id: %(payment_id)s) has a base"
                " in %(currency)s but not in %(company_currency)s, so the file cannot report it. Check the"
                " exchange rate of the payment and the %(company_currency)s base of the withholding.",
                withholding=withholding.display_name,
                payment=payment.display_name,
                payment_id=payment.id,
                currency=withholding.comodel_currency_id.name,
                company_currency=withholding.comodel_company_currency_id.name,
            )
        )
    return base_amount


def get_payment_total_company_currency(payment):
    """``payment_total`` of a payment in company currency (ARS), at the rates the payment was valued with.

    ``payment_total`` is in ``destination_currency_id`` (``account_payment_pro``): the company
    currency (C) when the payment reconciles in it, else the counterpart currency (B), which can
    be the payment currency (A) or another one, as when an ARS journal pays a USD bill.

    In C it is reported as is. In B it is not converted back from ``payment_total``: that one is
    already rounded to the cents of B, and going back to C multiplies that rounding by the rate
    (some pesos with a strong B). As ``_compute_payment_total`` does when it reconciles in C, the
    amount of the payment goes from A to C with ``accounting_rate`` (A per C), from
    ``amount_exact`` to avoid its rounding too. An empty rate counts as 1, as
    ``account_payment_pro`` does. The write-off is in B and goes to C at the rate of the day and not at
    the one of the payment, because that is how ``_prepare_move_lines_per_type`` books it.

    The main payment of a bundle (``l10n_ar_payment_bundle``, not a dependency) always has amount 0:
    as in its ``_compute_payment_total``, the total adds the linked payments, negative when they go in
    the opposite direction, and the withholdings, here in ARS.
    """
    is_bundle = "is_main_payment" in payment._fields and payment.is_main_payment
    currency = payment.destination_currency_id
    company_currency = payment.company_currency_id
    if not currency or currency == company_currency:
        return payment.payment_total
    accounting_rate = payment.accounting_rate or 1.0
    total = (payment.amount_exact or payment.amount) / accounting_rate
    if payment.write_off_amount:
        total += currency._convert(payment.write_off_amount, company_currency, payment.company_id, payment.date)
    if is_bundle:
        for linked in payment.link_payment_ids:
            sign = 1 if linked.payment_type == payment.payment_type else -1
            total += sign * get_payment_total_company_currency(linked)
        total += sum(line._get_company_currency_amounts()["amount"] for line in payment.withholding_line_ids)
    return company_currency.round(total)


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
    # A date picked by hand reaches the export as a datetime with timezone until the report reloads
    if options.get("date").get("date_to"):
        domain += [("date", "<=", fields.Date.to_date(options["date"]["date_to"]))]
    if options.get("date").get("date_from"):
        domain += [("date", ">=", fields.Date.to_date(options["date"]["date_from"]))]
    return domain
