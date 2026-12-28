"""Index selected XBRL evidence, inline or plain. No financial inference or network access."""
import argparse
import hashlib
import json
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import pyarrow as pa
import pyarrow.parquet as pq

TAGS = {
    "AverageNumberEmployeesDuringPeriod", "NetAssetsLiabilities", "CurrentAssets",
    "FixedAssets", "TurnoverRevenue", "LoansFromDirectors", "AdvancesCreditsDirectors",
    "AdvancesCreditsMadeInPeriodDirectors", "AdvancesCreditsRepaidInPeriodDirectors",
    "AmountSpecificAdvanceOrCreditDirectors", "AmountSpecificAdvanceOrCreditMadeInPeriodDirectors",
    "AmountSpecificAdvanceOrCreditRepaidInPeriodDirectors",
    "GeneralDescriptionAdvancesCreditsToDirectorsIncludingTermsInterestRates",
}
# Written to identity.parquet, so facts.parquet stays comparable with the baseline.
IDENTITY = {
    "Equity", "NetCurrentAssetsLiabilities", "TotalAssetsLessCurrentLiabilities", "CashBankOnHand", "Debtors",
    "TotalInventories", "PropertyPlantEquipment", "IntangibleAssets", "InvestmentProperty", "InvestmentsFixedAssets",
    "PrepaymentsAccruedIncomeNotExpressedWithinCurrentAssetSubtotal", "CalledUpShareCapitalNotPaidNotExpressedAsCurrentAsset",
    "Creditors", "ProvisionsForLiabilitiesBalanceSheetSubtotal", "AccruedLiabilitiesNotExpressedWithinCreditorsSubtotal",
    "AccruedLiabilitiesDeferredIncome", "TaxationIncludingDeferredTaxationBalanceSheetSubtotal",
    "GrossProfitLoss", "OperatingProfitLoss", "ProfitLossOnOrdinaryActivitiesBeforeTax", "ProfitLoss",
    "StaffCostsEmployeeBenefitsExpense",
    "AccruedLiabilities", "Provisions", "DeferredTaxLiabilities", "CalledUpShareCapitalNotPaid", "CharityFunds", "IncomeEndowments",
    "ProfitLossOnOrdinaryActivitiesAfterTax", "ComprehensiveIncomeExpense",
    "NetIncomeExpenditureBeforeTransfersBetweenFundsOtherRecognisedGainsLosses",
    "UKCompaniesHouseRegisteredNumber", "StartDateForPeriodCoveredByReport",
    "EndDateForPeriodCoveredByReport", "ReportAnAmendedRevisedVersionPreviouslyFiledReportTruefalse",
}
# Names used until about 2015, when most filings were plain XBRL files rather than tagged pages.
LEGACY = {
    "NetAssetsLiabilitiesIncludingPensionAssetLiability", "ShareholderFunds", "CalledUpShareCapital", "ProfitLossAccountReserve",
    "TangibleFixedAssets", "IntangibleFixedAssets", "StocksInventory", "CashBankInHand",
    "CreditorsDueWithinOneYear", "CreditorsDueWithinOneYearTotalCurrentLiabilities",
    "CreditorsDueAfterOneYear", "CreditorsDueAfterOneYearTotalNoncurrentLiabilities", "ProvisionsForLiabilitiesCharges",
    "TurnoverGrossOperatingRevenue", "ProfitLossForPeriod", "CompaniesHouseRegisteredNumber",
}
XBRLI = "{http://www.xbrl.org/2003/instance}"
HIDDEN = ("{http://www.xbrl.org/2013/inlineXBRL}hidden", "{http://www.xbrl.org/2008/inlineXBRL}hidden")
SELECTED = TAGS | IDENTITY | LEGACY
SCHEMA = pa.schema([(key, pa.string()) for key in (
    "member company_number period_end ordinal tag context_id instant start end "
    "dimensions unit raw format scale sign decimals nil continued_at before nested hidden"
).split()])


