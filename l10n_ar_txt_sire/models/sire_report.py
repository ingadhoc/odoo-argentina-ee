# Part of Odoo. See LICENSE file for full copyright and licensing details.

import re

from odoo import _, fields, models
from odoo.addons.l10n_ar_account_reports.models.helpers import (
    get_payment_total_company_currency,
    get_standard_lines_domain,
    get_withholding_base_amount,
    remove_accents_and_dieresis,
)
from odoo.exceptions import RedirectWarning, UserError


class L10n_ArSireReportHandler(models.AbstractModel):
    _name = "l10n_ar.sire.report.handler"
    _inherit = ["account.tax.report.handler"]
    _description = "Argentinian SIRE Report Custom Handler"

    def _custom_options_initializer(self, report, options, previous_options):
        super()._custom_options_initializer(report, options, previous_options=previous_options)
        # SIRE tiene una presentación por tipo de certificado, y cada una su propio
        # diseño: F2003 para las retenciones de ganancias a beneficiarios del exterior
        # y F2004 para las de seguridad social. Cada botón exporta la sección homónima
        # de la declaración.
        options["buttons"].extend(
            [
                {
                    "name": _("F2003 TXT"),
                    "sequence": 30,
                    "action": "export_file",
                    "action_param": "l10n_ar_sire_foreign_profits_export_to_txt",
                    "file_export_type": "TXT",
                    "branch_allowed": True,
                },
                {
                    "name": _("F2004 TXT"),
                    "sequence": 31,
                    "action": "export_file",
                    "action_param": "l10n_ar_sire_suss_export_to_txt",
                    "file_export_type": "TXT",
                    "branch_allowed": True,
                },
            ]
        )

    # ==========================================================================
    # Helpers comunes a las dos presentaciones
    # ==========================================================================

    def _sire_check_posted(self, options):
        if options.get("all_entries"):
            raise UserError(
                _(
                    "Can only generate TXT files using posted entries."
                    " Please remove Include unposted entries filter and try again"
                )
            )

    # Los grupos de impuestos de l10n_ar_account_reports que marcan estas retenciones:
    # "Retenciones de Ganancias Beneficiarios del Exterior Sire" y "Retenciones de SUSS
    # Sire". Son la única marca que decide qué entra en cada archivo: un impuesto informa
    # el archivo de su grupo, y ninguno informa los dos.
    #
    # Se resuelven por su identificador y no por su nombre: el nombre es traducible y en
    # la base solo está guardado en inglés hasta que se instala el español, así que
    # compararlo deja el archivo vacío en una sesión en otro idioma, sin dar error.
    SIRE_TAX_GROUP_F2003 = "tax_group_withholding_sire_foreign_profits"
    SIRE_TAX_GROUP_F2004 = "tax_group_withholding_sire_suss"

    def _sire_base_domain(self):
        """Retenciones nacionales sobre pagos a proveedores, sin jurisdicción.

        Es la parte común de las dos presentaciones; cada una le suma su grupo de
        impuestos (``_sire_lines``). Se pide el pago: de un asiento manual no se puede sacar ni el
        comprobante ni la base de cálculo, y el registro saldría con datos falsos.

        Las dos últimas condiciones son las mismas con las que las secciones «SIRE
        (Agente)» arman la declaración (``l10n_ar_account_reports/data/sire_report.xml``):
        las retenciones de ganancias de sujetos del país y las que llevan código de
        tributo 06 se informan en otras presentaciones. Si acá no estuvieran, un impuesto
        del grupo que cae en esas exclusiones entraría al archivo sin verse en pantalla.
        """
        return [
            ("tax_line_id.is_withholding_tax", "=", True),
            ("tax_line_id.type_tax_use", "=", "purchase"),
            ("tax_line_id.l10n_ar_state_id", "=", False),
            ("tax_line_id.country_code", "=", "AR"),
            ("tax_line_id.l10n_ar_withholding_tax_type", "not in", ["earnings", "earnings_scale"]),
            ("tax_line_id.l10n_ar_tribute_afip_code", "!=", "06"),
            ("payment_id", "!=", False),
        ]

    def _sire_tax_groups(self, xml_id, company_ids):
        """Los grupos de impuestos de ``xml_id`` en cada compañía del reporte.

        Cada compañía tiene el suyo, creado al cargar el plan de cuentas, así que el
        identificador se resuelve una vez por compañía.
        """
        chart_template = self.env["account.chart.template"]
        groups = self.env["account.tax.group"]
        for company in self.env["res.company"].browse(company_ids):
            groups |= chart_template.with_company(company).ref(xml_id, raise_if_not_found=False)
        if not groups:
            raise UserError(
                _(
                    "Ninguna de las compañías del reporte tiene el grupo de impuestos con el que se"
                    " reconocen estas retenciones (%(xml_id)s, de l10n_ar_account_reports). Sin ese"
                    " grupo el archivo saldría vacío.",
                    xml_id=xml_id,
                )
            )
        return groups

    def _sire_lines(self, xml_id, options):
        """Los apuntes que informa cada archivo, por el grupo del impuesto de la línea.

        Es el mismo impuesto del que sale el régimen (``_sire_regime``), así que lo que
        entra al archivo y lo que se informa no se pueden separar.
        """
        company_ids = self.env["account.report"].get_report_company_ids(options)
        domain = (
            self._sire_base_domain()
            + [("tax_line_id.tax_group_id", "in", self._sire_tax_groups(xml_id, company_ids).ids)]
            + get_standard_lines_domain(company_ids, options)
        )
        return self.env["account.move.line"].search(domain, order="date asc, id asc")

    def _sire_company_vat(self, company):
        """CUIT del agente de retención, sin separadores."""
        return re.sub(r"\D", "", company.partner_id.ensure_vat())

    def _sire_regime(self, line):
        """Código de régimen del impuesto de la línea, de tres dígitos.

        Sale del impuesto y no de una tabla de porcentajes: un mismo porcentaje puede
        corresponder a más de un régimen. Es el mismo impuesto con el que se elige el
        apunte (``_sire_lines``), así que lo que entra al archivo y lo que se informa no
        se pueden separar.
        """
        tax = line.tax_line_id
        if not tax.l10n_ar_code:
            field_label = tax._fields["l10n_ar_code"].string
            raise RedirectWarning(
                message=_(
                    "El impuesto '%(tax_name)s' (id: %(tax_id)s) no tiene el campo '%(field_label)s'"
                    " establecido. Es obligatorio para generar el archivo txt SIRE.",
                    tax_id=tax.id,
                    tax_name=tax.name,
                    field_label=field_label,
                ),
                action=tax.get_record_default_action(),
                button_text=_("Editar impuesto"),
            )
        return "".join(filter(str.isdigit, tax.l10n_ar_code))[:3].zfill(3)

    def _sire_check_withholding(self, line):
        """Sin el registro de retención no hay de dónde sacar la base de cálculo, y el
        registro saldría con la base en cero sin que nadie se entere."""
        if not line.withholding_id:
            raise RedirectWarning(
                message=_(
                    "El pago '%(payment_name)s' (id: %(payment_id)s) tiene un impuesto de retención que no"
                    " está vinculado a una retención, así que no se puede informar su base de cálculo.",
                    payment_name=line.payment_id.display_name,
                    payment_id=line.payment_id.id,
                ),
                action=line.payment_id.get_record_default_action(),
                button_text=_("Ver pago"),
            )

    # ==========================================================================
    # F2003 — Certificados sujetos domiciliados en el exterior
    # ==========================================================================

    def l10n_ar_sire_foreign_profits_export_to_txt(self, options):
        return {
            "file_name": _("Retenciones SIRE F2003.txt"),
            "file_content": self._sire_foreign_profits_get_txt_files(options),
            "file_type": "txt",
        }

    def _sire_foreign_profits_get_txt_files(self, options):
        self._sire_check_posted(options)
        move_lines = self._sire_foreign_profits_get_txt_lines(options)
        self._sire_foreign_profits_validations(move_lines)
        return "".join(self._get_sire_foreign_profits_txt_content(move_lines)).encode("ISO-8859-1", "ignore")

    def _sire_foreign_profits_get_txt_lines(self, options):
        return self._sire_lines(self.SIRE_TAX_GROUP_F2003, options)

    def _sire_foreign_profits_validations(self, move_lines):
        """Validaciones del F2003. Si no hay errores este método no devuelve nada; si
        no, lanza el mensaje que indica qué tiene que corregir quien lo genera."""
        for line in move_lines.sorted(key=lambda r: (r.date, r.id)):
            payment = line.payment_id
            self._sire_regime(line)

            # El F2003 informa certificados de sujetos del exterior.
            if line.partner_id.l10n_ar_afip_responsibility_type_id.id not in [
                self.env.ref("l10n_ar.res_EXT").id,
                self.env.ref("l10n_ar.res_EXT_Prov").id,
            ]:
                raise RedirectWarning(
                    message=_(
                        "Solo puede generar el archivo de retenciones SIRE para contactos con responsabilidad"
                        " ARCA: 'Cliente / Proveedor del Exterior'. Contacto: %(name)s (id: %(id)s)",
                        name=line.partner_id.name,
                        id=line.partner_id.id,
                    ),
                    action=line.partner_id.get_record_default_action(),
                    button_text=_("Editar contacto"),
                )

            if not line.partner_id.country_id:
                raise RedirectWarning(
                    message=_("El contacto '%s' debe tener país establecido", line.partner_id.name),
                    action=line.partner_id.get_record_default_action(),
                    button_text=_("Editar contacto"),
                )

            # La clave del retenido es el CUIT del país del sujeto, y cuál de los dos se
            # informa depende de si es persona física o jurídica. Lo dice un campo propio
            # del contacto y no ``is_company``: en 20 ``is_company`` es calculado a partir
            # del identificador fiscal, que a un beneficiario del exterior muchas veces no
            # se le carga, así que una empresa del exterior se informaría como persona
            # física.
            pais = line.partner_id.country_id
            if not line.partner_id.sire_person_type:
                field_label = line.partner_id._fields["sire_person_type"].string
                raise RedirectWarning(
                    message=_(
                        "El contacto '%(name)s' (id: %(id)s) no tiene '%(field_label)s' establecido."
                        " Es obligatorio para generar el archivo txt SIRE.",
                        name=line.partner_id.name,
                        id=line.partner_id.id,
                        field_label=field_label,
                    ),
                    action=line.partner_id.get_record_default_action(),
                    button_text=_("Editar contacto"),
                )
            es_persona = line.partner_id.sire_person_type == "F"
            if es_persona and not pais.l10n_ar_natural_vat:
                raise RedirectWarning(
                    message=_("El país '%s' no tiene IVA Persona Física establecido.", pais.name),
                    action=pais.get_record_default_action(),
                    button_text=_("Editar País"),
                )
            if not es_persona and not pais.l10n_ar_legal_entity_vat:
                raise RedirectWarning(
                    message=_("El país '%s' no tiene cuit persona jurídica establecido.", pais.name),
                    action=pais.get_record_default_action(),
                    button_text=_("Editar País"),
                )

            # Según la sección "3.2. F2003 - Validaciones" de la especificación, los campos
            # 28 (país de nacimiento) y 29 (fecha de nacimiento) son obligatorios cuando el
            # campo 27 (tipo de persona) es "F". Se valida acá, al generar el archivo, y no
            # como requerido en la vista del contacto, porque esos campos viven en una
            # solapa que no siempre está visible.
            if es_persona and not (line.partner_id.sire_born_country_id and line.partner_id.sire_birthdate):
                raise RedirectWarning(
                    message=_(
                        "El contacto '%(name)s' (id: %(id)s) es persona física, por lo que debe tener país de"
                        " nacimiento y fecha de nacimiento establecidos para generar el archivo txt SIRE.",
                        name=line.partner_id.name,
                        id=line.partner_id.id,
                    ),
                    action=line.partner_id.get_record_default_action(),
                    button_text=_("Editar contacto"),
                )

            # El código de alícuota es obligatorio. Solo lo completa el onchange
            # ``_compute_sire_fields``, que no corre cuando el pago se crea por código, así
            # que puede faltar en un pago válido; sin él no hay con qué completar el campo 21.
            if not payment.sire_codigo_alicuota:
                field_label = payment._fields["sire_codigo_alicuota"].string
                raise RedirectWarning(
                    message=_(
                        "El pago '%(payment_name)s' (id: %(payment_id)s) no tiene"
                        " '%(field_label)s' establecido. Es obligatorio para generar el archivo txt SIRE.",
                        payment_name=payment.display_name,
                        payment_id=payment.id,
                        field_label=field_label,
                    ),
                    action=payment.get_record_default_action(),
                    button_text=_("Ver pago"),
                )

            # El código de alícuota se encuentra entre 1 y 83 si no aplica CDI.
            if not payment.sire_aplica_cdi and int(payment.sire_codigo_alicuota) > 83:
                raise UserError(
                    _(
                        "El pago %(payment_name)s (id: %(payment_id)s) debe tener código de alícuota"
                        " menor a 83 ya que no aplica CDI",
                        payment_name=payment.name,
                        payment_id=payment.id,
                    )
                )

    def _get_sire_foreign_profits_txt_content(self, move_lines):
        """Devuelve los registros del F2003, según el apartado 3 de la especificación
        (doc/SIRE-especificacion-para-emision-por-lote.pdf)."""
        lines = []
        for line in move_lines.filtered("balance").sorted(key=lambda r: (r.date, r.id)):
            content = ""
            payment = line.payment_id
            pais = line.partner_id.country_id
            es_persona = line.partner_id.sire_person_type == "F"
            company_vat = self._sire_company_vat(payment.company_id)

            fecha_impuesto = line.date.strftime("%d/%m/%Y")
            # 1 Formulario (integer long 4, 1-4, obligatorio) --> fijo "2003"
            content += "2003"
            # 2 Versión (integer long 4, 5-8, obligatorio) --> fijo "0100"
            content += "0100"
            # 3 Código de trazabilidad (string long 10, 9-18, no obligatorio)
            content += " " * 10
            # 4 Cuit agente (integer, long 11, 19-29, obligatorio)
            content += company_vat
            # 5 Impuesto (integer long 3, 30-32, no obligatorio) --> fijo "218"
            content += "218"
            # 6 Régimen (integer long 3, 33-35, obligatorio)
            content += self._sire_regime(line)
            # 7 Cuit ordenante (integer 11, 36-46, obligatorio)
            content += company_vat
            # 8 Fecha retención (date long 10, 47-56, obligatorio)
            content += fecha_impuesto
            # 9 Tipo comprobante (integer 2, 57-58, obligatorio)
            # fijo "06", el tipo de comprobante de las retenciones
            content += "06"
            # 10 Fecha comprobante (date 10, 59-68, obligatorio)
            content += fecha_impuesto
            # 11 Nro comprobante (string 16, 69-84, obligatorio)
            # Número de orden de pago sin guiones ni tipo de identificación
            content += re.sub("[^0-9]", "", payment.name).ljust(16)
            # 12 Importe comprobante (decimal 14, 85-98, obligatorio)
            # Sin signo, como el resto de los importes de los dos archivos: en 20 un
            # impuesto de retención tiene amount negativo y los apuntes van en negativo,
            # así que todo lo que se informa se toma en valor absoluto.
            # En pesos, como la retención: payment_total está en la moneda de la deuda.
            content += "%14.2f" % abs(get_payment_total_company_currency(payment))
            # 13 Filler (filler 14, 99-112, obligatorio)
            content += " " * 14
            # 14 Certificado original nro (string 25, 113-137, no obligatorio)
            content += " " * 25
            # 15 Certificado original fecha reten (date 10, 138-147, no obligatorio)
            content += " " * 10
            # 16 Certificado original importe (decimal 14, 148-161, no obligatorio)
            content += " " * 14
            # 17 Motivo emisión nota de crédito (string 30, 162-191, no obligatorio)
            content += " " * 30
            # 18 No retención (boolean 1, 192-192, obligatorio)
            content += "0"
            # 19 No retención motivo (string 30, 193-222, no obligatorio)
            content += "0" * 30
            # 20 Aplica CDI (boolean 1, 223-223, obligatorio)
            content += "1" if payment.sire_aplica_cdi else "0"
            # 21 Código de alícuota (integer, 4, 224-227, obligatorio)
            content += payment.sire_codigo_alicuota.zfill(4)
            # 22 Aplica acrecentamiento (boolean, 1, 228-228)
            content += "1" if payment.sire_aplica_acrecentamiento else "0"
            # 23 Retenido clave nif (string 50, 229-278, obligatorio)
            # Cuit del país del sujeto retenido
            content += pais.l10n_ar_natural_vat if es_persona else pais.l10n_ar_legal_entity_vat
            content += " " * 39
            # 24 Retenido Apellido Nombre Denominacion (string, 60, 279-338, obligatorio)
            content += line.partner_id.name[:60].ljust(60)
            # 25 Retenido domicilio actual en exterior (string, 60, 339-398, obligatorio)
            domicilio = " ".join(
                item
                for item in [
                    payment.partner_id.street,
                    payment.partner_id.street2,
                    payment.partner_id.city,
                    payment.partner_id.state_id.name if payment.partner_id.state_id else None,
                ]
                if item
            )
            content += domicilio[:60].ljust(60) if domicilio else " " * 60
            # 26 Retenido domicilio actual en exterior pais (integer, 3, 399-401, obligatorio)
            content += line.partner_id.country_id.l10n_ar_afip_code or " " * 3
            # 27 Retenido tipo de persona (string, 1, 402-402, obligatorio)
            content += "F" if es_persona else "J"
            # 28 Retenido nacimiento constitucion pais (integer, 3, 403-405, no obligatorio)
            content += (
                line.partner_id.sire_born_country_id.l10n_ar_afip_code
                if es_persona and line.partner_id.sire_born_country_id
                else " " * 3
            )
            # 29 Retenido nacimiento constitucion fecha (date 10, 406-415, no obligatorio)
            content += (
                line.partner_id.sire_birthdate.strftime("%d/%m/%Y")
                if es_persona and line.partner_id.sire_birthdate
                else " " * 10
            )
            content += "\r\n"
            lines.append(remove_accents_and_dieresis(content))
        return lines

    # ==========================================================================
    # F2004 — Certificados seguridad social
    # ==========================================================================

    def l10n_ar_sire_suss_export_to_txt(self, options):
        return {
            "file_name": _("Retenciones SIRE F2004.txt"),
            "file_content": self._sire_suss_get_txt_files(options),
            "file_type": "txt",
        }

    def _sire_suss_get_txt_files(self, options):
        self._sire_check_posted(options)
        move_lines = self._sire_suss_get_txt_lines(options)
        return "".join(self._get_sire_suss_txt_content(move_lines)).encode("ISO-8859-1", "ignore")

    def _sire_suss_get_txt_lines(self, options):
        return self._sire_lines(self.SIRE_TAX_GROUP_F2004, options)

    def _get_sire_suss_txt_content(self, move_lines):
        """Devuelve los registros del F2004, según el apartado 4 de la especificación
        (doc/SIRE-especificacion-para-emision-por-lote.pdf)."""
        lines = []
        for line in move_lines.filtered("balance").sorted(key=lambda r: (r.date, r.id)):
            content = ""
            payment = line.payment_id
            self._sire_check_withholding(line)

            fecha_impuesto = fields.Date.from_string(line.date).strftime("%d/%m/%Y")
            # 1 Formulario (integer 4, 1-4, obligatorio) --> fijo "2004"
            content += "2004"
            # 2 Versión (integer 4, 5-8, obligatorio) --> fijo "0100"
            content += "0100"
            # 3 Código de trazabilidad (string 10, 9-18, no obligatorio)
            content += " " * 10
            # 4 Cuit agente (integer 11, 19-29, obligatorio)
            content += self._sire_company_vat(line.company_id)
            # 5 Impuesto (integer 3, 30-32, obligatorio) --> fijo "353"
            content += "353"
            # 6 Régimen (integer 3, 33-35, obligatorio)
            content += self._sire_regime(line)
            # 7 Cuit retenido (integer 11, 36-46, obligatorio)
            content += re.sub(r"\D", "", line.partner_id.ensure_vat())
            # 8 Fecha retención (date 10, 47-56, obligatorio)
            content += fecha_impuesto
            # 9 Tipo comprobante (integer 2, 57-58, obligatorio)
            content += "06"
            # 10 Fecha comprobante (date 10, 59-68, obligatorio)
            content += fecha_impuesto
            # 11 Nro comprobante (string 16, 69-84, obligatorio)
            # El sufijo " (N)" que Odoo le agrega a un nombre repetido no es parte del
            # número de la orden de pago.
            payment_name = re.sub(r"\s\(\d+\)$", "", payment.name)
            content += re.sub("[^0-9]", "", payment_name).ljust(16)
            # 12 Importe comprobante (decimal 14, 85-98, obligatorio)
            # La base de cálculo de la retención: ARCA valida que el campo 13 sea menor o
            # igual que este, y con el importe del pago la validación no cerraba.
            # En pesos, como el campo 13: desde 20.0 base_amount está en la moneda del pago,
            # y con un pago en dólares la base quedaba por debajo de la retención.
            content += "%014.2f" % abs(get_withholding_base_amount(line))
            # 13 Importe retención (decimal 14, 99-112, obligatorio)
            content += "%014.2f" % abs(line.balance)
            # 14 Certificado original nro (integer 25, 113-137, no obligatorio)
            # 15 Certificado original fecha reten (date 10, 138-147, no obligatorio)
            # 16 Certificado original importe (decimal 14, 148-161, no obligatorio)
            # 17 Otros datos (string 30, 162-191, no obligatorio)
            content += " " * 79
            content += "\r\n"
            lines.append(remove_accents_and_dieresis(content))
        return lines
