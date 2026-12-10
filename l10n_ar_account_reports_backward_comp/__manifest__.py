##############################################################################
#
#    Copyright (C) 2015  ADHOC SA  (http://www.adhoc.com.ar)
#    All Rights Reserved.
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################
{
    "name": "Backward compatibility for tax Settlements on Argentina",
    "version": "19.0.1.0.0",
    "category": "Accounting",
    "author": "ADHOC SA",
    "website": "www.adhoc.com.ar",
    "license": "LGPL-3",
    "images": [],
    "depends": [
        "l10n_ar_tax_backward_compatibility",
        "l10n_ar_account_reports",
<<<<<<< 7d45e51a0e365f2c157003f94ca19437441e155b:l10n_ar_account_reports_backward_comp/__manifest__.py
||||||| aa15002a810a1943778a6754d1d4827c911bdd55:l10n_ar_account_tax_settlement/__manifest__.py
        "l10n_ar_ux",
        "l10n_ar_tax",
        "account_payment_pro_receiptbook",
    ],
    "data": [
        "data/inflation_adjustment_index.xml",
        "data/ir_actions_server.xml",
        "data/account_report_data.xml",
        "views/inflation_adjustmen_index_view.xml",
        "views/account_tax_view.xml",
        "views/account_payment_view.xml",
        "wizards/inflation_adjustment_view.xml",
        "wizards/tax_settlement_reassign_view.xml",
        "security/ir.model.access.csv",
=======
        "l10n_ar_ux",
        "l10n_ar_tax",
        "account_payment_pro_receiptbook",
    ],
    "data": [
        "data/inflation_adjustment_index.xml",
        "data/ir_actions_server.xml",
        "data/account_report_data.xml",
        "data/account_tax_data.xml",
        "views/inflation_adjustmen_index_view.xml",
        "views/account_tax_view.xml",
        "views/account_payment_view.xml",
        "wizards/inflation_adjustment_view.xml",
        "wizards/tax_settlement_reassign_view.xml",
        "security/ir.model.access.csv",
>>>>>>> af1a9075c24a8931fdb136961731bf01ccc0aeae:l10n_ar_account_tax_settlement/__manifest__.py
    ],
<<<<<<< 7d45e51a0e365f2c157003f94ca19437441e155b:l10n_ar_account_reports_backward_comp/__manifest__.py
    "data": [],
    "post_init_hook": "post_init_hook",
    "demo": [],
||||||| aa15002a810a1943778a6754d1d4827c911bdd55:l10n_ar_account_tax_settlement/__manifest__.py
    "demo": [],
=======
    "demo": [
        "demo/account_supplier_invoice_demo.xml",
    ],
>>>>>>> af1a9075c24a8931fdb136961731bf01ccc0aeae:l10n_ar_account_tax_settlement/__manifest__.py
    "test": [],
    "installable": True,
    "auto_install": True,
    "application": False,
}