def evidence(member, content):
    match = re.fullmatch(r"Prod\d+_\d+_([A-Z0-9]{8})_(\d{8})(?:_.*)?\.(html|xml)", member, re.I)
    if not match:
        raise ValueError("unsupported_member")
    root = ET.fromstring(content)
    contexts = {e.get("id"): e for e in root.iter(XBRLI + "context")}
    units = {e.get("id"): e for e in root.iter(XBRLI + "unit")}
    hidden = {e for name in HIDDEN for h in root.iter(name) for e in h.iter()}
    found = []
    plain = match[3].lower() == "xml"
    for i, e in enumerate(root.iter()):
        if plain:
            tag = e.tag.split("}")[-1] if e.get("contextRef") else None
        else:
            tag = e.get("name") if e.tag.endswith(("}nonFraction", "}nonNumeric")) else None
        if not tag or tag.split(":")[-1] not in SELECTED:
            continue
        ref = e.get("contextRef")
        ctx = contexts.get(ref)
        if ctx is None:
            raise ValueError("missing_context")
        dims = [ET.tostring(d, encoding="unicode") for d in ctx.iter()
                if d.tag.endswith(("}segment", "}scenario"))]
        unit = units.get(e.get("unitRef"))
        found.append((e, dict(member=member, company_number=match[1], period_end=match[2],
                   ordinal=str(i), tag=tag, context_id=ref,
                   instant=ctx.findtext(f".//{XBRLI}instant"), start=ctx.findtext(f".//{XBRLI}startDate"),
                   end=ctx.findtext(f".//{XBRLI}endDate"), dimensions="".join(dims) or None,
                   unit=ET.tostring(unit, encoding="unicode") if unit is not None else None,
                   raw="".join(e.itertext()), format=e.get("format"), scale=e.get("scale"),
                   sign=e.get("sign"), decimals=e.get("decimals"),
                   nil=e.get("{http://www.w3.org/2001/XMLSchema-instance}nil"),
                   continued_at=e.get("continuedAt"),
                   nested=" ".join(c.tag.split("}")[-1] for c in e.iter() if c is not e) or None,
                   hidden="true" if e in hidden else None)))
    if plain:  # nothing is printed before a figure
        yield from (row | {"before": ""} for _, row in found)
        return
    # Mark each fact with NUL, which XML forbids, to read the text rendered just before it.
    for e, _ in found:
        e.text = "\0" + (e.text or "")
    for (_, row), before in zip(found, "".join(root.itertext()).split("\0")):
        yield row | {"before": " ".join(before[-200:].split())[-8:]}


def flush(writer, batch):
    writer.write_table(pa.Table.from_pylist(batch, schema=SCHEMA))
    batch.clear()


def build(source, out):
    started = time.perf_counter()
    out.mkdir(parents=True, exist_ok=False)
    with source.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    coverage, companies, rows, identity = Counter(), set(), [], []
    total = parsed = count = 0
    seen = set()
    with ZipFile(source) as archive, (out / "members.jsonl").open("w") as log, \
            pq.ParquetWriter(out / "facts.parquet", SCHEMA, compression="zstd") as writer, \
            pq.ParquetWriter(out / "identity.parquet", SCHEMA, compression="zstd") as identity_writer:
        for item in archive.infolist():
            if item.is_dir():
                continue
            total += 1
            content = archive.read(item)
            try:
                if item.filename in seen:
                    raise ValueError("duplicate_member")
                seen.add(item.filename)
                found = list(evidence(item.filename, content))
            except (ET.ParseError, ValueError) as exc:
                status = "invalid_xml" if isinstance(exc, ET.ParseError) else str(exc)
            else:
                facts = [f for f in found if f["tag"].split(":")[-1] in TAGS]
                identity.extend(f for f in found if f["tag"].split(":")[-1] not in TAGS)
                status = "ok" if facts else "no_selected_facts"
                parsed += 1
                coverage.update({f["tag"].split(":")[-1] for f in facts})
                companies.update(f["company_number"] for f in facts)
                rows.extend(facts)
                count += len(facts)
                if len(rows) + len(identity) >= 16384:
                    flush(writer, rows)
                    flush(identity_writer, identity)
            print(json.dumps([item.filename, status, hashlib.sha256(content).hexdigest()]), file=log)
        flush(writer, rows)
        flush(identity_writer, identity)
    result = dict(source=source.name, sha256=digest, members=total, parsed=parsed,
                  companies_with_facts=len(companies), facts=count, filings_by_tag=coverage,
                  seconds=round(time.perf_counter() - started, 3))
    (out / "summary.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = build(args.archive, args.output)
    print(json.dumps(report, indent=2))
    if not report["facts"] or report["members"] != report["parsed"]:
        raise SystemExit(1)
