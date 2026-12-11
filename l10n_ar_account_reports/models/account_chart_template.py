# spelling: ignore ventas costo gastos comercializacion administracion eerr resultados financieros
# spelling: ignore otros ingresos egresos impuesto ganancias Estado caja bancos inversiones temporarias
# spelling: ignore creditos bienes cambio activos llave negocio deudas comerciales prestamos
# spelling: ignore remun cargas sociales fiscales anticipos clientes dividendos pagar previsiones
# spelling: ignore patrimonio neto sociedades participaciones intangibles

##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo import models
from odoo.addons.account.models.chart_template import template


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    @template(model="account.tax.group")
    def _get_l10n_ar_account_reports_account_tax_group(self, template_code):
        # Registered without template so only the company's own CSV is read: a parent
        # template function would run after ar_ri and override its values with ar_ex ones.
        if template_code in ("ar_ri", "ar_ex"):
            return self._parse_csv(template_code, "account.tax.group", module="l10n_ar_account_reports")

    def _l10n_ar_setup_tax_groups(self, companies):
        """Create the tax groups of this module ("Sire", "Sirtac" and "Sircip") on companies whose chart
        of accounts was loaded before these groups existed (new companies get them from the template)."""
        # Only on root companies: branches use the groups of their root.
        for company in companies.root_id.filtered(lambda c: c.chart_template in ("ar_ri", "ar_ex")):
            chart_template = self.with_company(company)
            tax_groups = {
                xml_id: values
                for xml_id, values in chart_template._parse_csv(
                    company.chart_template, "account.tax.group", module="l10n_ar_account_reports"
                ).items()
                if not chart_template.ref(xml_id, raise_if_not_found=False)
            }
            if not tax_groups:
                continue
            data = {"account.tax.group": tax_groups}
            chart_template._load_data(data)
            chart_template._load_translations(companies=company, template_data=data)

    def _load(self, template_code, company, install_demo, force_create=True):
        # Call the original method first
        res = super()._load(template_code, company, install_demo, force_create)

        # Verify that it's an Argentine chart of accounts
        # Check if applicable to "ar_ex", "ar_base"
        if company.account_fiscal_country_id.code == "AR":
            self._l10n_ar_account_reports_setup_account_tags([company])
            self._l10n_ar_setup_return_type_accounts(company)

        return res

    def _post_load_data(self, template_code, company, template_data):
        super()._post_load_data(template_code, company, template_data)
        if company.account_fiscal_country_id.code == "AR":
            self._l10n_ar_account_reports_setup_account_tags([company])
            self._l10n_ar_setup_return_type_accounts(company)

    def _l10n_ar_setup_return_type_accounts(self, companies):
        """Configure l10n_ar_account_id for AR return types when installing chart of accounts.

        Account mapping (account template code):
        - sicore: ri_retencion_sicore_a_pagar
        - IVA: ri_iva_saldo_a_pagar
        - iibb agents (provincial): ri_retencion_iibb_a_pagar
        - iibb sufrido (Sifere): base_iibb_a_pagar
        """
        # Mapping: return_type xml_id -> account template code
        # Note: Some accounts only exist in ar_ri or ar_ex templates
        return_type_account_mapping = {
            # SICORE (ganancias) - exists in ar_ri and ar_ex
            "l10n_ar_account_reports.sicore_return_type": "ri_retencion_sicore_a_pagar",
            # IVA - exists in ar_ri
            "l10n_ar_reports.ar_tax_return_type": "ri_iva_saldo_a_pagar",
            # SIFERE (iibb sufrido) - exists in all AR templates
            "l10n_ar_account_reports.ar_sifere_iibb_return_type": "base_iibb_a_pagar",
            # Provincial IIBB agents - exists in ar_ri and ar_ex
            "l10n_ar_account_reports.ar_caba_iibb_return_type": "ri_retencion_iibb_a_pagar",
            "l10n_ar_account_reports.ar_pba_iibb_return_type": "ri_retencion_iibb_a_pagar",
            "l10n_ar_account_reports.ar_mendoza_iibb_return_type": "ri_retencion_iibb_a_pagar",
            "l10n_ar_account_reports.ar_santa_fe_iibb_return_type": "ri_retencion_iibb_a_pagar",
            "l10n_ar_account_reports.ar_tucuman_iibb_return_type": "ri_retencion_iibb_a_pagar",
            "l10n_ar_account_reports.ar_misiones_iibb_return_type": "ri_retencion_iibb_a_pagar",
            "l10n_ar_account_reports.ar_salta_iibb_return_type": "ri_retencion_iibb_a_pagar",
            "l10n_ar_account_reports.ar_sircar_iibb_return_type": "ri_retencion_iibb_a_pagar",
        }
        for company in companies:
            # para que le ref de "chart" funcione bien, necesita tener en el env la company correcta
            self = self.with_company(company)
            # TODO mejorar, tal vez estamos iterando demasiado? hace falta? en los de abajo también. Podriamos mejorar
            # performance probablemente
            for return_type_xmlid, account_code in return_type_account_mapping.items():
                return_type = self.env.ref(return_type_xmlid, raise_if_not_found=False)
                if not return_type:
                    continue

                # Build the account external id for this company
                account = self.ref(account_code, raise_if_not_found=False)
                if not account:
                    continue

                # Set the account on the return type for this company (company dependent field)
                return_type.with_company(company).l10n_ar_account_id = account

    def _get_ar_account_tags(self):
        """Get all account tags defined in l10n_ar_account_reports

        This method returns tags for:
        - Income Statement (Estado de Resultados)
        - Balance Sheet (Estado Patrimonial)
        """
        tags = {
            # Income Statement tags (Estado de Resultados)
            "ventas": self.env.ref("l10n_ar_account_reports.ar_eerr_ventas"),
            "costo_ventas": self.env.ref("l10n_ar_account_reports.ar_eerr_costo_ventas"),
            "gastos_comercializacion": self.env.ref("l10n_ar_account_reports.ar_eerr_gastos_comercializacion"),
            "gastos_administracion": self.env.ref("l10n_ar_account_reports.ar_eerr_gastos_administracion"),
            "otros_gastos": self.env.ref("l10n_ar_account_reports.ar_eerr_otros_gastos"),
            "resultados_financieros": self.env.ref("l10n_ar_account_reports.ar_eerr_rxt_resultados_financieros"),
            "otros_ingresos_egresos": self.env.ref("l10n_ar_account_reports.ar_eerr_otros_ingresos_egresos"),
            "impuesto_ganancias": self.env.ref("l10n_ar_account_reports.ar_eerr_impuesto_ganancias"),
            # Balance Sheet tags (Estado Patrimonial)
            "caja_bancos": self.env.ref("l10n_ar_account_reports.ar_esp_caja_y_bancos"),
            "inversiones_temporarias": self.env.ref("l10n_ar_account_reports.ar_esp_inversiones_temporarias"),
            "creditos_ventas": self.env.ref("l10n_ar_account_reports.ar_esp_creditos_por_ventas"),
            "otros_creditos": self.env.ref("l10n_ar_account_reports.ar_esp_otros_creditos"),
            "bienes_cambio": self.env.ref("l10n_ar_account_reports.ar_esp_bienes_de_cambio"),
            "otros_activos": self.env.ref("l10n_ar_account_reports.ar_esp_otros_activos"),
            "creditos_ventas_nc": self.env.ref("l10n_ar_account_reports.ar_esp_creditos_por_ventas_nc"),
            "otros_creditos_nc": self.env.ref("l10n_ar_account_reports.ar_esp_otros_creditos_nc"),
            "bienes_cambio_nc": self.env.ref("l10n_ar_account_reports.ar_esp_bienes_de_cambio_nc"),
            "bienes_uso": self.env.ref("l10n_ar_account_reports.ar_esp_bienes_de_uso"),
            "participaciones_sociedades": self.env.ref("l10n_ar_account_reports.ar_esp_participaciones_en_sociedades"),
            "otras_inversiones_nc": self.env.ref("l10n_ar_account_reports.ar_esp_otras_inversiones_nc"),
            "activos_intangibles": self.env.ref("l10n_ar_account_reports.ar_esp_activos_intangibles"),
            "otros_activos_nc": self.env.ref("l10n_ar_account_reports.ar_esp_otros_activos_nc"),
            "llave_negocio": self.env.ref("l10n_ar_account_reports.ar_esp_llave_de_negocio"),
            "deudas_comerciales": self.env.ref("l10n_ar_account_reports.ar_esp_deudas_comerciales"),
            "prestamos": self.env.ref("l10n_ar_account_reports.ar_esp_prestamos"),
            "remun_cargas_sociales": self.env.ref("l10n_ar_account_reports.ar_esp_remun_y_cargas_sociales"),
            "cargas_fiscales": self.env.ref("l10n_ar_account_reports.ar_esp_cargas_fiscales"),
            "anticipos_clientes": self.env.ref("l10n_ar_account_reports.ar_esp_anticipos_de_clientes"),
            "dividendos_pagar": self.env.ref("l10n_ar_account_reports.ar_esp_dividendos_a_pagar"),
            "otras_deudas": self.env.ref("l10n_ar_account_reports.ar_esp_otras_deudas"),
            "previsiones": self.env.ref("l10n_ar_account_reports.ar_esp_previsiones"),
            "deudas_nc": self.env.ref("l10n_ar_account_reports.ar_esp_deudas_no_corrientes"),
            "previsiones_nc": self.env.ref("l10n_ar_account_reports.ar_esp_previsiones_no_corrientes"),
            "capital": self.env.ref("l10n_ar_account_reports.ar_esp_capital"),
            "reservas": self.env.ref("l10n_ar_account_reports.ar_esp_reservas"),
            "resultados": self.env.ref("l10n_ar_account_reports.ar_esp_resultados"),
            "resultado_del_ejercicio": self.env.ref("l10n_ar_account_reports.ar_esp_resultado_del_ejercicio"),
        }
        return tags

    def _get_tag_for_income_account(self, account, tags, company):
        """Determine tag for income accounts"""
        code = account.with_company(company).code
        name = account.name.lower() if account.name else ""

        # Special cases based on specific CSV codes
        if code and code.startswith("999") and account.account_type == "income_other":
            return tags["resultados_financieros"].id
        elif code and code.startswith("999") and account.account_type == "expense":
            return tags["otros_ingresos_egresos"].id
        elif code and code.startswith("5.6.1") and account.account_type == "expense" and "r.e.c.p.a.m." in name:
            return tags["resultados_financieros"].id

        # Sales (Ventas) (4.1.1.xx.xxx)
        if account.account_type == "income" or (code and code.startswith("4.1.1")):
            return tags["ventas"].id

        # Cost of Sales (Costo de Ventas) (5.1.1.xx.xxx)
        elif account.account_type == "expense_direct_cost" or (code and code.startswith("5.1.1")):
            return tags["costo_ventas"].id

        # Classification by code for expenses
        elif account.account_type in ["expense", "expense_depreciation"]:
            # Sales expenses (Gastos de comercialización) (5.2.1.xx.xxx)
            if code and code.startswith("5.1.1"):
                return tags["costo_ventas"].id
            # Sales expenses (Gastos de comercialización) (5.2.1.xx.xxx)
            elif code and code.startswith("5.2"):
                return tags["gastos_comercializacion"].id
            # Administrative expenses (Gastos de administración) (5.3.1.xx.xxx)
            elif code and code.startswith("5.3"):
                return tags["gastos_administracion"].id
            # Financial results (Resultados financieros) (5.6.1.xx.xxx except 5.6.1.01.060)
            elif (
                code
                and code.startswith("5.6")
                and not any(keyword in name for keyword in ["gastos bancarios", "bank charges"])
            ):
                return tags["resultados_financieros"].id
            elif code and code.startswith("5.5"):
                return tags["impuesto_ganancias"].id
            else:
                return tags["otros_gastos"].id

        elif account.account_type == "expense_other":
            return tags["otros_gastos"].id

        # Other income/expenses
        elif account.account_type == "income_other":
            # Exchange differences (Diferencias de cambio)
            if code and (code.startswith("4.2.1") or code.startswith("4.3.1")):
                if any(keyword in name for keyword in ["diferencias de cambio", "exchange differences"]):
                    return tags["resultados_financieros"].id
                else:
                    return tags["otros_ingresos_egresos"].id

        return None

    def _get_tag_for_asset_account(self, account, tags, company):
        """Determine tag for asset accounts"""
        code = account.with_company(company).code
        name = account.name.lower() if account.name else ""

        # Cash and Banks (Caja y Bancos) (1.1.1.xx.xxx)
        if account.account_type == "asset_cash":
            if code and code.startswith("6."):
                return None
            return tags["caja_bancos"].id

        # Temporary investments (Inversiones temporarias) (1.1.2.xx.xxx)
        if code and code.startswith("1.1.2"):
            return tags["inversiones_temporarias"].id

        # Account current (Activos corrientes)
        if account.account_type == "asset_current":
            # Cuentas pendientes y transitorias
            if code and code.startswith("1.1.1"):
                if any(keyword in name for keyword in ["pendientes", "pending", "outstanding"]):
                    return tags["otros_creditos"].id
                else:
                    return tags["caja_bancos"].id

            # Credit sales (Ventas a crédito) (1.1.3.xx.xxx)
            if code and code.startswith("1.1.3"):
                return tags["creditos_ventas"].id

            # Other credits (Otros créditos) (1.1.4.xx.xxx, 1.1.5.xx.xxx)
            elif code and (code.startswith("1.1.4") or code.startswith("1.1.5")):
                return tags["otros_creditos"].id

            # Inventory (Bienes de cambio) (1.1.6.xx.xxx)
            elif code and code.startswith("1.1.6") and any(keyword in name for keyword in ["anticipo", "advances"]):
                return tags["otros_creditos"].id
            elif code and code.startswith("1.1.6"):
                return tags["bienes_cambio"].id

            return None

        # Non-current assets
        elif code and code.startswith("1.2"):
            return tags["bienes_uso"].id

        # Asset receivable accounts (Por cobrar)
        if account.account_type == "asset_receivable":
            if code and code.startswith("1.1.3"):
                return tags["creditos_ventas"].id
            else:
                return tags["otros_creditos"].id
        elif account.account_type == "asset_non_current":
            return tags["otros_activos_nc"].id

        elif account.account_type == "asset_fixed":
            return tags["bienes_uso"].id

        return None

    def _get_tag_for_liability_equity_account(self, account, tags, company):
        """Determine tag for liability and equity accounts"""
        code = account.with_company(company).code
        name = account.name.lower() if account.name else ""

        # Equity (Patrimonio Neto) (3.x.x.xx.xxx)
        if any(keyword in name for keyword in ["loan", "prestamo"]):
            return tags["prestamos"].id

        elif code and code.startswith("3.1"):
            return tags["capital"].id
        elif code and code.startswith("3.2"):
            return tags["reservas"].id
        elif code and code.startswith("3.3") and account.account_type == "equity_unaffected":
            return tags["resultado_del_ejercicio"].id
        elif code and code.startswith("3.3"):
            return tags["resultados"].id
        # Pasivos no circulantes
        if account.account_type in ["liability_current", "liability_payable"]:
            if code and code.startswith("1.1.1"):
                return tags["otros_creditos"].id
            if code and code.startswith("2.1.1") and any(keyword in name for keyword in ["anticipos", "advances"]):
                return tags["anticipos_clientes"].id
            elif code and code.startswith("2.1.1"):
                return tags["deudas_comerciales"].id
            elif code and code.startswith("2.1.2"):
                return tags["otras_deudas"].id
            elif code and code.startswith("2.1.3"):
                return tags["cargas_fiscales"].id
            elif code and code.startswith("2.1.4"):
                return tags["remun_cargas_sociales"].id
            elif code and code.startswith("2.2.2"):
                return tags["previsiones"].id
            elif code and code.startswith("9.9.9"):
                return tags["cargas_fiscales"].id

        elif account.account_type == "liability_non_current":
            if code and code.startswith("2.1.5"):
                return tags["otras_deudas"].id
            else:
                return tags["deudas_nc"].id

        return None

    def _l10n_ar_account_reports_setup_account_tags(self, ar_companies, only_missing=False):
        """Set up account tags for Argentine chart templates.

        :param only_missing: When True, preserves manual tag customizations by only
            assigning tags to accounts that have none of the module's AR tags.
            Use only_missing=False (default) exclusively for fresh chart installations.
            Always pass only_missing=True from migration scripts to avoid overwriting
            tags that clients configured manually.
        """
        tags = self._get_ar_account_tags()
        tag_ids = list(tags.values())
        tag_ids_list = [tag.id for tag in tag_ids]

        for company in ar_companies:
            domain = [("company_ids", "in", company.id)]

            if only_missing:
                domain.append(("tag_ids", "not in", tag_ids_list))

            accounts = self.env["account.account"].search(domain)

            if not only_missing:
                for account in accounts:
                    account.write({"tag_ids": [(3, tag_id) for tag_id in tag_ids_list]})

            for account in accounts:
                tag_id = None

                if account.account_type in [
                    "income",
                    "expense",
                    "expense_direct_cost",
                    "expense_depreciation",
                    "expense_other",
                    "income_other",
                ]:
                    tag_id = self._get_tag_for_income_account(account, tags, company)

                elif account.account_type in [
                    "asset_cash",
                    "asset_receivable",
                    "asset_current",
                    "asset_non_current",
                    "asset_fixed",
                ]:
                    tag_id = self._get_tag_for_asset_account(account, tags, company)

                elif account.account_type in [
                    "liability_payable",
                    "liability_current",
                    "liability_non_current",
                    "equity",
                    "equity_unaffected",
                ]:
                    tag_id = self._get_tag_for_liability_equity_account(account, tags, company)

                if tag_id:
                    account.write({"tag_ids": [(4, tag_id)]})
