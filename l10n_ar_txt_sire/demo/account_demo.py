##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
import logging

from odoo import Command, api, fields, models

_logger = logging.getLogger(__name__)

# Los dos archivos informan universos distintos de contactos, así que no pueden salir del
# mismo pago: el F2003 es de sujetos del exterior, que no tienen CUIT, y el F2004 informa
# el CUIT del retenido. Por eso la demo arma una factura y un pago por archivo.
#
# Los códigos de régimen salen de la tabla REGIMEN de ARCA, una por impuesto. El de SUSS
# (740, 2,5%) y el de "otros" de IVA (499) son los que usan la personalización de Sinax y
# l10n_ar_account_reports; el de beneficiarios del exterior es un valor de demo, porque no
# tenemos su tabla a mano.
# Todo lo que crea la demo lleva el prefijo "demo - sire" en el nombre, para que se
# distinga de los impuestos y contactos de una base real.
DEMO_TAXES = [
    ("tax_group_withholding_sire_vat", "demo - sire VAT WTH", "499", -3.0),
    ("tax_group_withholding_sire_foreign_profits", "demo - sire Foreign Beneficiaries Profits WTH", "001", -10.0),
    ("tax_group_withholding_sire_suss", "demo - sire SUSS WTH", "740", -2.5),
]


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    @api.model
    def _install_l10n_ar_txt_sire_demo(self, companies):
        for company in companies:
            self.with_company(company)._l10n_ar_txt_sire_load_demo(company)

    def _l10n_ar_txt_sire_load_demo(self, company):
        """Una factura y un pago por archivo, con las retenciones que cada uno informa."""
        taxes = self._l10n_ar_txt_sire_demo_taxes(company)
        if not taxes:
            _logger.warning("l10n_ar_txt_sire: sin los grupos de impuestos de SIRE, no se carga la demo")
            return

        # F2003: proveedor del exterior, con la retención de ganancias de beneficiarios
        # del exterior. El contacto se informa como persona jurídica, así que el archivo
        # no pide datos de nacimiento.
        foreign = self.env["res.partner"].create(
            {
                "name": "demo - sire Consultora del Exterior LLC",
                "vat": "US998877665",
                "country_id": self.env.ref("base.us").id,
                "street": "1200 Brickell Ave",
                "city": "Miami",
                "l10n_ar_afip_responsibility_type_id": self.env.ref("l10n_ar.res_EXT_Prov").id,
                "sire_person_type": "J",
                "supplier_rank": 1,
            }
        )
        payment = self._l10n_ar_txt_sire_demo_invoice_and_payment(
            company,
            foreign,
            "Servicios de consultoría del exterior",
            150000.0,
            taxes["tax_group_withholding_sire_foreign_profits"],
            "0001-00000001",
            1,
        )
        if payment:
            # Datos que el F2003 informa del pago (campos 20, 21 y 22). es_sire se escribe
            # acá porque lo enciende un onchange, que no corre al crear el pago por código.
            payment.write(
                {
                    "es_sire": True,
                    "sire_aplica_cdi": True,
                    "sire_codigo_alicuota": "0012",
                    "sire_aplica_acrecentamiento": False,
                }
            )

        # F2004 y sección de IVA: proveedor local con CUIT, con la retención de seguridad
        # social y la de IVA. La de IVA no tiene archivo en este módulo: alimenta la
        # sección de la declaración.
        local = self.env["res.partner"].create(
            {
                "name": "demo - sire Servicios Generales SRL",
                "vat": "30711725527",
                "country_id": self.env.ref("base.ar").id,
                "l10n_ar_afip_responsibility_type_id": self.env["l10n_ar.afip.responsibility.type"]
                .search([("code", "=", "1")], limit=1)
                .id,
                "supplier_rank": 1,
            }
        )
        self._l10n_ar_txt_sire_demo_invoice_and_payment(
            company,
            local,
            "Servicio de limpieza",
            80000.0,
            taxes["tax_group_withholding_sire_suss"] + taxes["tax_group_withholding_sire_vat"],
            "0001-00000002",
            2,
        )

    def _l10n_ar_txt_sire_demo_taxes(self, company):
        """Las retenciones de la demo, una por grupo de SIRE.

        Se copian de una retención de compras de la compañía para no repetir acá sus
        cuentas y su repartición, que salen del plan de cuentas.
        """
        base_tax = self.env["account.tax"].search(
            [
                ("company_id", "=", company.id),
                ("is_withholding_tax", "=", True),
                ("type_tax_use", "=", "purchase"),
                ("l10n_ar_state_id", "=", False),
                ("amount_type", "=", "percent"),
                ("amount", "!=", 0),
            ],
            limit=1,
        )
        if not base_tax:
            return {}
        taxes = {}
        for xml_id, name, code, amount in DEMO_TAXES:
            group = self.ref(xml_id, raise_if_not_found=False)
            if not group:
                return {}
            tax = base_tax.copy({"name": name, "tax_group_id": group.id, "amount": amount})
            # l10n_ar_code no se copia, así que se escribe después: es de donde los dos
            # archivos sacan el régimen.
            tax.l10n_ar_code = code
            taxes[xml_id] = tax
        return taxes

    def _l10n_ar_txt_sire_demo_invoice_and_payment(
        self, company, partner, label, price_unit, taxes, number, primer_certificado
    ):
        """Factura de proveedor y su pago, con las retenciones que se le practican."""
        # Una factura argentina lleva un único impuesto del grupo de IVA por línea
        # (l10n_ar, account_move._check_argentinean_invoice_taxes).
        vat_tax = self.env["account.tax"].search(
            [
                ("company_id", "=", company.id),
                ("type_tax_use", "=", "purchase"),
                ("is_withholding_tax", "=", False),
                ("tax_group_id.l10n_ar_vat_afip_code", "!=", False),
                ("amount", ">", 0),
            ],
            limit=1,
        )
        if not vat_tax:
            _logger.warning("l10n_ar_txt_sire: sin impuesto de IVA de compras, no se carga la demo")
            return None
        invoice = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": partner.id,
                # Día 5: la primera quincena del mes es el período de la declaración que
                # Odoo genera, así que la demo cae adentro de una y se ve en pantalla.
                "invoice_date": fields.Date.today().replace(day=5),
                "date": fields.Date.today().replace(day=5),
                "l10n_latam_document_type_id": self.env["l10n_latam.document.type"]
                .search([("code", "=", "1"), ("country_id", "=", self.env.ref("base.ar").id)], limit=1)
                .id,
                # En una factura de proveedor el número lo trae el comprobante, no una secuencia.
                "l10n_latam_document_number": number,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": label,
                            "quantity": 1,
                            "price_unit": price_unit,
                            "tax_ids": [Command.set(vat_tax.ids)],
                        }
                    )
                ],
            }
        )
        invoice.action_post()
        payment = (
            self.env["account.payment"]
            .with_context(**invoice.action_register_payment()["context"])
            .create({"amount": invoice.amount_total, "date": invoice.invoice_date})
        )
        payment.withholding_line_ids = [Command.clear()] + [
            Command.create(
                {
                    "tax_id": tax.id,
                    "base_amount": price_unit,  # el neto de la factura, sin el IVA
                    # Sin secuencia en el impuesto, el pago pide el número del certificado
                    # al confirmarse (l10n_ar_tax, account_payment.action_post).
                    **({} if tax.withholding_sequence_id else {"name": "0001-%08d" % (primer_certificado + index)}),
                }
            )
            for index, tax in enumerate(taxes)
        ]
        payment.withholding_line_ids._compute_amount()
        payment.action_post()
        return payment
