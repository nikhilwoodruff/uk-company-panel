"""Validate selected evidence into observations and company-period accounts.

Three known faults of filing software are read as printed, and marked in `reason`. Nothing else is repaired."""
import argparse
import json
import re
import time
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

AS_PRINTED = {"printed_negative", "printed_count", "printed_deduction"}
# Tag: (metric, kind). A balance or a flow may be negative. An asset, debt, income or count may not.
FIELDS = {
    "NetAssetsLiabilities": ("net_assets", "balance"),
    "AverageNumberEmployeesDuringPeriod": ("employees", "count"),
    "Equity": ("equity", "balance"),
    "FixedAssets": ("fixed_assets", "asset"),
    "IntangibleAssets": ("intangible_assets", "asset"),
    "PropertyPlantEquipment": ("property_plant_equipment", "asset"),
    "InvestmentProperty": ("investment_property", "asset"),
    "InvestmentsFixedAssets": ("investments", "asset"),
    "CurrentAssets": ("current_assets", "asset"),
    "TotalInventories": ("stock", "asset"),
    "Debtors": ("debtors", "asset"),
    "CashBankOnHand": ("cash", "asset"),
    "PrepaymentsAccruedIncomeNotExpressedWithinCurrentAssetSubtotal": ("separate_prepayments", "asset"),
    "CalledUpShareCapitalNotPaidNotExpressedAsCurrentAsset": ("unpaid_share_capital", "asset"),
    "Creditors": ("creditors", "debt"),
    "NetCurrentAssetsLiabilities": ("net_current_assets", "balance"),
    "TotalAssetsLessCurrentLiabilities": ("total_assets_less_current_liabilities", "balance"),
    "ProvisionsForLiabilitiesBalanceSheetSubtotal": ("provisions", "debt"),
    "AccruedLiabilitiesNotExpressedWithinCreditorsSubtotal": ("separate_accruals", "debt"),
    "AccruedLiabilitiesDeferredIncome": ("accruals_deferred_income", "debt"),
    "TaxationIncludingDeferredTaxationBalanceSheetSubtotal": ("deferred_tax", "debt"),
    "TurnoverRevenue": ("turnover", "income"),
    "GrossProfitLoss": ("gross_profit", "flow"),
    "OperatingProfitLoss": ("operating_profit", "flow"),
    "ProfitLossOnOrdinaryActivitiesBeforeTax": ("profit_before_tax", "flow"),
    "ProfitLoss": ("profit", "flow"),
    "StaffCostsEmployeeBenefitsExpense": ("staff_costs", "debt"),
}
# The same figures under the names used until about 2015.
LEGACY = {
    "NetAssetsLiabilitiesIncludingPensionAssetLiability": "net_assets", "ShareholderFunds": "equity",
    "CalledUpShareCapital": "share_capital", "ProfitLossAccountReserve": "retained_earnings",
    "TangibleFixedAssets": "property_plant_equipment", "IntangibleFixedAssets": "intangible_assets",
    "StocksInventory": "stock", "CashBankInHand": "cash", "ProvisionsForLiabilitiesCharges": "provisions",
    "CreditorsDueWithinOneYear": "creditors_within_one_year",
    "CreditorsDueWithinOneYearTotalCurrentLiabilities": "creditors_within_one_year",
    "CreditorsDueAfterOneYear": "creditors_after_one_year",
    "CreditorsDueAfterOneYearTotalNoncurrentLiabilities": "creditors_after_one_year",
    "TurnoverGrossOperatingRevenue": "turnover", "ProfitLossForPeriod": "profit",
}
# Tags used for a field only where its own tag is absent: (name in observations, kind). STAND_INS gives the order.
WEAKER = {
    "AccruedLiabilities": ("accrued_liabilities", "debt"),
    "Provisions": ("provisions_note", "debt"),
    "DeferredTaxLiabilities": ("deferred_tax_note", "debt"),
    "CalledUpShareCapitalNotPaid": ("share_capital_not_paid", "asset"),
    "CharityFunds": ("charity_funds", "balance"),
    "IncomeEndowments": ("charity_income", "income"),
    "ProfitLossOnOrdinaryActivitiesAfterTax": ("profit_after_tax", "flow"),
    "NetIncomeExpenditureBeforeTransfersBetweenFundsOtherRecognisedGainsLosses": ("charity_net_income", "flow"),
    "ComprehensiveIncomeExpense": ("comprehensive_income", "flow"),
}
STAND_INS = {
    "net_assets": ["charity_funds"], "employees": ["hidden_zero_employees"], "accruals_deferred_income": ["accrued_liabilities"],
    "deferred_tax": ["deferred_tax_provision", "deferred_tax_note"], "provisions": ["deferred_tax"],
    "unpaid_share_capital": ["share_capital_not_paid"], "turnover": ["charity_income"],
    "profit": ["profit_after_tax", "charity_net_income", "comprehensive_income"], "profit_in_reserves": ["comprehensive_in_reserves", "profit"],
}
METRIC = {tag: metric for tag, (metric, _) in (FIELDS | WEAKER).items()} | LEGACY
# Creditors and debtors are split by when they fall due, which filers mark in either of two dimensions.
DUE = {"WithinOneYear": "_within_one_year", "CurrentFinancialInstruments": "_within_one_year",
       "AfterOneYear": "_after_one_year", "Non-currentFinancialInstruments": "_after_one_year"}
