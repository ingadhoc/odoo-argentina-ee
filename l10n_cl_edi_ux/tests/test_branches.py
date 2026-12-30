from unittest.mock import patch

from freezegun import freeze_time
from odoo.addons.l10n_cl_edi.tests.common import _is_valid_certificate
from odoo.addons.l10n_cl_edi.tests.test_l10n_cl_branches import TestL10nClBranches
from odoo.exceptions import UserError
from odoo.models import BaseModel
from odoo.tests import tagged


@tagged("post_install_l10n", "post_install", "-at_install")
@freeze_time("2019-10-24T20:00:00", tz_offset=3)  # the native invoices are of that week
@patch("odoo.addons.certificate.models.certificate.CertificateCertificate._compute_is_valid", _is_valid_certificate)
class TestBranchesSameRut(TestL10nClBranches):
    """The native suite, with branches that repeat the RUT of their parent, plus the auxiliary."""

    allow_inherited_tests_method = True

    @classmethod
    def setUpClass(cls):
        # The native setup writes a field of account_invoice_extract, which l10n_cl_edi does not depend on
        # and runbot does not install. Skipping would leave the module without tests, and that fails too.
        native_write = BaseModel.write

        def write(records, vals):
            if records._name == "res.company":
                vals = {fname: value for fname, value in vals.items() if fname in records._fields}
            return native_write(records, vals)

        with patch.object(BaseModel, "write", write):
            super().setUpClass()
        (cls.branch_a | cls.branch_b).vat = cls.parent_company.vat

    def test_branches_repeat_the_rut_of_their_parent(self):
        for branch in (self.branch_a, self.branch_b):
            self.assertEqual(branch.vat, self.parent_company.vat)
            self.assertEqual(branch._l10n_cl_get_root_company(), self.parent_company)
        self.assertEqual(
            self.parent_company._l10n_cl_get_rut_companies(), self.parent_company | self.branch_a | self.branch_b
        )

    def test_an_auxiliary_without_rut_cannot_issue(self):
        self.branch_a.vat = False
        with self.assertRaisesRegex(UserError, "auxiliary company"):
            self._post_invoice(self.branch_a)
        with self.assertRaisesRegex(UserError, "auxiliary company"):
            self.env.ref("l10n_cl.dc_a_f_dte")._get_caf_file(self.branch_a.id, 1)

    def test_the_status_of_an_issued_document_can_be_asked_without_rut(self):
        """A branch that issued before the rule must not stop the job that asks the SII for every company."""
        self._post_invoice(self.branch_a)
        self.branch_a.vat = False
        self.assertEqual(self.branch_a.sudo()._get_digital_signature(), self.certificate)
