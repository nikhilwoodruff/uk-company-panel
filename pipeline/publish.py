"""Materialise the wider snapshot and verify that every previous value is unchanged."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

import duckdb

FIELDS = {
    "shareholder_funds":"Shareholders’ funds (equity), which can be negative.",
    "other_operating_income":"Other operating income.",
    "cost_of_sales":"Cost of sales, positive deduction.",
    "administrative_expenses":"Administrative expenses, positive deduction.",
    "raw_materials_consumables":"Raw materials and consumables used, positive deduction.",
    "depreciation_and_writeoffs":"Combined depreciation and write-offs, including amortisation and impairment where reported.",
    "other_operating_charges":"Other operating charges in format 2 accounts, positive deduction.",
    "tax_on_profit":"Accounting tax expense on ordinary profit, negative for a credit. Not cash paid or CT liability."
}


def digest(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def build(base,work,out):
    meta=json.loads((base/"manifest.json").read_text())
    out.mkdir(exist_ok=False,parents=True)
    for name,sha in meta["sha256"].items():
        if digest(base/name)!=sha:
            raise ValueError(name)
        if name not in ["README.md","accounts.parquet","figures.parquet"]:
            shutil.copyfile(base/name,out/name)
    db=duckdb.connect(config={"threads":1,"memory_limit":"4GB","temp_directory":str(work/"tmp")})
    for view,path in [("a",base/"accounts.parquet"),("f",base/"figures.parquet"),("extra",work/"additions.parquet")]:
        db.read_parquet(str(path)).create_view(view)
    db.execute("create temp table wide as pivot extra on field in ("+
               ",".join(repr(f) for f in FIELDS)+") using first(value) group by company_number,period_end")
    for name,query in [
        ("accounts","select a.*,w.* exclude(company_number,period_end) from a left join wide w using(company_number,period_end)"),
        ("figures","from f union all by name from extra")]:
        path=out/(name+".parquet")
        db.sql(query).write_parquet(str(path),compression="zstd",row_group_size=100000)
        db.read_parquet(str(path)).create_view(name)
        print(name,flush=True)
    totals=dict(db.sql("select field,count(*) from figures group by 1").fetchall())
    old=meta["figures_by_field"]
    assert set(totals)==set(old)|set(FIELDS) and all(totals[k]==v for k,v in old.items())
    assert db.sql("select count(*),"+",".join(f"count({f})" for f in totals)+" from accounts").fetchall()[0]==(meta["accounts"],*totals.values())
    assert not db.sql("""select 1 from extra where value is null or source_archive is null
                          or source_document is null or source_document='' limit 1""").fetchall()
    meta.update(version="1.0",prerelease=True,figures=sum(totals.values()),figures_by_field=totals,
        additional_fields=FIELDS,original_31_sha256=meta["sha256"],
        basis=dict(db.sql("select basis,count(*) from figures group by 1").fetchall()))
    db.sql("""select field,count(*) figures,countif(basis='as_filed') current_period,
            countif(basis='next_filing') comparative,count(distinct source_archive) archives_with_values
            from extra group by 1 order by 1""").write_csv(str(out/"additional.csv"),header=True)
    meta["sha256"]={p.name:digest(p) for p in out.iterdir() if p.is_file()}
    (out/"manifest.json").write_text(json.dumps(meta,indent=2)+"\n")
    print(meta["figures"],flush=True)
    db.close()


if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
