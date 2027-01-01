from unittest.mock import patch

from dateutil.relativedelta import relativedelta
from odoo import fields
from odoo.addons.l10n_ar_edi.tests.common import TestArEdiCommon
from odoo.exceptions import RedirectWarning
from odoo.tests import tagged


@tagged("post_install", "post_install_l10n", "-at_install")
class TestAfipDateOrder(TestArEdiCommon):
    @classmethod
    @TestArEdiCommon.setup_afip_ws("wsfe")
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.res_partner_adhoc
        cls.journal = cls._create_journal("wsfe")
        cls.today = fields.Date.context_today(cls.env["account.move"])

    def _fix_dates(self, moves):
        """Run the fix action without going to ARCA; return the moves it posted."""
        posted = self.env["account.move"]

        def fake_action_post(records):
            nonlocal posted
            posted |= records

        with patch.object(type(self.env["account.move"]), "action_post", fake_action_post):
            moves.l10n_ar_action_set_last_afip_date()
        return posted

    def _new_invoice(self, invoice_date, journal=None, partner=None):
        return self._create_invoice_ar(
            partner_id=partner or self.partner,
            journal_id=journal or self.journal,
            invoice_date=invoice_date,
            invoice_line_ids=[self._prepare_invoice_line(product_id=self.product_iva_21, price_unit=100)],
        )

    def _authorized_in_arca(self, invoice):
        """Mark the invoice as posted with a CAE without calling ARCA."""
        invoice.l10n_ar_afip_auth_code = "76123456789012"
        self.env.cr.execute("UPDATE account_move SET state = 'posted' WHERE id = %s", [invoice.id])
        invoice.invalidate_recordset(["state"])

    def test_earlier_date_raises_with_fix_action(self):
        last = self._new_invoice(self.today)
        self._authorized_in_arca(last)
        earlier = self._new_invoice(self.today - relativedelta(days=2))
        earlier.l10n_latam_document_type_id = last.l10n_latam_document_type_id

        with self.assertRaises(RedirectWarning) as error:
            earlier._l10n_ar_check_afip_date_order()
        action_id = error.exception.args[1]
        self.assertEqual(action_id, self.env.ref("l10n_ar_edi_ux.action_l10n_ar_set_last_afip_date").id)

        self.assertEqual(self._fix_dates(earlier), earlier)
        self.assertEqual(earlier.invoice_date, self.today)
        earlier._l10n_ar_check_afip_date_order()

    def test_same_or_later_date_passes(self):
        last = self._new_invoice(self.today - relativedelta(days=2))
        self._authorized_in_arca(last)
        later = self._new_invoice(self.today)
        later.l10n_latam_document_type_id = last.l10n_latam_document_type_id
        later._l10n_ar_check_afip_date_order()

    def test_other_document_type_is_ignored(self):
        # Invoice A to a registered taxpayer, invoice B to a final consumer: same journal, different type.
        last = self._new_invoice(self.today)
        self._authorized_in_arca(last)
        earlier = self._new_invoice(self.today - relativedelta(days=2), partner=self.partner_cf)
        self.assertNotEqual(earlier.l10n_latam_document_type_id, last.l10n_latam_document_type_id)
        earlier._l10n_ar_check_afip_date_order()

    def test_batch_reports_and_fixes_only_wrong_documents(self):
        """A batch mixing journals and dates: only the wrong ones are reported and fixed."""
        other_journal = self._create_journal("wsfe")
        last_1 = self._new_invoice(self.today - relativedelta(days=1))
        self._authorized_in_arca(last_1)
        last_2 = self._new_invoice(self.today - relativedelta(days=3), journal=other_journal)
        self._authorized_in_arca(last_2)

        wrong_1 = self._new_invoice(self.today - relativedelta(days=4))
        right_1 = self._new_invoice(self.today)
        wrong_2 = self._new_invoice(self.today - relativedelta(days=5), journal=other_journal)
        right_2 = self._new_invoice(self.today - relativedelta(days=3), journal=other_journal)
        batch = wrong_1 + right_1 + wrong_2 + right_2
        for move in batch:
            last = last_1 if move.journal_id == self.journal else last_2
            move.l10n_latam_document_type_id = last.l10n_latam_document_type_id

        with self.assertRaises(RedirectWarning) as error:
            batch._l10n_ar_check_afip_date_order()
        self.assertEqual(set(error.exception.args[3]["active_ids"]), set((wrong_1 + wrong_2).ids))

        self.assertEqual(self._fix_dates(batch), wrong_1 + wrong_2)
        self.assertEqual(wrong_1.invoice_date, last_1.invoice_date)
        self.assertEqual(wrong_2.invoice_date, last_2.invoice_date)
        self.assertEqual(right_1.invoice_date, self.today)
        self.assertEqual(right_2.invoice_date, self.today - relativedelta(days=3))
        batch._l10n_ar_check_afip_date_order()
