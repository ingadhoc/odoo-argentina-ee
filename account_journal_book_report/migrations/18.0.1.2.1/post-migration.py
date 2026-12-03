OLD_PATH = "account_journal_book_report/report/account_journal_book_report.ods"
NEW_PATH = "account_journal_book_report/wizard/account_journal_book_report.ods"


def migrate(cr, version):
    # The report record kept noupdate from 17.0, so its template path was never refreshed
    cr.execute("UPDATE ir_act_report_xml SET report_file = %s WHERE report_file = %s", (NEW_PATH, OLD_PATH))