SPLIT = {"creditors": "debt", "debtors": "asset"}
# Figures that filers tag as one class of equity.
CLASSES = {("equity", "RetainedEarningsAccumulatedLosses"): "retained_earnings", ("equity", "ShareCapital"): "share_capital",
           ("profit", "RetainedEarningsAccumulatedLosses"): "profit_in_reserves",
           ("comprehensive_income", "RetainedEarningsAccumulatedLosses"): "comprehensive_in_reserves",
           ("provisions_note", "DeferredTaxation"): "deferred_tax_provision"} | {
    (metric, due): metric for metric in ("accruals_deferred_income", "accrued_liabilities", "share_capital_not_paid")
    for due in ("WithinOneYear", "CurrentFinancialInstruments")}
KINDS = dict(FIELDS.values()) | {"retained_earnings": "balance", "share_capital": "asset", "profit_in_reserves": "flow"} | {m + due: kind for m, kind in SPLIT.items() for due in DUE.values()}
METRICS = list(KINDS)
KINDS |= dict(WEAKER.values()) | {"comprehensive_in_reserves": "flow", "deferred_tax_provision": "debt", "hidden_zero_employees": "count"}
DATED = {"count", "flow", "income"}  # cover a period. The rest are at a date.
PLAIN = re.compile(r"\d+(\.\d+)?")
COMMAS = re.compile(r"(\d+|\d{1,3}(,\d{3})+)(\.\d+)?")
NUMBERS = {None: PLAIN, "numdotdecimal": COMMAS, "numcommadot": COMMAS}
DASHES = {"numdash", "zerodash"}
DATES = {None: ["%Y-%m-%d"], "datelonguk": ["%d %B %Y"], "datedaymonthyearen": ["%d %B %Y"],
         "datedaymonthyear": ["%d/%m/%Y", "%d/%m/%y"], "dateslasheu": ["%d/%m/%Y"],
         "dateslashus": ["%m/%d/%Y"]}
MONEY, TEXT, DAY = pa.decimal128(38, 6), pa.string(), pa.date32()
OBSERVATIONS = pa.schema([
    ("observation_id", TEXT), ("member", TEXT), ("company_number", TEXT), ("metric", TEXT),
    ("value", MONEY), ("unit", TEXT), ("period_start", DAY), ("period_end", DAY),
    ("scope", TEXT), ("role", TEXT), ("status", TEXT), ("reason", TEXT)])
FILINGS = pa.schema([
    ("source_sha256", TEXT), ("member", TEXT), ("document_sha256", TEXT), ("published", DAY), ("company_number", TEXT),
    ("period_start", DAY), ("period_end", DAY), ("amended", pa.bool_()), ("reason", TEXT)])
ACCOUNTS = pa.schema([
    ("company_number", TEXT), ("period_start", DAY), ("period_end", DAY), ("scope", TEXT), ("amended", pa.bool_())]
    + [(m + suffix, kind) for m in METRICS
       for suffix, kind in (("", MONEY), ("_status", TEXT), ("_observation_id", TEXT))])


def local(name):
    return name and name.split(":")[-1]


def measures(fact):
    return re.findall(r"measure>\s*([^<\s]+)\s*</", fact["unit"] or "")


