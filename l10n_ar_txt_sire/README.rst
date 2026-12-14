.. |company| replace:: ADHOC SA

.. |company_logo| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-logo.png
   :alt: ADHOC SA
   :target: https://www.adhoc.com.ar

.. |icon| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-icon.png

.. image:: https://img.shields.io/badge/license-LGPL--3-blue.png
   :target: https://www.gnu.org/licenses/lgpl
   :alt: License: LGPL-3

========================
Tax Settlements For Sire
========================

Implementación:

* Archivos para declaración de impuesto SIRE de las retenciones aplicadas a sujetos domiciliados en el exterior y de las retenciones de seguridad social.

El módulo agrega los botones de descarga a la declaración "SIRE (Agente)" que define ``l10n_ar_account_reports``, uno por cada archivo. Cada archivo informa las retenciones del grupo de impuestos de su sección.

Archivos para declaración de impuestos
======================================

* F2003 CERTIFICADOS SUJETOS DOMICILIADOS EN EL EXTERIOR: https://www.afip.gob.ar/sire/documentos/SIRE-especificacion-para-emision-por-lote.pdf apartado 3. Informa las retenciones del grupo de impuestos "Retenciones de Ganancias Beneficiarios del Exterior Sire".
* F2004 CERTIFICADOS SEGURIDAD SOCIAL: https://www.afip.gob.ar/sire/documentos/SIRE-especificacion-para-emision-por-lote.pdf apartado 4. Informa las retenciones del grupo de impuestos "Retenciones de SUSS Sire".

Installation
============

To install this module, you need to:

#. Only need to install the module

Configuration
=============

To configure this module, you need to:

   1. Cada impuesto de retención tiene que estar en el grupo de impuestos del archivo que lo informa: "Retenciones de Ganancias Beneficiarios del Exterior Sire" o "Retenciones de SUSS Sire". Los dos grupos los crea ``l10n_ar_account_reports`` al cargar el plan de cuentas, y son los mismos con los que la declaración "SIRE (Agente)" arma sus secciones, así que el archivo informa lo que se ve en pantalla. Un impuesto fuera de esos grupos no entra en ningún archivo.
   2. El impuesto tiene que tener el código de régimen en el campo "Código" de la solapa "Opciones avanzadas". De ahí sale el campo "Régimen" de los dos archivos.
   3. Para el F2003, el contacto debe tener país y "Tipo de persona SIRE" (Física o Jurídica) en la solapa "Datos Fiscales" de la vista formulario del contacto. Ese campo decide el tipo de persona que informa el archivo (campo 27) y cuál de los dos CUIT del país se usa como clave del retenido (campo 23). Si es persona física, además hacen falta país de nacimiento y fecha de nacimiento. Estos datos no se piden al guardar el contacto sino al momento de generar el archivo txt, que es cuando la especificación SIRE los exige (campos 28 y 29, obligatorios cuando el retenido es persona física).
   4. Para el F2003, establecer "Sire Codigo Alicuota" en la solapa "Datos Fiscales" de la vista formulario del contacto. Si no lo establece entonces en el pago será requerido que lo establezca.

Usage
=====

To use this module, you need to:

#. Ir a Contabilidad / Declaraciones y abrir la declaración "SIRE (Agente)" del período.
#. Usar el botón "F2003 TXT" o "F2004 TXT" según el archivo que haya que presentar.

.. image:: https://odoo-community.org/website/image/ir.attachment/5784_f2813bd/datas
   :alt: Try me on Runbot
   :target: http://runbot.adhoc.com.ar/

Credits
=======

Images
------

* |company| |icon|

Contributors
------------

Maintainer
----------

|company_logo|

This module is maintained by the |company|.

To contribute to this module, please visit https://www.adhoc.com.ar.
