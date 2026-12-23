from odoo import Command
from odoo.addons.l10n_ar_withholding.tests.test_withholding_ar_ri import TestArWithholdingArRi
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

# A period far from anything the database may already carry
TEST_PERIOD_DATE = "2015-06-10"


@tagged("-at_install", "post_install")
class TestResetToDraft(TestArWithholdingArRi):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dj_model = cls.env["l10n_ar.dj.arba"]
        cls.arba_company = cls.company_ri
        # Batch import: automatic mode would report to ARBA on payment post
        cls.arba_company.write({"l10n_ar_arba_env": "demo", "l10n_ar_arba_wh_mode": "batch_import"})

    def _create_ddjj(self, state, name):
        """Create a DDJJ as ARBA left it, bypassing the webservice."""
        ddjj = self.dj_model.create({"company_id": self.arba_company.id, "date": TEST_PERIOD_DATE})
        ddjj.write({"state": state, "name": name, "open_date": "2015-06-10 10:00:00"})
        return ddjj

    def _create_withholding_line(self, ddjj):
        """Create a supplier payment carrying a withholding already reported in the DDJJ."""
        payment = self.env["account.payment"].create(
            {
                "payment_type": "outbound",
                "partner_type": "supplier",
                "partner_id": self.res_partner_adhoc.id,
                "company_id": self.arba_company.id,
                "journal_id": self.company_data["default_journal_bank"].id,
                "date": TEST_PERIOD_DATE,
                "amount": 1000.0,
                "l10n_ar_withholding_line_ids": [
                    Command.create({"tax_id": self.tax_wth_test_2.id, "base_amount": 1000.0, "amount": 100.0})
                ],
            }
        )
        line = payment.l10n_ar_withholding_line_ids
        line.write({"l10n_ar_dj_arba_id": ddjj.id, "l10n_ar_cert_number": "2015/00001/00000001"})
        return line

    def test_ddjj_without_withholdings_is_reset_and_deleted(self):
        for state, name in (("open", "900000001"), ("close", "900000002")):
            with self.subTest(state=state):
                ddjj = self._create_ddjj(state, name)
                line = self._create_withholding_line(ddjj)
                # The user unlinks the withholding by hand, e.g. editing the payment in draft
                line.unlink()

                ddjj.action_draft()

                self.assertEqual(ddjj.state, "draft")
                self.assertFalse(ddjj.name, "The ID of a DJ that no longer exists in ARBA must not be kept")
                self.assertFalse(ddjj.open_date)
                ddjj.unlink()
                self.assertFalse(ddjj.exists())

    def test_ddjj_with_withholdings_stays_blocked(self):
        ddjj = self._create_ddjj("open", "900000003")
        line = self._create_withholding_line(ddjj)

        with self.assertRaisesRegex(UserError, "has withholding lines") as error:
            ddjj.action_draft()
        self.assertIn(line.payment_id.display_name, str(error.exception))
        self.assertEqual(ddjj.state, "open")
        self.assertEqual(ddjj.name, "900000003")

        with self.assertRaisesRegex(UserError, "draft state"):
            ddjj.unlink()
        self.assertTrue(ddjj.exists())

    def test_draft_ddjj_with_withholdings_cannot_be_deleted(self):
        ddjj = self.dj_model.create({"company_id": self.arba_company.id, "date": TEST_PERIOD_DATE})
        self._create_withholding_line(ddjj)

        with self.assertRaisesRegex(UserError, "has withholding lines"):
            ddjj.unlink()
        self.assertTrue(ddjj.exists())

    def test_withholdings_of_other_branches_block_too(self):
        """The DDJJ is shared by the branches: the withholdings the user does not see count as well."""
        branch = self.env["res.company"].create({"name": "ARBA Branch", "parent_id": self.arba_company.id})
        user = new_test_user(
            self.env,
            "arba_reset_user",
            groups="account.group_account_invoice",
            company_id=branch.id,
            company_ids=branch.ids,
        )
        ddjj = self._create_ddjj("open", "900000006")
        self._create_withholding_line(ddjj)
        self.env.flush_all()
        self.env.invalidate_all()
        ddjj_user = ddjj.with_user(user)
        self.assertFalse(ddjj_user.l10n_ar_withholding_ids)

        with self.assertRaisesRegex(UserError, "has withholding lines"):
            ddjj_user.action_draft()
        ddjj.state = "draft"
        with self.assertRaisesRegex(UserError, "has withholding lines"):
            ddjj_user.unlink()

    def test_reset_blocked_by_other_draft_of_the_period(self):
        ddjj = self._create_ddjj("open", "900000004")
        other_draft = self.dj_model.create({"company_id": self.arba_company.id, "date": TEST_PERIOD_DATE})

        with self.assertRaisesRegex(UserError, "two DDJJ in draft"):
            ddjj.action_draft()
        self.assertEqual(ddjj.state, "open")

        other_draft.unlink()
        closed = self._create_ddjj("close", "900000005")
        with self.assertRaisesRegex(UserError, "two DDJJ in draft"):
            (ddjj | closed).action_draft()
        self.assertEqual((ddjj | closed).mapped("state"), ["open", "close"])
