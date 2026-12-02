##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
from odoo.tests import tagged

from .common import TestL10nArAccountReportsCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestSifereTxt(TestL10nArAccountReportsCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        taxes = cls.perception_suffered_taxes["C"] + cls.perception_suffered_taxes["S"]
        for date in ("2035-02-03", "2035-02-05", "2035-02-05"):
            cls._create_invoice(taxes, date, move_type="in_invoice")

    def test_perceptions_follow_journal_items_order(self):
        report = self.env.ref("l10n_ar_account_reports.l10n_ar_sifere_report")
        options = self._report_options(report, "2035-02-01", "2035-02-28")
        handler = self.env["l10n_ar.sifere.report.handler"]
        records = handler.sifere_perc_txt(options)["file_content"].decode("ISO-8859-1").splitlines()
        msg = "\n".join(records)

        # record layout: jurisdiction (3), CUIT (13), date (10), pos + number (12)
        dates = [record[16:26] for record in records]
        self.assertEqual(dates, ["05/02/2035"] * 4 + ["03/02/2035"] * 2, msg)
        numbers = [record[26:38] for record in records]
        self.assertEqual(numbers[0], numbers[1], msg)
        self.assertEqual(numbers[2], numbers[3], msg)
        self.assertGreater(numbers[0], numbers[2], msg)
        jurisdictions = [record[:3] for record in records]
        self.assertNotEqual(jurisdictions[0], jurisdictions[1], msg)
        self.assertEqual(jurisdictions[:2], jurisdictions[2:4], msg)
        self.assertEqual(jurisdictions[:2], jurisdictions[4:], msg)
