import json
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

import pyarrow.parquet as pq

import extract
import panel

HEAD = """<html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" xmlns:x="http://www.xbrl.org/2003/instance"
 xmlns:d="http://xbrl.org/2006/xbrldi">"""


def ctx(name, start, end, member=""):
    dim = f'<x:entity><x:segment><d:explicitMember dimension="b:GroupCompanyDataDimension">b:{member}' \
          '</d:explicitMember></x:segment></x:entity>' if member else ""
    return f'<x:context id="{name}">{dim}<x:period><x:instant>{end}</x:instant></x:period></x:context>' \
           f'<x:context id="{name}d">{dim}<x:period><x:startDate>{start}</x:startDate><x:endDate>{end}</x:endDate>' \
           '</x:period></x:context>'


CONTEXTS = ctx("c", "2024-01-01", "2024-12-31") + ctx("p", "2023-01-01", "2023-12-31") \
    + ctx("g", "2024-01-01", "2024-12-31", "Consolidated") + ctx("co", "2024-01-01", "2024-12-31", "Company") \
    + ctx("s", "2024-07-01", "2024-12-31") + "".join(
        f'<x:unit id="{u.split(":")[1]}"><x:measure>{u}</x:measure></x:unit>'
        for u in ("iso4217:GBP", "iso4217:EUR", "xbrli:pure"))

CONTEXTS_DUE = '<x:context id="NAME"><x:entity><x:segment><d:explicitMember dimension="b:MaturitiesOrExpirationPeriodsDimension">' \
    'b:MEMBER</d:explicitMember></x:segment></x:entity><x:period><x:instant>2024-12-31</x:instant></x:period></x:context>'


def text(tag, value, extra=""):
    return f'<ix:nonNumeric name="b:{tag}" contextRef="cd" {extra}>{value}</ix:nonNumeric>'


def assets(value, context="c", unit="GBP", extra=""):
    return f'<ix:nonFraction name="a:NetAssetsLiabilities" contextRef="{context}" unitRef="{unit}" {extra}>{value}</ix:nonFraction> '


def staff(value, context="cd", unit="pure", extra=""):
    return f'<ix:nonFraction name="a:AverageNumberEmployeesDuringPeriod" contextRef="{context}" unitRef="{unit}" {extra}>{value}</ix:nonFraction> '


START = text("StartDateForPeriodCoveredByReport", "2024-01-01")
END = text("EndDateForPeriodCoveredByReport", "31 December 2024", 'format="t:datelonguk"')
AMENDED = text("ReportAnAmendedRevisedVersionPreviouslyFiledReportTruefalse", "true")


