.. |company| replace:: ADHOC SA

.. |company_logo| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-logo.png
   :alt: ADHOC SA
   :target: https://www.adhoc.com.ar

.. |icon| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-icon.png

.. image:: https://img.shields.io/badge/license-AGPL--3-blue.png
   :target: https://www.gnu.org/licenses/agpl
   :alt: License: AGPL-3

============================================
Accounting Reports with Accounting Documents
============================================

Customizes Odoo standard accounting reports to meet specific Argentine requirements, adding necessary fiscal information for balance presentation and generating additional reports for check control.

Functional description
======================

This module adds two main functionalities:

**Partner Ledger Report Enhancement**

Modifies the native Partner Ledger (Libro Mayor de Empresas) report to include Argentine fiscal information alongside each partner's name. The standard Odoo report only shows "Partner Name", while with this module it displays "Partner Name (CUIT: 1234567890)".

This functionality is essential for fiscal compliance in Argentina, as the report serves as the official detail of Debtors and Creditors at year-end, required for Annual Balance presentation to accounting and tax authorities.

**Interface changes:**
- Adds a new "Cheques a fecha" menu under Accounting → Reporting → Legal Statements
- Includes a wizard with fields to select limit date and journal (optional)
- Generates a PDF report with detailed listing of pending checks
- Archivos para declaración de distintos impuestos (principalmente percepciones y retenciones)

**Inflation adjustment index management**

Provides a model to manage inflation adjustment indices, which are used to adjust amounts for inflation. The model ensures that only one index can be set per month and that the date of the index corresponds to the first day of the month. The indexes are updated automatically from https://www.facpce.org.ar/indices-facpce/ .

Archivos para declaración de impuestos
======================================

* ARBA (PBA):
   * https://web.arba.gov.ar/agentes#presentacion-de-ddjj --> hacer click en "Instructivos y Marco Normativo - NOVEDAD -" dentro de DDJJ Periódicas Web IIBB
   * TXT Webservice (A122R): https://web.arba.gov.ar/Instructivos-y-Marco-Normativo-A-122R (ese enlace se obtiene de https://web.arba.gov.ar/agentes#presentacion-de-ddjj , luego hay que ir a la sección "Comprobantes de Retención (A-122R) Nuevo" y hacer click en "Instructivo y Marco Normativo"). Vigente desde 01/03/2026.

* AGIP:  https://www.agip.gob.ar/agentes/agentes-de-recaudacion/ib-agentes-recaudacion/aplicativo-arciba/aclaraciones-sobre-las-adecuaciones-al-aplicativo-e-arciba- (Version 3.0 aplicada el 07-05-2024)
   * Notas de credito  https://www.agip.gob.ar/filemanager/source/Agentes/De%20Recaudacion/Ingresos%20brutos/NC.PDF
   * Retencion y percepciones  https://www.agip.gob.ar/filemanager/source/Agentes/De%20Recaudacion/Ingresos%20brutos/RP.PDF

* MENDOZA https://www.atm.mendoza.gov.ar/portalatm/ModificarParametros?tipo=descargarUrl&url=/zoneBottom/serviciosDescargas/sarepe/files/SAREPE.pdf

* MISIONES: https://atmisiones.gob.ar/agentes-de-retencion-y-percepcion/ (ingresar en "https://atmisiones.gob.ar/", abajo a la derecha hacer click en "Guías y Manuales de Usuario" luego en "Manuales de Usuarios" finalmente en "Agentes Ret/Percep") --> hacer click en "AG IIBB -Instructivo del Formato Archivo carga DDJJ Retenciones desde 01-06-2023" y "AG IIBB -Instructivo del Formato Archivo carga DDJJ Percepción desde 01-06-2023".
            Correo DGR: mesadeayuda@tsgroup.com.ar

* SALTA: especificación en doc/Salta/Informacion General SIPOT.pdf (aplicativo SIPOT 3.3 de la Dirección General de Rentas de Salta), en la página 18, bajo el título "Formulario F912 ó F906 Declaración Jurada Informativa Mensual Agente de Percepción Actividades Económicas". Se implementó solo el TXT de percepciones (F912), con registros de 140 caracteres. No incluye retenciones (F914). Los comprobantes que no son factura, nota de crédito ni nota de débito A, B o C se informan como OTRO.

* SIRCAR: especificación en /doc/sircar

* SIFERE: especificación en /doc/sifere

* SANTA FE: especificación en /doc/Santa Fe (siprib). La especificación se obtuvo de https://www.santafe.gov.ar/index.php/web/content/view/full/249467/%28subtema%29/102284 --> aplicativo SiPRIB (versión 4.0 Release 2) de SIAP.

* TUCUMAN: especificación en doc/Tucuman/MRETPER6R2.pdf a partir de la página 12

