"""Collect previously unindexed income statement tags from verified bulk archives."""
import hashlib
import json
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from zipfile import ZipFile

import pyarrow as pa
import pyarrow.parquet as pq

import extract
import panel

TAGS = {
    "OtherOperatingIncome": "other_operating_income",
    "OtherOperatingIncomeFormat2": "other_operating_income",
    "CostSales": "cost_of_sales",
    "AdministrativeExpenses": "administrative_expenses",
    "RawMaterialsConsumables": "raw_materials_consumables",
    "RawMaterialsConsumablesUsed": "raw_materials_consumables",
    "DepreciationOtherAmountsWrittenOffTangibleIntangibleFixedAssets": "depreciation_and_writeoffs",
    "DepreciationAmortisationImpairmentExpense": "depreciation_and_writeoffs",
    "OtherOperatingChargesFormat2": "other_operating_charges",
    "OtherOperatingExpensesFormat2": "other_operating_charges",
    "TaxOnProfitOrLossOnOrdinaryActivities": "tax_on_profit",
    "TaxTaxCreditOnProfitOrLossOnOrdinaryActivities": "tax_on_profit",
}
CUES = tuple(t.encode() for t in TAGS if t not in ("OtherOperatingIncomeFormat2","RawMaterialsConsumablesUsed"))
SCHEMA = pa.schema([(k, pa.string()) for k in "member field start end amount reason tag".split()])


def read(name, raw):
    if not any(token in raw for token in CUES):
        return []
    rows = []
    for f in extract.evidence(name,raw):
        tag = panel.local(f["tag"])
        if tag not in TAGS:
            continue
        v,reason = panel.number(f)
        if panel.measures(f)!=["iso4217:GBP"]:
            reason="unit"
        elif panel.scope_of(f["dimensions"])!="company" or (not f["dimensions"] and b"Consolidated" in raw and b"GroupCompanyDataDimension" in raw):
            reason="scope"
        elif not f["start"] or not f["end"] or f["instant"]:
            reason="period"
        elif v is not None and abs(v)>=10**16:
            reason="range"
        rows.append(dict(member=name,field=TAGS[tag],start=f["start"],end=f["end"],
                         amount=str(v) if v is not None else None,reason=reason,tag=tag))
    return rows


def scan(job):
    source, sha, dest = job
    with source.open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!=sha:
            raise ValueError(source)
    extract.SELECTED = set(TAGS)
    rows=[]
    errors=0
    with ZipFile(source) as z:
        freq=Counter(z.namelist())
        for m in z.infolist():
            if freq[m.filename]!=1:
                continue
            try:
                rows.extend(read(m.filename,z.read(m)))
            except (extract.ET.ParseError,ValueError):
                errors+=1
    tmp=dest.with_suffix(".partial")
    pq.write_table(pa.Table.from_pylist(rows,schema=SCHEMA),tmp,compression="zstd")
    tmp.rename(dest)
    return source.name,len(rows),errors


if __name__=="__main__":
    data,work=map(Path,sys.argv[1:])
    out=work/"tags"
    out.mkdir(exist_ok=True,parents=True)
    sources=json.loads((data/"panel/history.json").read_text())["sources"]
    jobs=[(data/"archives"/name,sha,out/(sha+".parquet")) for sha,name in sources.items()]
    jobs=[j for j in jobs if j[0].is_file() and not j[2].exists()]
    jobs.sort(key=lambda j:-j[0].stat().st_size)
    with Pool(6) as pool:
        for i,result in enumerate(pool.imap_unordered(scan,jobs),1):
            print(i,*result,flush=True)
