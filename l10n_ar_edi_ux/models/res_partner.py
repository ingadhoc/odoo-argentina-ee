import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.zeep.helpers import serialize_object

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = "res.partner"

    actividades_padron = fields.Many2many(
        "l10n_ar.arca.activity",
        "res_partner_arca_activity_rel",
        "partner_id",
        "arca_activity_id",
        "ARCA Activities",
    )

    def button_update_partner_data_from_afip(self):
        self.ensure_one()
        wiz = (
            self.env["res.partner.update.from.padron.wizard"]
            .with_context(active_ids=self.ids, active_model=self._name)
            .create({})
        )
        wiz.change_partner()
        action = self.env["ir.actions.actions"]._for_xml_id("l10n_ar_edi_ux.action_partner_update")
        action["res_id"] = wiz.id
        return action

    def _clean_response_obj(self, xml_tag, default_replace=None):
        """
        Este método procesa el response que nos devuelve afip para reemplazar los valores `None` por un valor predeterminado
        basado en el tipo de dato especificado. Si el response en sí es `None` o está vacío,
        lo reemplaza completamente con el valor indicado en el parámetro `type_replace`.

        El mapeo de tipos de datos y sus valores predeterminados se define en la variable interna `replace_values`.

        :param xml_tag: El respopnse o valor que se debe procesar.
                        Si está vacío o es `None`, se reemplaza completamente por `type_replace`.
        :param type_replace: Valor que se usará como reemplazo global si el diccionario está vacío o es `None`.
        :return: Diccionario modificado con los valores `None` reemplazados según el tipo especificado.
        """
        replace_values = {
            "datosGenerales": {},
            "caracterizacion": [],
            "domicilioFiscal": {},
            "codPostal": "",
            "descripcionProvincia": "",
            "direccion": "",
            "idProvincia": "",
            "localidad": "",
            "tipoDomicilio": "",
            "datoAdicional": "",
            "tipoDatoAdicional": "",
            "esSucesion": "",
            "estadoClave": "",
            "apellido": "",
            "dependencia": "",
            "nombre": "",
            "razonSocial": "",
            "tipoClave": "",
            "tipoPersona": "",
            "datosMonotributo": {},
            "datosRegimenGeneral": {},
            "actividad": [],
            "impuesto": [],
            "regimen": [],
            "errorConstancia": "",
            "errorMonotributo": "",
            "errorRegimenGeneral": "",
            "descripcionActividad": "",
            "descripcionImpuesto": "",
            "descripcionRegimen": "",
            "tipoRegimen": "",
            "metadata": {},
            "servidor": "",
        }

        if default_replace is None:
            default_replace = {}

        # Si el diccionario es None o vacío, lo reemplazamos por el valor dado en type_replace
        if not xml_tag:
            return default_replace

        # Si el diccionario tiene valores, recorremos y reemplazamos los valores None
        # Si el valor en si es un diccionario lo limpiamops tambien
        if isinstance(xml_tag, dict):  # Procesar si es un diccionario
            cleaned = {}
            for key, value in xml_tag.items():
                type_replace = replace_values.get(key, default_replace)
                if isinstance(value, dict):
                    cleaned[key] = self._clean_response_obj(value, default_replace=type_replace)
                elif isinstance(value, list):
                    cleaned[key] = [
                        self._clean_response_obj(item, default_replace=type_replace)
                        if isinstance(item, (dict, list))
                        else (type_replace if item is None else item)
                        for item in value
                    ]
                else:
                    cleaned[key] = type_replace if value is None else value
            return cleaned

    @api.model
    def _get_denominacion_from_padron(self, data):
        if data.get("razonSocial"):
            return data["razonSocial"]
        apellido, nombre = data.get("apellido", ""), data.get("nombre", "")
        if (data.get("esSucesion") or "").upper() == "SI":
            return " ".join(["SUCESION DE", apellido, nombre]).strip()
        return ", ".join([apellido, nombre])

    def get_data_from_padron_afip(self):  # noqa: C901
        self.ensure_one()
        vat = self.ensure_vat()

        # We use the certificate of the active company and, when it is not usable, the one of another
        # company of the user, companies with the same CUIT first. A branch without a CUIT of its own
        # stands on its parent company; one with a CUIT of its own only borrows the certificate of an
        # ancestor that shares it. We never take any certificate of the database: ARCA only answers this
        # web service to the certificates that have it delegated, and its error says nothing about the
        # actual problem, usually an expired certificate.
        company = self.env.company
        while not company.partner_id.l10n_ar_vat and company.parent_id:
            company = company.parent_id.sudo()
        company_vat = company.partner_id.l10n_ar_vat
        companies = company + company._l10n_ar_get_cert_ancestor() + self.env.companies
        company = companies.filtered(
            lambda x: x.country_code == "AR" and x.sudo().l10n_ar_afip_ws_crt_id.filtered("active").is_valid
        ).sorted(lambda x: x.partner_id.l10n_ar_vat != company_vat)[:1]
        if not company:
            raise UserError(
                _(
                    'There is no valid ARCA certificate available for company "%s". Please check the certificate'
                    " configured in the accounting settings.",
                    self.env.company.name,
                )
            )
        client, auth = company._l10n_ar_get_connection("ws_sr_constancia_inscripcion")._get_client()

        error_msg = _(
            "Could not update contact %s (%s) from ARCA Padron.\nWe recommend verifying manually on the ARCA website.\nError:\n%s"
        )

        errors = []
        values = {}
        try:
            res = client.service.getPersona_v2(
                sign=auth.get("Sign"),
                token=auth.get("Token"),
                cuitRepresentada=auth.get("Cuit"),
                idPersona=vat,
            )

            if res.errorConstancia:
                errors.append(res.errorConstancia)
            if res.errorMonotributo:
                errors.append(res.errorMonotributo)
            if res.errorRegimenGeneral:
                errors.append(res.errorRegimenGeneral)
        except Exception as e:
            raise UserError(error_msg % (self.name, vat, e))

        if errors:
            raise UserError(error_msg % (self.name, vat, errors))

        # Serializamos una sola vez
        res = serialize_object(res, dict)
        res = self._clean_response_obj(res)

        data = res.get("datosGenerales")

        if not data:
            raise UserError(error_msg % (self.name, vat, res))

        denominacion = self._get_denominacion_from_padron(data)
        if not denominacion or denominacion == ", ":
            raise UserError(error_msg % (self.name, vat, _("ARCA did not return a name")))

        domicilio = data.get("domicilioFiscal")
        data_mt = res.get("datosMonotributo")
        data_rg = res.get("datosRegimenGeneral")

        impuestos = [
            imp["idImpuesto"]
            for imp in data_mt.get("impuesto", []) + data_rg.get("impuesto", [])
            if data.get("estadoClave") == "ACTIVO" and imp.get("estadoImpuesto") == "AC"
        ]

        data_mt_actividades = data_mt.get("actividadMonotributista", []) or []
        if isinstance(data_mt_actividades, (dict,)):
            data_mt_actividades = [data_mt_actividades]

        actividades = [str(act["idActividad"]) for act in data_rg.get("actividad", []) + data_mt_actividades]

        def check_activity(data_rg, data_mt):
            res = []
            new_activity = {}

            # Evitamos duplicar actividades que puedan venir en ambos regimenes
            combined_acts = data_rg.get("actividad", []) + (
                [data_mt.get("actividadMonotributista", [])] if data_mt else []
            )
            unique_acts = []
            seen_ids = set()
            for act in combined_acts:
                if not isinstance(act, dict):
                    continue
                act_id = act.get("idActividad")
                if act_id is None:
                    continue
                if act_id in seen_ids:
                    continue
                seen_ids.add(act_id)
                unique_acts.append(act)

            actividades = self.env["l10n_ar.arca.activity"].sudo()
            activity_codes = actividades.search([]).mapped("code")
            for act in unique_acts:
                if act and str(act.get("idActividad")) not in activity_codes:
                    new_activity.update(
                        {
                            "code": act.get("idActividad"),
                            "name": act.get("descripcionActividad"),
                        }
                    )
                    activity = actividades.create(new_activity)
                    res.append(activity)
                else:
                    res.append(act)
            return res

        check_activity(data_rg, data_mt)

        def check_taxes(data_mt, data_rg):
            res = []
            new_tax = {}
            afip_taxes = data_mt.get("impuesto", []) + data_rg.get("impuesto", [])
            taxes = self.env["afip.tax"].sudo()
            tax_codes = taxes.search([]).mapped("code")
            for imp in afip_taxes:
                if imp and str(imp.get("idImpuesto")) not in tax_codes:
                    new_tax.update(
                        {
                            "code": imp.get("idImpuesto"),
                            "name": imp.get("descripcionImpuesto"),
                        }
                    )
                    tax = taxes.create(new_tax)
                    res.append(tax)
                else:
                    res.append(imp)
            return res

        check_taxes(data_mt, data_rg)

        cat_mt = data_mt.get("categoriaMonotributo", {})
        monotributo = "S" if cat_mt else "N"
        map_pronvincias = {
            0: "CIUDAD AUTONOMA BUENOS AIRES",
            1: "BUENOS AIRES",
            2: "CATAMARCA",
            3: "CORDOBA",
            4: "CORRIENTES",
            5: "ENTRE RIOS",
            6: "JUJUY",
            7: "MENDOZA",
            8: "LA RIOJA",
            9: "SALTA",
            10: "SAN JUAN",
            11: "SAN LUIS",
            12: "SANTA FE",
            13: "SANTIAGO DEL ESTERO",
            14: "TUCUMAN",
            16: "CHACO",
            17: "CHUBUT",
            18: "FORMOSA",
            19: "MISIONES",
            20: "NEUQUEN",
            21: "LA PAMPA",
            22: "RIO NEGRO",
            23: "SANTA CRUZ",
            24: "TIERRA DEL FUEGO",
        }
        provincia = map_pronvincias.get(domicilio.get("idProvincia"), "")

        if 32 in impuestos:
            imp_iva = "EX"
        elif 33 in impuestos:
            imp_iva = "NI"
        elif 34 in impuestos:
            imp_iva = "NA"
        else:
            imp_iva = "AC" if 30 in impuestos else "NI"

        values.update(
            {
                "name": denominacion,
                "estado_padron": data.get("estadoClave"),
                "street": domicilio.get("direccion", domicilio.get("localidad", provincia)),
                "city": domicilio.get("localidad"),
                "zip": domicilio.get("codPostal", ""),
                "actividades_padron": self.actividades_padron.search([("code", "in", actividades)]).ids,
                "impuestos_padron": self.impuestos_padron.search([("code", "in", impuestos)]).ids,
                "actividad_monotributo_padron": cat_mt.get("descripcionCategoria") if cat_mt else "",
                "empleador_padron": True if 301 in impuestos else False,
                "integrante_soc_padron": "",
                "last_update_padron": fields.Date.today(),
            }
        )

        if provincia:
            # depending on the database, caba can have one of this codes
            caba_codes = ["C", "CABA", "ABA"]
            # if not localidad then it should be CABA.
            if not domicilio.get("localidad"):
                state = self.env["res.country.state"].search(
                    [("code", "in", caba_codes), ("country_id.code", "=", "AR")],
                    limit=1,
                )
            # If localidad cant be caba
            else:
                state = self.env["res.country.state"].search(
                    [
                        ("name", "ilike", provincia),
                        ("code", "not in", caba_codes),
                        ("country_id.code", "=", "AR"),
                    ],
                    limit=1,
                )
            if state:
                values["state_id"] = state.id

        if imp_iva == "NI" and monotributo == "S":
            values["l10n_ar_afip_responsibility_type_id"] = self.env.ref("l10n_ar.res_RM").id
        elif imp_iva == "AC":
            values["l10n_ar_afip_responsibility_type_id"] = self.env.ref("l10n_ar.res_IVARI").id
        elif imp_iva == "EX":
            values["l10n_ar_afip_responsibility_type_id"] = self.env.ref("l10n_ar.res_IVAE").id
        else:
            _logger.info("We couldn't infer the AFIP responsability from padron, you must set it manually.")

        # Si se trata de un consorcio o actividad inmobiliaria, entonces no colocamos responsabilidad afip y
        # dejamos un mensaje en el contexto
        if "681098" in actividades or any(
            word in denominacion.lower() for word in ["fideicomiso", "consorcio", "cons.", "cons "]
        ):
            values.pop("l10n_ar_afip_responsibility_type_id", None)
            self.message_post(
                body=_(
                    "This contact might have a real estate activity declared. In this case, "
                    "we cannot automatically update the ARCA Responsibility field. "
                    "Please check the corresponding data and add it manually."
                )
            )

        return values
