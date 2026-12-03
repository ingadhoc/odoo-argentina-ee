import logging

from odoo.upgrade import util

_logger = logging.getLogger(__name__)

MENDOZA_MODULE = "l10n_ar_account_tax_settlement_mendoza"


def migrate(cr, version):
    """Move the partner activities of 18.0 (afip.activity) to l10n_ar.arca.activity.

    In 18.0 l10n_ar_ux kept them in res_partner_afip_activity_rel. In 19.0 the field
    lives here, on l10n_ar.arca.activity, so the old links were left behind. Activities
    are matched by code; the codes that are not in the ARCA catalog are created, as the
    padron update does. Then afip.activity is removed, unless the Mendoza module still
    uses it.
    """
    if not util.table_exists(cr, "afip_activity"):
        _logger.info("Table afip_activity does not exist, nothing to migrate")
        return

    if util.table_exists(cr, "res_partner_afip_activity_rel"):
        cr.execute(
            """
            INSERT INTO l10n_ar_arca_activity (code, name, create_uid, create_date, write_uid, write_date)
            SELECT DISTINCT old.code, old.name, 1, now() AT TIME ZONE 'UTC', 1, now() AT TIME ZONE 'UTC'
              FROM afip_activity old
              JOIN res_partner_afip_activity_rel rel ON rel.afip_activity_id = old.id
             WHERE NOT EXISTS (SELECT 1 FROM l10n_ar_arca_activity new WHERE new.code = old.code)
            """
        )
        _logger.info("Created %s ARCA activities missing from the catalog", cr.rowcount)

        cr.execute(
            """
            INSERT INTO res_partner_arca_activity_rel (partner_id, arca_activity_id)
            SELECT DISTINCT rel.partner_id, new.id
              FROM res_partner_afip_activity_rel rel
              JOIN afip_activity old ON old.id = rel.afip_activity_id
              JOIN l10n_ar_arca_activity new ON new.code = old.code
              JOIN res_partner partner ON partner.id = rel.partner_id
            ON CONFLICT DO NOTHING
            """
        )
        _logger.info("Linked %s partner activities to l10n_ar.arca.activity", cr.rowcount)

    if util.module_installed(cr, MENDOZA_MODULE):
        _logger.info("%s is installed, keeping afip.activity", MENDOZA_MODULE)
        return

    util.remove_model(cr, "afip.activity")