def parse_date(fact):
    raw = re.sub(r"[.\-/]", "/", fact["raw"].strip()) if local(fact["format"]) == "datedaymonthyear" \
        else " ".join(fact["raw"].split())
    for pattern in DATES.get(local(fact["format"]), []):
        try:
            return datetime.strptime(raw, pattern).date()
        except ValueError:
            pass
    return None


def interval(period_end, company, facts):
    """Return (start, end, amended), or raise ValueError with the quarantine reason."""
    seen = defaultdict(set)
    for f in facts:
        if not f["dimensions"]:
            tag = local(f["tag"])
            if tag == "CompaniesHouseRegisteredNumber" and f["start"] and f["end"]:
                # Plain XBRL files have no period tags, but state the company number for the whole period.
                seen["StartDateForPeriodCoveredByReport"].add(date.fromisoformat(f["start"].strip()))
                seen["EndDateForPeriodCoveredByReport"].add(date.fromisoformat(f["end"].strip()))
            seen[tag].add(parse_date(f) if "Date" in tag else f["raw"].strip())
    numbers = {n.upper().zfill(8) for n in seen["UKCompaniesHouseRegisteredNumber"] | seen["CompaniesHouseRegisteredNumber"]}
    if numbers - {company}:
        raise ValueError("company_number_mismatch")
    if seen["EndDateForPeriodCoveredByReport"] != {period_end}:
        raise ValueError("end_date_unconfirmed")
    starts = seen["StartDateForPeriodCoveredByReport"]
    if len(starts) != 1 or None in starts or min(starts) > period_end:
        raise ValueError("start_date_unconfirmed")
    flags = {v.lower() for v in seen["ReportAnAmendedRevisedVersionPreviouslyFiledReportTruefalse"]}
    if len(flags) > 1:
        raise ValueError("amendment_flag_conflict")
    return min(starts), period_end, bool(flags - {"false"})


def number(fact):
    """Return (value, reason). The value of a rejected number is kept only when it decoded."""
    if fact["nil"] in ("true", "1"):
        return None, "nil"
    if fact["nested"] or fact["continued_at"]:
        return None, "nested_or_continued"
    raw, form = fact["raw"].strip(), local(fact["format"])
    if raw.startswith("-") and not form and fact["member"].lower().endswith(".xml"):
        fact = fact | {"sign": "-"}  # only tagged pages keep the sign apart from the digits
        raw = raw[1:]
    if form in DASHES and raw in ("-", "–", "—"):
        value = Decimal(0)
    elif form in NUMBERS and NUMBERS[form].fullmatch(raw):
        value = Decimal(raw.replace(",", ""))
    else:
        return None, "unrecognised_number"
    if fact["sign"] not in (None, "-") or not re.fullmatch(r"-?\d", fact["scale"] or "0"):
        return None, "unrecognised_number"
    value = value.scaleb(int(fact["scale"] or 0)) * (-1 if fact["sign"] else 1)
    if value.as_tuple().exponent < -6 or value.adjusted() > 30:
        return None, "out_of_range"
    return value, "hidden_zero" if value == 0 and fact["hidden"] else None


def unsigned_negative(value, fact, marks=r"(\-–−"):
    return bool(value and not fact["sign"] and re.search(rf"[{marks}]\s*£?$", fact["before"]))


def decode(fact, metric):
    value, reason = number(fact)
    if reason:
        return value, reason
    unit = measures(fact)
    kind = KINDS[metric]
    if kind != "count":
        if unit != ["iso4217:GBP"]:
            return value, "unit_not_gbp"
        if kind == "debt":
            # Deductions are printed in brackets. Some software tags the brackets as a minus.
            if value < 0:
                return (-value, "printed_deduction") if re.search(r"\(\s*£?$", fact["before"]) else (value, "negative_debt")
            return value, None
        if kind in ("asset", "income") and value < 0:
            return value, "negative_" + kind
        if kind in ("asset", "income"):
            # A dash here is a nil in the next column, as the figure cannot be negative.
            return value, "bracketed_" + kind if unsigned_negative(value, fact, marks="(") else None
        # Some software tags a printed (1,234) without its sign. A dash may only be a nil in the next column.
        if unsigned_negative(value, fact, marks="("):
            return -value, "printed_negative"
        # In a statement of changes in equity the dash is the nil under share capital.
        return value, "rendered_negative_without_sign" if unsigned_negative(value, fact) and not metric.endswith("_in_reserves") else None
    if value < 0:
        return value, "negative_count"
    scale, pure = int(fact["scale"] or 0), unit in (["xbrli:pure"], ["pure"])
    if pure and not scale:
        # One filing declares 9,999,999 staff. The largest UK employers have a few hundred thousand.
        return value, "implausible_count" if value > 500_000 or 0 < value < 1 else None
    # Some software tags a printed 5 as 0.05 or as £5. Take the digits, but refuse
    # large ones, often years or wages, and 202, a year cut short.
    printed = value.scaleb(-scale)
    if not fact["hidden"] and printed == int(printed) and printed <= 250 and printed != 202 \
            and (pure and scale == -2 or unit == ["iso4217:GBP"] and not scale):
        return printed, "printed_count"
    return value, "scaled_count" if pure else "unit_not_pure"


