.. |company| replace:: ADHOC SA

.. |company_logo| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-logo.png
   :alt: ADHOC SA
   :target: https://www.adhoc.com.ar

.. |icon| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-icon.png

.. image:: https://img.shields.io/badge/license-LGPL--3-blue.png
   :target: https://www.gnu.org/licenses/lgpl
   :alt: License: LGPL-3

=================================================
Thermal Invoice Ticket - Argentinian Localization
=================================================

Adds the Argentinian blocks to the 80mm thermal invoice ticket of ``account_thermal_ticket``. They apply only to companies whose fiscal country is Argentina; documents of other companies keep the generic ticket.

Installation
============

To install this module, you need to:

#. Install the module from the Apps menu. It depends on ``account_thermal_ticket``, ``l10n_ar_edi`` and ``l10n_ar_ux``.

Usage
=====

Open an invoice and use the **Print Thermal Ticket** button of the form. The ticket is chosen by the journal:

* Journals with an **AFIP POS Number** (issued through ARCA) print the fiscal ticket, which adds:

  * Document letter and code, and the RG 5003 legend of a Factura A to a Monotributista, as the A4 invoice prints it.
  * ARCA authorization: QR code, CAE and CAE due date.
  * Fiscal transparency regime (Law 27.743).

* Journals without an AFIP POS Number (for example an auxiliary company that does not invoice electronically) print the generic ticket extended with the blocks that do not need an authorised document.

Both tickets include:

* Issuer: VAT condition, CUIT, gross income number and activities start date.
* Customer: VAT condition and identification.
* The address and logo of the partner of the **AFIP POS**, when the journal has one, instead of the company ones.
* VAT rate on each line and breakdown of the totals (VAT and other taxes) when the tax is discriminated. When it is not (letters B and C, and documents without letter ruled by the journal setting), prices include taxes and the ticket goes straight to the total.

The rule that decides if the tax is discriminated is the one the localization uses for the A4 invoice, so both reports of one document agree.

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
