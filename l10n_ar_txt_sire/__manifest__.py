{
    "name": "Txt SIRE",
    "version": "20.0.1.0.0",
    "category": "Accounting",
    "author": "ADHOC SA",
    "website": "www.adhoc.com.ar",
    "license": "LGPL-3",
    "depends": [
        "l10n_ar_account_reports",
        "l10n_ar_tax",
    ],
    "data": ["data/account_report.xml", "views/res_partner_view.xml", "views/account_payment_view.xml"],
    "demo": ["demo/account_demo.xml"],
    "installable": True,
    "auto_install": False,
    "application": False,
}
