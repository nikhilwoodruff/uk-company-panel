"""Build the local search index from v1.0. The optional name blocks come from browser-39.zip."""
import json
from pathlib import Path
import sys
import duckdb

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "local"


def build(blocks):
    db = duckdb.connect(config={"memory_limit":"4GB","threads":3,"temp_directory":str(DATA/"tmp")})
    for table in ("accounts","companies"):
        db.read_parquet(str(DATA / f"{table}.parquet")).create_view(table)
    fields = db.table("accounts").columns[3:]
    if set(fields)!=set(json.loads((DATA/"manifest.json").read_text())["figures_by_field"]):
        raise ValueError("Manifest and account fields differ")
    if (blocks / "n0.gz").is_file():
        db.execute("""create table names as select json_extract_string(json,'$[1]') company_number,
                      json_extract_string(json,'$[0]') as name from read_json_objects(?,format='array')""",
                   [str(blocks / "n*.gz")])
    else:
        db.execute("create table names(company_number varchar,name varchar)")
    db.execute("""create temp table directory as select company_number,name,registered_town town,
                upper(regexp_replace(strip_accents(name),'[^a-zA-Z0-9]','','g')) sortkey,years_held
                from companies left join names using(company_number)""")
    if db.sql("select count(*) from directory").fetchall()!=db.sql("select count(*) from companies").fetchall():
        raise ValueError("Duplicate company names for an identifier")
    # One presence flag per calendar year, including reported zeroes.
    flags=",".join(f'bool_or({f} is not null) as {f}' for f in fields)
    totals=",".join(f'countif({f})::utinyint as {f}' for f in fields)
    dest=DATA/"directory.partial"
    db.sql(f"""with annual as (select company_number,year(period_end),{flags} from accounts group by 1,2),
           totals as (select company_number,{totals} from annual group by 1)
           select * from directory join totals using(company_number) order by company_number""").write_parquet(
               str(dest),compression="zstd")
    dest.replace(DATA/"directory.parquet")


if __name__=="__main__":
    build(Path(sys.argv[1]) if len(sys.argv)>1 else DATA/"browser")