* SICORE: la especificación se encuentra en /doc/sicore/ y se obtuvo del aplicativo SICORE v9.0 r22 de SIAP.

Installation
============

To install this module, you need to:

#. Install the module from Apps menu
#. The module will auto-install if l10n_ar and account_reports are installed

Configuration
=============

This module automatically:

#. Enhances the Partner Ledger report with CUIT information
#. Adds the "Cheques a fecha" menu under Accounting → Reporting → Legal Statements

Some tax returns need configuration, described below.

**SIFERE: SIRTAC and SIRCIP suffered taxes:**

The module creates two tax groups for companies with the "Responsable Inscripto" or "Exento" chart of accounts: "Ret/Perc Sirtac sufrida" and "Percepciones Sircip sufrida" (ARCA tribute code "07"). Taxes with no "Jurisdicción" in a tax group whose name contains "Sirtac" or "Sircip" (upper or lower case) go to the SIFERE report in three lines of their own: "Retenciones de Venta SIRTAC", "Percepciones de Compra SIRTAC" and "Percepciones de Compra SIRCIP". They are also included in the SIFERE TXT files, with jurisdiction code "000".

If a SIRTAC or SIRCIP tax is in another tax group, go to Accounting → Configuration → Taxes, open the tax and, in "Opciones avanzadas", set the right tax group and leave "Jurisdicción" empty.

**SIRE (Agente) tax return:**

The "SIRE (Agente)" return is fortnightly (1st to 15th and 16th to end of month) and includes vendor payment withholdings ("Tipo de Impuesto" = "Retención Pago de Proveedor") in one of the "Sire" tax groups below (names matched in upper or lower case). The module creates three tax groups for companies with the "Responsable Inscripto" or "Exento" chart of accounts: "Retenciones de IVA Sire" (ARCA tribute code "06"), "Retenciones de Ganancias Beneficiarios del Exterior Sire" and "Retenciones de SUSS Sire" (ARCA tribute code "01"). The report has three lines:

#. "Retenciones de IVA": taxes with ARCA tribute code "06" in a tax group whose name contains "IVA Sire" or "VAT Sire", such as "Retenciones de IVA Sire".
#. "Retenciones de ganancias beneficiarios del exterior": taxes with another ARCA tribute code in a tax group whose name contains "Beneficiarios del Exterior Sire" or "Beneficiaries Profits Sire", such as "Retenciones de Ganancias Beneficiarios del Exterior Sire".
#. "Retenciones de SUSS por compra": taxes with another ARCA tribute code in a tax group whose name contains "SUSS Sire", such as "Retenciones de SUSS Sire".

If a withholding tax is in another tax group (for example "Retención de SUSS" from the Argentinian chart of accounts), go to Accounting → Configuration → Taxes, open the tax and, in "Opciones avanzadas", set the right "Sire" tax group.

VAT withholdings in an "IVA Sire" / "VAT Sire" tax group are left out of the "SICORE (Agente)" report and TXT, so the same withholding is not settled twice. Earnings withholdings ("Earnings" or "Earnings Scale" type) always go to "SICORE (Agente)", even in a "Sire" tax group: none of the "SIRE (Agente)" lines take them.

The "SIRE (Agente)" returns are created only when there are SIRE withholdings, and not right after changing the tax group. To create them, use one of these options:

#. Open the "SIRE (Agente)" report on a period with SIRE withholdings and click "Returns". This creates the returns of the whole fiscal year at once.
#. Wait for the daily scheduled action that creates the tax returns.

When the module is updated, companies that had the "SIRE (Agente)" return type monthly and no SIRE returns yet are switched to fortnightly. Companies that already have SIRE returns keep their periodicity: to settle it fortnightly, open the "SIRE (Agente)" return type and set "Periodicity" to "Fortnightly".

By default the "SIRE (Agente)" closing entry uses the payable account of the ARCA contact. To use another account, set it in "AR Closing Account" on the "SIRE (Agente)" return type.

The "SUSS (Agente)" report and return type were removed: SUSS withholdings are settled in "SIRE (Agente)".

Usage
=====

**Partner Ledger Report:**
#. Go to Accounting → Reporting → Partner Ledger
#. Generate the report normally - partner names will automatically include CUIT information

**Checks to Date Report:**
#. Go to Accounting → Reporting → Legal Statements → Cheques a fecha
#. Select the date up to which you want to see pending checks
#. Optionally filter by journal
#. Click "Confirmar" to generate the PDF report

.. image:: https://odoo-community.org/website/image/ir.attachment/5784_f2813bd/datas
   :alt: Try me on Runbot
   :target: http://runbot.adhoc.com.ar/

Credits
=======

Images
------

* |company| |icon|

Contributors
============

* ADHOC SA

Maintainer
==========

|company_logo|

This module is maintained by ADHOC SA.

To contribute to this module, please visit https://www.adhoc.com.ar.
