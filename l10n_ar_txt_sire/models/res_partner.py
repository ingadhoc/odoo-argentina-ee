from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    sire_aplica_cdi = fields.Boolean(
        string="Aplica CDI", help="Campo para archivo txt Ganancias SIRE. Marcar si aplica CDI"
    )
    sire_aplica_acrecentamiento = fields.Boolean(
        string="Aplica acrecentamiento", help="Campo para archivo txt Ganancias SIRE. Marcar si aplica CDI"
    )
    sire_codigo_alicuota = fields.Char(size=4)
    sire_person_type = fields.Selection(
        [("F", "Física"), ("J", "Jurídica")],
        string="Tipo de persona SIRE",
        help="Campo para archivo txt Ganancias SIRE. Decide el tipo de persona que informa el F2003 (campo 27),"
        " cuál de los dos CUIT del país se usa como clave del retenido (campo 23) y si se piden el país y la"
        " fecha de nacimiento (campos 28 y 29).",
    )
    sire_born_country_id = fields.Many2one("res.country", string="País de Nacimiento", ondelete="restrict")
    sire_birthdate = fields.Date(string="Fecha de Nacimiento")