def members_of(dimensions):
    return re.findall(r'dimension="[^"]*?([^":]+)"[^>]*>\s*(?:[^<:]*:)?([^<\s]+)', dimensions or "")


def place(fact):
    """Return (metric, scope)."""
    metric, dimensions = METRIC[local(fact["tag"])], fact["dimensions"]
    if dimensions and "typedMember" not in dimensions:
        members = members_of(dimensions)
        rest = {m for d, m in members if d != "GroupCompanyDataDimension"}
        split = {metric + DUE[m] if metric in SPLIT and m in DUE else CLASSES.get((metric, m)) for m in rest}
        if len(split) == 1 and None not in split:
            group = [m for d, m in members if d == "GroupCompanyDataDimension"]
            return split.pop(), {(): "company", ("Company",): "company", ("Consolidated",): "group"}.get(tuple(group), "other")
    return metric, scope_of(dimensions)


def scope_of(dimensions):
    if not dimensions:
        return "company"
    members = members_of(dimensions)
    return {"Company": "company", "Consolidated": "group"}.get(members[0][1], "other") \
        if len(members) == 1 and members[0][0] == "GroupCompanyDataDimension" and "typedMember" not in dimensions \
        else "other"


def blocked(reason):
    return None if reason in AS_PRINTED else reason


def observe(fact, period, source):
    metric, scope = place(fact)
    value, reason = decode(fact, metric)
    if metric == "employees" and reason == "hidden_zero":  # software that tags a printed nil out of sight
        metric, reason = "hidden_zero_employees", None
    dated = KINDS[metric] in DATED or metric == "staff_costs"
    end = date.fromisoformat((fact["instant"] or fact["end"]).strip())
    begin = date.fromisoformat(fact["start"].strip()) if fact["start"] else None
    role = "current" if fact["period_end"] == end.strftime("%Y%m%d") else "comparative"
    if scope != "company":
        reason = blocked(reason) or scope + "_scope"
    elif period is None:
        reason = blocked(reason) or "unresolved_filing"
    elif bool(fact["instant"]) == dated:
        reason = blocked(reason) or "period_type"
    elif role == "comparative" and end >= period[0]:
        reason = blocked(reason) or "period_mismatch"
    elif role == "current" and begin not in (None, period[0]):
        reason = blocked(reason) or "period_mismatch"
    if not dated and role == "current" and period:
        begin = period[0]
    return dict(observation_id=f'{source}/{fact["member"]}#{fact["ordinal"]}', member=fact["member"],
                company_number=fact["company_number"], metric=metric, value=value,
                unit=" ".join(measures(fact)),
                period_start=begin, period_end=end, scope=scope, role=role,
                status="rejected" if blocked(reason) else "accepted", reason=reason)


def choose(candidates):
    """Return (value, status, observation ID) for one metric of one company-period."""
    good = [o for o in candidates if o["status"] == "accepted"]
    if len({o["value"] for o in good}) > 1:
        return None, "conflicting", None
    if good:
        return good[0]["value"], "accepted", good[0]["observation_id"]
    return None, "rejected" if candidates else "missing", None


