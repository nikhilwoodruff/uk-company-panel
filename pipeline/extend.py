"""Add eight tagged company measures to the 31-field snapshot without modifying it."""
import json
import sys
from pathlib import Path

import duckdb


def build(data, base, work):
    db = duckdb.connect(config={"threads":3,"memory_limit":"5GB","temp_directory":str(work/"tmp")})
    sources = json.loads((data/"panel/history.json").read_text())["sources"]
    db.execute("create table sources as select unnest(?) source_sha256,unnest(?) archive",
               [list(sources),list(sources.values())])
    for name, file in (("accounts",base/"accounts.parquet"),("review",base/"review.parquet"),
                       ("filings",data/"days_v1/*/filings.parquet"),("historical",data/"panel/figures.parquet")):
        db.read_parquet(str(file)).create_view(name)
    db.read_parquet(str(work/"tags/*.parquet"),filename=True).create_view("raw")
    db.execute(Path(__file__).with_suffix(".sql").read_text())
    print(db.sql("""select field,count(*),count(implied),countif(abs(value-implied)<=1),
                 countif(abs(value+implied)<=1 and value<>0) from checks group by 1""").fetchall(), flush=True)
    print(db.sql("select field,count(*),countif(value<0) from additions group by 1").fetchall(),flush=True)
    if db.sql("""select 1 from additions group by company_number,period_end,field
              having count(*)<>1 limit 1""").fetchall():
        raise ValueError("nonunique key")
    db.sql("from additions order by company_number,period_end,field").write_parquet(
        str(work/"additions.parquet"),compression="zstd")
    db.close()


if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
