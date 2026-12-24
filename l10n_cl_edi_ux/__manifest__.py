{
    "name": "Chilean Electronic Invoicing UX",
    "version": "20.0.1.0.0",
    "category": "Localization/Chile",
    "sequence": 14,
    "author": "ADHOC SA",
    "website": "www.adhoc.com.ar",
    "license": "LGPL-3",
    "summary": "Branches with the RUT of their parent issue with its certificate and folios",
    "depends": [
        "account_ux",  # legal_entity_root_id
        "l10n_cl_edi",
    ],
    "data": [
        "views/res_company_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