def select(filings, observations):
    """Return one accounts row per company-period from resolved filings and their observations."""
    current = defaultdict(list)
    for o in observations:
        if o["role"] == "current" and o["scope"] == "company":
            source, _, rest = o["observation_id"].partition("/")
            current[source, o["member"], o["metric"]].append((int(rest.rpartition("#")[2]), o))
    unique = {}
    # Earliest publication first, so a replayed document keeps its first availability.
    for f in sorted(filings, key=lambda f: (f["published"] or date.max, f["source_sha256"], f["member"])):
        unique.setdefault((f["company_number"], f["period_start"], f["period_end"], f["document_sha256"]), f)
    groups = defaultdict(list)
    for key, f in unique.items():
        groups[key[:3]].append(f)
    accounts = []
    for (company, start, end), group in sorted(groups.items()):
        # The latest explicit amendment supersedes everything, even where its own figure is unusable.
        amendments = [f for f in group if f["amended"]]
        eligible = [f for f in amendments if f["published"] == amendments[-1]["published"]] or group
        row = dict(company_number=company, period_start=start, period_end=end, scope="company", amended=bool(amendments))
        for metric in METRICS:
            for name in (metric, *STAND_INS.get(metric, ())):
                result = choose([o for f in eligible for _, o in sorted(current[f["source_sha256"], f["member"], name], key=lambda pair: pair[0])])
                if name == metric or result[1] == "accepted":
                    row[metric], row[metric + "_status"], row[metric + "_observation_id"] = result
                if row[metric + "_status"] != "missing":
                    break
        # A few filers tag this total with a minus that the page does not print. The sum gives it away.
        total = row["total_assets_less_current_liabilities"]
        if total and abs(total) > 2 and row["net_current_assets"] is not None and abs(
                (row["fixed_assets"] or 0) + row["net_current_assets"] + (row["unpaid_share_capital"] or 0) + total) <= 2:
            row.update(total_assets_less_current_liabilities=None, total_assets_less_current_liabilities_status="contradicted",
                       total_assets_less_current_liabilities_observation_id=None)
        accounts.append(row)
    return accounts


def publication(archive):
    """The date an archive was certainly public. Any unknown name leaves availability unknown."""
    if m := re.fullmatch(r"Accounts_Bulk_Data-(\d{4}-\d\d-\d\d)\.zip", archive):
        return date.fromisoformat(m[1])
    if m := re.fullmatch(r"Accounts_Monthly_Data-([A-Z][a-z]+)(\d{4})\.zip", archive):
        # A month's file appears within the first days of the next month.
        month = datetime.strptime(m[1] + m[2], "%B%Y")
        return date(month.year + month.month // 12, month.month % 12 + 1, 8)
    return None


def write(rows, schema, path):
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path, compression="zstd")


def build(out):
    started = time.perf_counter()
    summary = json.loads((out / "summary.json").read_text())
    source = summary["sha256"]
    published = publication(summary["source"])
    identity = defaultdict(list)
    for f in pq.read_table(out / "identity.parquet").to_pylist():
        identity[f["member"]].append(f)
    filings, periods = [], {}
    for line in (out / "members.jsonl").read_text().splitlines():
        member, status, digest = json.loads(line)
        filing = dict(source_sha256=source, member=member, document_sha256=digest, published=published)
        if status in ("ok", "no_selected_facts"):
            company, end = member.split("_")[2:4]
            company, end = company.upper(), datetime.strptime(end[:8], "%Y%m%d").date()
            filing.update(company_number=company, period_end=end)
            try:
                start, _, amended = periods[member] = interval(end, company, identity[member])
                filing.update(period_start=start, amended=amended)
            except ValueError as exc:
                filing["reason"] = str(exc)
        else:
            filing["reason"] = status
        filings.append(filing)

    observations = []
    for name in ("facts", "identity"):
        for batch in pq.ParquetFile(out / f"{name}.parquet").iter_batches():
            for fact in batch.to_pylist():
                # Asset classes, share classes and the like are not company figures.
                if local(fact["tag"]) in METRIC and (name == "facts" or place(fact)[1] != "other"):
                    observations.append(observe(fact, periods.get(fact["member"]), source))
    accounts = select([f for f in filings if "reason" not in f], observations)
    write(filings, FILINGS, out / "filings.parquet")
    write(observations, OBSERVATIONS, out / "observations.parquet")
    write(accounts, ACCOUNTS, out / "accounts.parquet")
    report = dict(
        company_periods=len(accounts), quarantined=Counter(f["reason"] for f in filings if "reason" in f),
        accounts={m: Counter(a[m + "_status"] for a in accounts) for m in METRICS},
        observations={m: Counter(f'{o["role"]} {o["reason"] or "accepted"}' for o in observations if o["metric"] == m)
                      for m in METRICS},
        seconds=round(time.perf_counter() - started, 3))
    (out / "panel.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="output directory of extract.py")
    report = build(parser.parse_args().directory)
    print(json.dumps(report, indent=2))
