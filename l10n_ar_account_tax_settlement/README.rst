<<<<<<< HEAD
||||||| MERGE BASE
=======
.. |company| replace:: ADHOC SA

.. |company_logo| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-logo.png
   :alt: ADHOC SA
   :target: https://www.adhoc.com.ar

.. |icon| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-icon.png

.. image:: https://img.shields.io/badge/license-AGPL--3-blue.png
   :target: https://www.gnu.org/licenses/agpl
   :alt: License: AGPL-3

=============================
Tax Settlements For Argentina
=============================

Este módulo imlementa:

* Archivos para declaración de distintos impuestos (principalmente percepciones y retenciones)
* Funcionalidad y datos para auste por inflación (The index are extracted from https://www.facpce.org.ar/indices-facpce/)
* Al momento de instalar el módulo o crear nuevas compañías argentinas con plan de cuentas establecido se crean los diarios de liquidación de impuestos correspondientes.
* Aviso y reasignación de la liquidación cuando se edita un pago con retenciones ya declaradas.
* Impuesto **Percepción SIRCIP sufrida**, que no va en el TXT de SIFERE.

Percepciones SIRCIP sufridas
============================

Cuando un proveedor agente de SIRCIP nos percibe, la percepción se carga en la factura de proveedor con el
impuesto de compra **Percepción SIRCIP sufrida**, igual que las sufridas de cada provincia (importe fijo,
que se ajusta en la factura). El módulo lo crea en todas las compañías argentinas, sean agentes de SIRCIP o
no, con su propia cuenta (*Percepción IIBB SIRCIP sufrida*, junto a las de percepciones sufridas del plan)
y la etiqueta *Pagos a Cuenta IIBB*, así que se liquida en el diario **Liquidación de IIBB** como las demás.
Se crea al instalar o actualizar el módulo y al instalar el plan de cuentas de una compañía nueva.

Lo que cambia es el TXT de SIFERE: según la Comisión Arbitral, una vez que el agente presenta su DDJJ,
SIFERE Web carga solo las percepciones SIRCIP en las deducciones del percibido, ya distribuidas por
jurisdicción (igual que SIRCREB y SIRTAC). Si fueran en el TXT, se deducirían dos veces. Por eso el
impuesto tiene tildado **Excluido de SIFERE**: sus percepciones no van al archivo de percepciones sufridas,
y la ventana de descarga avisa qué comprobantes las traen. El mismo tilde sirve para cualquier otro
impuesto de compra que SIFERE Web cargue solo.

Reasignación de liquidaciones de retenciones
============================================

Al pasar a borrador un pago con retenciones ya liquidadas y modificar cualquier dato, el apunte de la
retención se borra y se vuelve a crear sin el vínculo a la liquidación donde había sido declarado, por lo
que la retención vuelve a ofrecerse como pendiente de liquidar. El módulo guarda esa liquidación en el
asiento del pago, avisa en el formulario del pago y ofrece un botón que vuelve a vincular el apunte, sin
tocar importes, cuentas, fechas ni estados. Si no se puede identificar la liquidación de origen -por
ejemplo, en pagos que se rompieron antes de instalar esta versión- se ofrece elegirla, priorizando las
liquidaciones que quedaron con un faltante por ese importe. La reasignación se rechaza si la liquidación
elegida no tiene un faltante por el importe de la retención: en ese caso el importe cambió o la
liquidación ya fue corregida a mano, y hay que revisarla.

Archivos para declaración de impuestos
======================================

TODO: implementar sicore para percepciones, por ahora solo esta para retenciones (y de ganancias)
Especificación de archivos:

* SICORE: Algunoas links de neteres:

 * Detalle con captura de lo que solicita y lo que tenemos implementado: http://www.planillasutiles.com.ar/2014/09/hoja-de-calculos-para-importar-las.html . En /data/relaciones-codigos-sicore.xlsx dejamos archivo relaciones-codigos-sicore.xlsx con combinaciones entre código de impuesto, código régimen y código condición.

* SIFERE: https://drive.google.com/open?id=0B3trzV0e2WzvcG5kOVI5cTdjQm1lSWtpcFhzVFlWSlctQ0Nv y mas data aca http://www.ca.gov.ar/faqs/preguntas-generales/sifere/sifere-faq/como-armar-los-archivos-en-formato-txt-para-cargar-los-conceptos-de-retenciones-percepciones-comunes-y-aduaneras-y-recaudaciones-bancarias-en-el-aplicativo-sifere. Mas de sifere tmb acá https://drive.google.com/open?id=0B3trzV0e2WzvUjB1MnhXT0VteFE

* SIFERE en xml web?: http://www.comarb.gov.ar/descargar/faqs/sifere_web/importacion_xml_sifereweb.pdf

* ARBA:
   * Archivos txt: https://web.arba.gov.ar/instructivo-y-marco-normativo (ese enlace se obtiene de https://web.arba.gov.ar/agentes#presentacion-de-ddjj , luego hay que ir a la sección "DDJJ Periódicas Web IIBB NOVEDAD" y hacer click en "Instructivos y Marco Normativo - NOVEDAD -"). Vigente para operaciones a partir del 01/03/2026.
   * TXT Webservice (A122R): https://web.arba.gov.ar/Instructivos-y-Marco-Normativo-A-122R (ese enlace se obtiene de https://web.arba.gov.ar/agentes#presentacion-de-ddjj , luego hay que ir a la sección "Comprobantes de Retención (A-122R) Nuevo" y hacer click en "Instructivo y Marco Normativo"). Vigente desde 01/03/2026.

* AGIP:  https://www.agip.gob.ar/agentes/agentes-de-recaudacion/ib-agentes-recaudacion/aplicativo-arciba/aclaraciones-sobre-las-adecuaciones-al-aplicativo-e-arciba- (Version 3.0 aplicada el 07-05-2024)
   * Notas de credito  https://www.agip.gob.ar/filemanager/source/Agentes/De%20Recaudacion/Ingresos%20brutos/NC.PDF
   * Retencion y percepciones  https://www.agip.gob.ar/filemanager/source/Agentes/De%20Recaudacion/Ingresos%20brutos/RP.PDF

* MENDOZA https://www.atm.mendoza.gov.ar/portalatm/ModificarParametros?tipo=descargarUrl&url=/zoneBottom/serviciosDescargas/sarepe/files/SAREPE.pdf

* DREI retenciones aplicadas:
   Longitud total de 151 caracteres.
   ** Estructura del archivo:
   cuit (req): 11, razon_soc (req): 80, nro_certificado: 10, fecha_ret: 10 (formato "dd/mm/aaaa"), base_imp: 09.2, alicuota: 09.6, importe (req): 09.2
   Los campos "base_imp","alicuota","importe" son  numéricos , deben completarse con ceros a la izquierda y tienen "." decimal.

* Retenciones y percepciones de IVA sufridas:
   * Especificación en ticket 54274 (en una archivo adjunto IVAEspecificación Percepcion y Retencinoes Iva.pdf)

* MISIONES: https://www.atm.misiones.gob.ar/index.php/guia-de-tramites/instructivos/category/53-agentes
            Correo DGR: mesadeayuda@tsgroup.com.ar


Installation
============

To install this module, you need to:

#. Only need to install the module

Configuration
=============

To configure this module, you need to:

#. Nothing to configure

Usage
=====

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

>>>>>>> FORWARD PORTED