class PanelTest(unittest.TestCase):
    def run_panel(self, *bodies, dates=START + END, company="00001234"):
        """File each body as a separate filing by one company."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        source, out = Path(tmp.name) / "a.zip", Path(tmp.name) / "out"
        with ZipFile(source, "w") as z:
            for i, body in enumerate(bodies):
                z.writestr(f"Prod1_{i}_{company}_20241231.html", HEAD + CONTEXTS + dates + body + "</html>")
        extract.build(source, out)
        self.report = panel.build(out)
        self.observations = pq.read_table(out / "observations.parquet").to_pylist()
        return pq.read_table(out / "accounts.parquet").to_pylist()

    def check(self, body, metric, value, status, reason=None):
        row, = self.run_panel(body)
        self.assertEqual((row[metric], row[metric + "_status"]), (value, status))
        self.assertEqual(row[metric + "_observation_id"] is None, value is None)
        if reason:
            self.assertIn(reason, {o["reason"] for o in self.observations})

    def test_negative_scaled_assets(self):
        self.check("(" + assets("1,234.5", extra='sign="-" scale="3" format="t:numdotdecimal"') + ")",
                   "net_assets", Decimal(-1234500), "accepted")

    def test_zero_is_not_missing(self):
        self.check(assets("0"), "net_assets", Decimal(0), "accepted")
        self.check(assets("-", extra='format="t:numdash"'), "net_assets", Decimal(0), "accepted")
        self.check(assets("", extra='xsi:nil="true" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'),
                   "net_assets", None, "rejected", "nil")
        self.check("", "net_assets", None, "missing")

    def test_rendered_negative_without_sign(self):
        reason = "rendered_negative_without_sign"
        self.check("<b>(\n" + " " * 40 + "£</b>" + assets("500") + ")", "net_assets", Decimal(-500), "accepted", "printed_negative")
        self.check("-" + assets("500"), "net_assets", None, "rejected", reason)

        self.check("(2025 - " + staff("4") + ")", "employees", Decimal(4), "accepted")

    def test_hidden_zero(self):
        hidden = "<ix:header><ix:hidden>{}</ix:hidden></ix:header>"
        # Software hides the tag of a printed nil. A count that shows on the page comes first, and money is not trusted.
        for body, field, value, status in ((hidden.format(staff(0)), "employees", 0, "accepted"), (hidden.format(staff(3)), "employees", 3, "accepted"),
                                           (hidden.format(staff(0)) + staff(4), "employees", 4, "accepted"),
                                           (hidden.format(assets(0)), "net_assets", None, "rejected")):
            row, = self.run_panel(body)
            self.assertEqual((row[field], row[field + "_status"]), (value, status))

    def test_weaker_tags(self):
        gross = assets("7").replace("NetAssetsLiabilities", "ComprehensiveIncomeExpense").replace('"c"', '"cd"')
        profit = assets("9").replace("NetAssetsLiabilities", "ProfitLoss").replace('"c"', '"cd"')
        for body, value in ((gross, 7), (gross + profit, 9), (profit + gross, 9)):
            row, = self.run_panel(body)
            self.assertEqual((row["profit"], row["profit_status"]), (value, "accepted"))
        accruals = CONTEXTS_DUE.replace("NAME", "soon").replace("MEMBER", "WithinOneYear") + \
            assets("5", "soon").replace("NetAssetsLiabilities", "AccruedLiabilitiesDeferredIncome")
        self.assertEqual(self.run_panel(accruals)[0]["accruals_deferred_income"], 5)

    def test_unreadable_numbers(self):
        for value, extra in (("1,00", 'format="t:numcommadot"'), ("1.234,5", 'format="t:numdotcomma"'),
                             ("-5", ""), ("1<ix:exclude>2</ix:exclude>", ""), ("5", 'continuedAt="z"')):
            self.check(assets(value, extra=extra), "net_assets", None, "rejected")

    def test_comparative_year(self):
        row, = self.run_panel(assets("7", "p") + assets("9") + staff("3", "pd") + staff("4"))
        self.assertEqual((row["net_assets"], row["employees"]), (9, 4))
        self.assertEqual((row["period_start"], row["period_end"]), (date(2024, 1, 1), date(2024, 12, 31)))
        self.assertEqual(sorted(o["value"] for o in self.observations if o["role"] == "comparative"), [3, 7])
        self.check(assets("7", "p"), "net_assets", None, "missing")

    def test_duplicates(self):
        self.check(assets("5") + assets("5.0"), "net_assets", Decimal(5), "accepted")
        self.assertEqual(len(self.observations), 2)
        self.check(assets("5") + assets("6"), "net_assets", None, "conflicting")

    def test_group_and_company(self):
        self.check(assets("50", "g") + assets("5", "co"), "net_assets", Decimal(5), "accepted", "group_scope")
        self.check(assets("50", "g"), "net_assets", None, "missing", "group_scope")

    def test_units(self):
        self.check(assets("5", unit="EUR"), "net_assets", None, "rejected", "unit_not_gbp")
        self.check(assets("5", unit="gone"), "net_assets", None, "rejected", "unit_not_gbp")
        self.check(staff("5", unit="EUR"), "employees", None, "rejected", "unit_not_pure")
        self.check(staff("5", extra='scale="3"'), "employees", None, "rejected", "scaled_count")

    def test_printed_count(self):
        for given in (dict(unit="GBP"), dict(extra='scale="-2"')):
            self.check(staff("5", **given), "employees", Decimal(5), "accepted", "printed_count")
            for wrong in ("2024", "251", "202"):
                self.check(staff(wrong, **given), "employees", None, "rejected")
            self.check(staff("2.5", **given), "employees", None, "rejected")
            self.check("<ix:header><ix:hidden>" + staff("5", **given) + "</ix:hidden></ix:header>", "employees", None, "rejected")
        self.check(staff("5", unit="GBP", extra='scale="-2"'), "employees", None, "rejected", "unit_not_pure")

    def test_periods(self):
        self.check(staff("5", "sd"), "employees", None, "rejected", "period_mismatch")
        other = text("StartDateForPeriodCoveredByReport", "2024-02-01")
        for dates, reason in ((END, "start_date_unconfirmed"), (START, "end_date_unconfirmed"),
                              (START + END + other, "start_date_unconfirmed"),
                              (START + END + text("UKCompaniesHouseRegisteredNumber", "9"), "company_number_mismatch")):
            self.assertEqual(self.run_panel(assets("5"), dates=dates), [])
            self.assertEqual(self.report["quarantined"], {reason: 1})
            self.assertEqual(self.observations[0]["reason"], "unresolved_filing")

    def test_revised_filing(self):
        row, = self.run_panel(assets("5") + staff("2"), assets("6") + AMENDED)
        self.assertEqual((row["net_assets"], row["amended"], row["employees_status"]), (6, True, "missing"))
        row, = self.run_panel(assets("5"), assets("6"))
        self.assertEqual((row["net_assets_status"], row["amended"]), ("conflicting", False))

    def test_text_company_number(self):
        row, = self.run_panel(assets("5"), company="SC001234")
        self.assertEqual(row["company_number"], "SC001234")


    def test_implausible_counts(self):
        for value, status in (("9999999", "rejected"), ("0.05", "rejected"), ("300,000", "accepted"), ("2.5", "accepted")):
            row, = self.run_panel(staff(value, extra='format="t:numdotdecimal"'))
            self.assertEqual(row["employees_status"], status, value)

    def test_other_fields(self):
        tag = lambda name, value, extra="", context="c": assets(value, context, extra=extra).replace("NetAssetsLiabilities", name)
        due = lambda member, name: CONTEXTS_DUE.replace("MEMBER", member).replace("NAME", name)
        row, = self.run_panel(
            due("WithinOneYear", "w") + due("Non-currentFinancialInstruments", "a")
            + "(" + tag("Creditors", "30", context="w") + ") (" + tag("Creditors", "20", 'sign="-"', "a") + ") "
            + "- " + tag("CurrentAssets", "50") + "(" + tag("ProfitLoss", "3", context="cd") + ")"
            + tag("FixedAssets", "10") + tag("NetCurrentAssetsLiabilities", "20")
            + tag("TotalAssetsLessCurrentLiabilities", "30", 'sign="-"') + tag("Debtors", "4", 'sign="-"'))
        reserves = due("RetainedEarningsAccumulatedLosses", "r")
        kept, = self.run_panel(reserves + "(" + tag("Equity", "7", context="r") + ")" + tag("Equity", "9"))
        self.assertEqual([kept["retained_earnings"], kept["equity"]], [-7, 9])
        # Brackets round a debt are a deduction, whether or not they are tagged as a minus.
        self.assertEqual([row["creditors_within_one_year"], row["creditors_after_one_year"]], [30, 20])
        self.assertEqual([row["current_assets"], row["profit"]], [50, -3])
        self.assertEqual([row["debtors"], row["debtors_status"]], [None, "rejected"])
        tiny, = self.run_panel(tag("NetCurrentAssetsLiabilities", "1") + tag("TotalAssetsLessCurrentLiabilities", "1"))
        self.assertEqual(tiny["total_assets_less_current_liabilities"], 1)
        # 10 + 20 is not -30.
        self.assertEqual([row["total_assets_less_current_liabilities"], row["total_assets_less_current_liabilities_status"]],
                         [None, "contradicted"])


if __name__ == "__main__":
    unittest.main()
