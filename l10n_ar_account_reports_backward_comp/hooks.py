from odoo.tools import SQL
from odoo.tools.sql import table_exists

EARNINGS_APPLIED_XMLID_NAMES = (
    "ri_tax_retencion_ganancias_aplicada",
    "ri_tax_withholding_ganancias_applied",
)
# Left by odoo-upgrade (scripts/pre_odoo/180_190/080-backup_is_backward_tax.py) before the pass to 19
BACKWARD_TAX_BACKUP_TABLE = "account_tax_is_backward_tax_bu"


def post_init_hook(env):
    _restore_is_backward_tax(env)
    # Archive the earnings withholding tax migrated from the previous version, as an active one
    # with is_backward_tax would be treated as created in the new version.
    companies = env["res.company"].search(
        [("chart_template", "in", ("ar_base", "ar_ri", "ar_ex")), ("parent_id", "=", False)]
    )
    xmlid_names = [f"{company.id}_{name}" for company in companies for name in EARNINGS_APPLIED_XMLID_NAMES]
    xmlids = env["ir.model.data"].search([("model", "=", "account.tax"), ("name", "in", xmlid_names)])
    taxes = env["account.tax"].with_context(active_test=False).browse(xmlids.mapped("res_id")).exists()
    taxes.filtered(lambda tax: tax.active or not tax.is_backward_tax).write({"is_backward_tax": True, "active": False})


def _restore_is_backward_tax(env):
    # The pass to 19 drops the column that the previous version module declared, so it comes back empty
    if not table_exists(env.cr, BACKWARD_TAX_BACKUP_TABLE):
        return
    env.cr.execute(
        SQL(
            "UPDATE account_tax SET is_backward_tax = TRUE WHERE id IN (SELECT id FROM %s)",
            SQL.identifier(BACKWARD_TAX_BACKUP_TABLE),
        )
    )
    env["account.tax"].invalidate_model(["is_backward_tax"])
