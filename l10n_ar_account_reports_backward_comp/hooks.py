from odoo.tools import SQL
from odoo.tools.sql import column_exists, table_exists

EARNINGS_APPLIED_XMLID_NAMES = (
    "ri_tax_retencion_ganancias_aplicada",
    "ri_tax_withholding_ganancias_applied",
)


def post_init_hook(env):
    # This module adds is_backward_tax, so taxes of the previous version can only be flagged once it is installed.
    _flag_partner_alicuot_taxes(env)
    _flag_earnings_table_taxes(env)
    _archive_earnings_applied_taxes(env)


def _flag_partner_alicuot_taxes(env):
    """Flag and archive the old taxes whose rate came from the partner aliquots (perceptions and withholdings)."""
    cr = env.cr
    if not table_exists(cr, "res_partner_arba_alicuot"):
        return
    conditions = [SQL("(at.amount_type = 'partner_tax' AND at.type_tax_use = 'sale')")]
    if column_exists(cr, "account_tax", "withholding_type"):
        conditions.append(
            SQL("(at.withholding_type = 'partner_tax' AND at.l10n_ar_withholding_payment_type = 'supplier')")
        )
    rows = env.execute_query(
        SQL(
            """
            SELECT DISTINCT at.id
            FROM res_partner_arba_alicuot rpa
            JOIN account_account_tag_account_tax_repartition_line_rel atrl_rel
                ON atrl_rel.account_account_tag_id = rpa.tag_id
            JOIN account_tax_repartition_line atrl ON atrl.id = atrl_rel.account_tax_repartition_line_id
            JOIN account_tax at ON atrl.tax_id = at.id
            WHERE (rpa.to_date > (CURRENT_DATE - INTERVAL '3 months') OR rpa.to_date IS NULL)
                AND atrl.repartition_type = 'tax'
                AND atrl.document_type = 'invoice'
                AND (%s)
            """,
            SQL(" OR ").join(conditions),
        )
    )
    _flag_backward_taxes(env, [row[0] for row in rows])


def _flag_earnings_table_taxes(env):
    """Flag the old generic earnings taxes (the ones that used the earnings table) of Argentine companies."""
    cr = env.cr
    if not column_exists(cr, "account_tax", "withholding_type"):
        return
    rows = env.execute_query(
        SQL(
            """
        SELECT at.id
        FROM account_tax at
        JOIN res_company rc ON rc.id = at.company_id
        JOIN res_partner rp ON rp.id = rc.partner_id
        JOIN res_country country ON country.id = rp.country_id
        WHERE at.withholding_type = 'tabla_ganancias' AND country.code = 'AR'
        """
        )
    )
    _flag_backward_taxes(env, [row[0] for row in rows], {"l10n_ar_tax_type": "earnings"})


def _archive_earnings_applied_taxes(env):
    """Archive the applied earnings withholding migrated from the previous version, as an active one flagged with
    is_backward_tax would be treated as created in the new version."""
    companies = env["res.company"].search(
        [("chart_template", "in", ("ar_base", "ar_ri", "ar_ex")), ("parent_id", "=", False)]
    )
    xmlid_names = [f"{company.id}_{name}" for company in companies for name in EARNINGS_APPLIED_XMLID_NAMES]
    xmlids = env["ir.model.data"].search([("model", "=", "account.tax"), ("name", "in", xmlid_names)])
    taxes = env["account.tax"].with_context(active_test=False).browse(xmlids.mapped("res_id")).exists()
    taxes.filtered(lambda tax: tax.active or not tax.is_backward_tax).write({"is_backward_tax": True, "active": False})


def _flag_backward_taxes(env, tax_ids, extra_values=None):
    # An active tax flagged as backward is treated as created in the new version, so it is archived as well.
    taxes = env["account.tax"].with_context(active_test=False).browse(tax_ids).exists()
    taxes = taxes.filtered(lambda tax: tax.active or not tax.is_backward_tax)
    if taxes:
        taxes.write({"is_backward_tax": True, "active": False, **(extra_values or {})})
