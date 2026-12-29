"""Read-only account explorer. Run prepare.py once before starting the API."""
import csv
import io
import json
from pathlib import Path

import duckdb
from fastapi import FastAPI, HTTPException, Query, Response

DATA = Path(__file__).resolve().parents[1] / "local"
app = FastAPI(title="UK company accounts", version="1.0")
meta = json.loads((DATA/"manifest.json").read_text())
db = duckdb.connect(config={"threads": 3, "memory_limit": "2GB"})
for table in ("directory", "accounts", "figures"):
    db.read_parquet(str(DATA/f"{table}.parquet")).create_view(table)
fields = db.table("accounts").columns[3:]


@app.get("/api/summary")
def summary():
    return dict(companies=meta["companies"], periods=meta["accounts"], figures=meta["figures"],
                fields=fields, definitions=meta["additional_fields"], years=meta["companies_by_year"])


def records(query, args):
    with db.cursor() as cur:
        cur.execute(query, args)
        keys = [col[0] for col in cur.description]
        return [dict(zip(keys, row)) for row in cur.fetchall()]


@app.get("/api/search")
def search(q: str=Query("",max_length=120), field: str="", minimum: int=Query(1,ge=1,le=17),
           page: int=Query(1,ge=1,le=200000), shuffle: bool=False):
    if field and field not in fields:
        raise HTTPException(422,"Unknown measure")
    column=field or "years_held"
    clean=q.strip().upper()
    if not clean:
        where,args="true",[]
    elif len(clean)==8 and clean.isascii() and clean[-6:].isdigit() and clean.isalnum():
        where,args="company_number=?",[clean]
    else:
        where,args="starts_with(sortkey,regexp_replace(strip_accents(?),'[^A-Z0-9]','','g'))",[clean]
    predicate=f"{column}>=? and {where}"
    total=records(f"select count(*) n from directory where {predicate}",[minimum,*args])[0]["n"]
    if shuffle:
        rows=records(f"""select company_number,name,town,{column} as matches from directory
                         where {predicate} order by name is null, random() limit 12""",[minimum,*args])
        return dict(total=total,rows=rows)
    rows=records(f"""select company_number,name,town,years_held,{column} as matches
                  from directory where {predicate} order by company_number limit 25 offset ?""",
                 [minimum,*args,(page-1)*25])
    return dict(total=total,rows=rows)


@app.get("/api/company/{number}")
def company(number: str):
    rows=records("select * from accounts where company_number=? order by period_end desc",[number])
    if not rows:
        raise HTTPException(404,"Company not in panel")
    info=records("select name,town from directory where company_number=?",[number])[0]
    return dict(**info,periods=rows)


@app.get("/api/company/{number}/csv")
def download(number:str):
    rows=company(number)["periods"]
    output=io.StringIO()
    writer=csv.DictWriter(output,fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return Response(output.getvalue(),media_type="text/csv",
                    headers={"Content-Disposition":f'attachment; filename="{number}.csv"'})


@app.get("/api/company/{number}/sources")
def sources(number:str):
    return records("""select period_end,field,basis,source_archive,source_document from figures
                      where company_number=? order by period_end desc,field""",[number])
