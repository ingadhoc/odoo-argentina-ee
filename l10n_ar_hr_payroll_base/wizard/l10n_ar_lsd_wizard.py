from datetime import datetime, time, timedelta

import stdnum.ar
from odoo import fields, models
from odoo.addons.l10n_ar.tools.partner_identifiers import AR_CUIT_AFIP_CODE
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes


def _amount(value):
    return f"{round(abs(value) * 100):015d}"


def _code(record, width):
    return (record.code or "").zfill(width)[-width:] if record else "0" * width


class L10nArLsdWizard(models.TransientModel):
    _name = "l10n_ar.lsd.wizard"
    _description = "Digital payroll book"

    run_ids = fields.Many2many(
        "hr.payslip.run", string="Batches", default=lambda self: [(6, 0, self.env.context.get("active_ids", []))]
    )
    liquidation_number = fields.Integer("Settlement Number", default=1)
    lsd_file = fields.Binary("File", readonly=True, attachment=False)
    lsd_filename = fields.Char()

    def action_generate(self):
        slips = self.run_ids.slip_ids.filtered(lambda s: s.state in ("validated", "paid"))
        if not slips:
            raise UserError(self.env._("The batches have no validated payslips."))
        company = slips.company_id
        if len(company) > 1:
            raise UserError(self.env._("All batches must belong to the same company."))
        payment_date = self.run_ids.filtered("l10n_ar_payment_date")[:1].l10n_ar_payment_date
        if not payment_date:
            raise UserError(self.env._("Set the payment date on the batch."))
        if len({(d.year, d.month) for d in slips.mapped("date_to")}) > 1:
            raise UserError(self.env._("All payslips must belong to the same month."))
        self._check_time_off_situations(slips)
        self._check_lsd_codes(slips)
        period = max(slips.mapped("date_to"))
        partner = company.partner_id
        cuit = (
            stdnum.ar.cuit.compact(partner.vat)
            if partner.vat and partner.l10n_ar_afip_code == AR_CUIT_AFIP_CODE
            else ""
        )
        if len(cuit) != 11 or not cuit.isdigit():
            raise UserError(self.env._("The CUIT (11 digits) of %s is missing.", company.name))
        rows = [f"01{cuit}SJ{period:%Y%m}M{self.liquidation_number:05d}30{len(slips.employee_id):06d}"]
        for employee in slips.employee_id:
            rows += self._get_employee_rows(employee, slips.filtered(lambda s: s.employee_id == employee), payment_date)
        content = "\r\n".join(rows) + "\r\n"
        self.write(
            {
                "lsd_file": BinaryBytes(content.encode("latin-1", "replace")),
                "lsd_filename": f"LSD_{cuit}_{period:%Y%m}.txt",
            }
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _lsd_code(self, line):
        rule = line.salary_rule_id
        second_half = line.slip_id.date_to.month > 6 and rule.l10n_ar_lsd_code_second_half
        return second_half or rule.l10n_ar_lsd_code

    def _check_lsd_codes(self, slips):
        """Every concept of the file must be one of the employer's concepts in ARCA, never an Odoo code."""
        lines = slips._l10n_ar_lines(["REM", "NOREM", "INDEM", "DED"]).filtered(lambda l: not self._lsd_code(l))
        if lines:
            raise UserError(
                self.env._(
                    "Set the LSD code of these salary rules, used in the period: %s",
                    ", ".join(sorted({f"{rule.name} ({rule.code})" for rule in lines.salary_rule_id})),
                )
            )

    def _check_time_off_situations(self, slips):
        """Time off whose work entry type has no employment status would go to the file as the history status."""
        # Validated time off; one day of margin for the time zones.
        leaves = (
            self.env["resource.calendar.leaves"]
            .sudo()
            .search(
                [
                    ("resource_id", "in", slips.employee_id.resource_id.ids),
                    ("holiday_id", "!=", False),
                    ("holiday_id", "not any", [("payslip_state", "=", "blocked")]),
                    ("date_from", "<", datetime.combine(max(slips.mapped("date_to")) + timedelta(days=2), time.min)),
                    ("date_to", ">", datetime.combine(min(slips.mapped("date_from")) - timedelta(days=1), time.min)),
                    ("work_entry_type_id.l10n_ar_situation_id", "=", False),
                ]
            )
        )
        if leaves:
            raise UserError(
                self.env._(
                    "Set the employment status (AR) of these work entry types, used by time off in the period: %s",
                    ", ".join(sorted(set(leaves.work_entry_type_id.mapped("name")))),
                )
            )

    def _get_employee_rows(self, employee, slips, payment_date):
        cuil = employee._l10n_ar_cuil()
        if len(cuil) != 11:
            raise UserError(self.env._("The CUIL (11 digits) of %s is missing.", employee.name))
        job = (employee.job_title or employee.job_id.name or "")[:50]
        cbu = employee.primary_bank_account_id.sanitized_account_number or ""
        if len(cbu) != 22 or not cbu.isdigit():
            raise UserError(self.env._("The CBU (22 digits) of %s is missing.", employee.name))
        rows = [
            f'02{cuil}{(employee.l10n_ar_file_number or ""):<10}{job:<50}{cbu}030'
            f'{payment_date:%Y%m%d}{payment_date:%Y%m%d}3'
        ]

        concepts = {}
        for line in slips._l10n_ar_lines(["REM", "NOREM", "INDEM", "DED"]):
            code = self._lsd_code(line)
            unit, qty = (line.l10n_ar_unit, line.l10n_ar_quantity) if line.l10n_ar_unit else (" ", 0)
            concept = concepts.setdefault(code, {"unit": unit, "qty": 0.0, "total": 0.0})
            concept["qty"] = qty if unit == "%" else concept["qty"] + qty
            concept["total"] += line.total
        for code, c in concepts.items():
            rows.append(
                f'03{cuil}{code[:10]:<10}{round(c["qty"] * 100):05d}{c["unit"]}{_amount(c["total"])}'
                f'{"D" if c["total"] < 0 else "C"}      '
            )

        def total(codes):
            return sum(slips._l10n_ar_lines(codes).mapped("total"))

        rem = total(["REM"])
        missing_base = slips.filtered(lambda s: s._l10n_ar_lines(["REM"]) and not s.l10n_ar_contribution_base)
        if missing_base:
            raise UserError(
                self.env._(
                    "The capped contribution base of %s is missing: it is written with the payslip amounts.",
                    employee.name,
                )
            )
        capped = sum(slips.mapped("l10n_ar_contribution_base"))
        days = sum(
            slips.line_ids.filtered(lambda l: l.code in ("BASIC", "FERIADO") and l.l10n_ar_unit == "D").mapped(
                "l10n_ar_quantity"
            )
        )
        bases = [rem + total(["NOREM", "INDEM"]), capped, rem, rem, capped, capped, 0, 0, rem, rem, 0, 0, rem, 0]
        spouse, children = employee._l10n_ar_family_at(max(slips.mapped("date_to")))
        rows.append(
            f"04{cuil}{int(spouse)}{children:02d}010"
            f'{slips.company_id.l10n_ar_employer_type or "1"}01 '
            f"{_code(employee.l10n_ar_condition_id, 2)}{_code(employee.l10n_ar_activity_id, 3)}"
            f"{_code(employee.l10n_ar_modality_id, 3)}{_code(employee.l10n_ar_casualty_id, 2)}"
            f"{_code(employee.l10n_ar_zone_id, 2)}{self._get_situations(employee, slips)}"
            f'{min(round(days), 99):02d}000{"0" * 10}{_code(employee.l10n_ar_health_insurance_id, 6)}00'
            f'{"0" * 90}{"".join(_amount(b) for b in bases)}'
        )
        return rows

    def _get_situations(self, employee, slips):
        """Up to three (situation code, start day) pairs for the month, from the employment status of the payslips."""
        lines = slips.l10n_ar_situation_line_ids.sorted(lambda l: (l.payslip_id.date_from, l.day))
        if not lines:
            raise UserError(
                self.env._(
                    "%s has no employment status on the payslip: set the employee history and recompute it.",
                    employee.name,
                )
            )
        situations = []
        for line in lines:
            code = _code(line.situation_id, 2)
            if not situations or situations[-1][0] != code:
                situations.append((code, line.day))
        if len(situations) > 3:
            raise UserError(
                self.env._("%s has more than three employment status changes in the period.", employee.name)
            )
        situations += [("00", 0)] * (3 - len(situations))
        return "".join(f"{code}{day:02d}" for code, day in situations)
