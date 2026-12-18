from odoo.addons.l10n_ar_account_reports.tests.common import TestL10nArAccountReportsCommon
from odoo.tests import tagged


@tagged("post_install_l10n", "post_install", "-at_install")
class TestBackwardRegime(TestL10nArAccountReportsCommon):
    """An earnings withholding migrated from 16/17 points to a generic tax and keeps the applied regime in
    regime_code: the SICORE TXT informs that regime, not the one of the tax of the line."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.handler = cls.env["l10n_ar.sicore.report.handler"]
        cls.regime_tax = cls._company_tax("ex_tax_withholding_profits_regimen_19_insc")
        cls.payment = cls._create_payment_with_withholdings(
            cls.tax_withholding_earnings, "2035-02-10", price_unit=cls.earnings_base
        )
        cls.move_line = cls._tax_move_lines(cls.payment.move_id, cls.tax_withholding_earnings)

    def _sicore_regime_field(self):
        [(*_key, record)] = self.handler._get_sicore_withholding_content(self.move_line)
        return record[48:51]

    def _expected_field(self, tax):
        return self.handler._sicore_regime(tax, "0217", is_withholding=True)[0]

    def test_regime_of_the_withholding_is_informed(self):
        self.assertEqual(self._sicore_regime_field(), self._expected_field(self.tax_withholding_earnings))

        self.payment.withholding_line_ids.regime_code = self.regime_tax.l10n_ar_code

        self.assertEqual(self.move_line._get_settlement_tax(), self.regime_tax)
        self.assertEqual(self._sicore_regime_field(), self._expected_field(self.regime_tax))

    def test_regime_wins_over_the_partner_aliquot_on_an_archived_backward_tax(self):
        self.tax_withholding_earnings.write({"is_backward_tax": True, "active": False})
        self.payment.withholding_line_ids.regime_code = self.regime_tax.l10n_ar_code

        self.assertEqual(self.move_line._get_settlement_tax(), self.regime_tax)
