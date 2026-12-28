"""Build small, independently downloadable blocks for the static browser."""
import gzip
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import duckdb
import pyarrow as pa
import pyarrow.csv as csv


def build(panel, register, output):
    db = duckdb.connect(config={"threads": 4, "memory_limit": "4GB"})
    with ZipFile(register) as z, z.open(z.namelist()[0]) as source:
        names = [s.strip().strip('"') for s in source.readline().decode("utf-8-sig").split(",")]
        cols = ["CompanyNumber", "CompanyName"]
        reader = csv.open_csv(source, read_options=csv.ReadOptions(column_names=names, block_size=8<<20),
            parse_options=csv.ParseOptions(invalid_row_handler=lambda _: "skip"),
            convert_options=csv.ConvertOptions(include_columns=cols, column_types=dict.fromkeys(cols, pa.string())))
        db.register("raw", reader)
        db.execute("create table names as select CompanyNumber company_number, CompanyName as name from raw")
    for table in ("companies", "accounts"):
        db.read_parquet(str(panel / (table + ".parquet"))).create_view(table)
    fields = db.table("accounts").columns[3:]
    assert len(fields) == 31
    db.execute("""create table directory as select company_number, name, registered_town as town,
        upper(regexp_replace(strip_accents(name), '[^a-zA-Z0-9]', '', 'g')) as sortkey
        from companies left join names using(company_number)""")
    print(db.sql("select count(*),count(name) from directory").fetchall(), flush=True)
    meta = json.loads((panel / "manifest.json").read_text())
    output.mkdir(parents=True, exist_ok=True)
    with ZipFile(output / "browser.zip", "x") as archive:
        def blocks(prefix, sql, ranges=("",)):
            starts = []
            count = 0
            for where in ranges:
                for batch in db.execute(sql.format(where=where)).to_arrow_reader(2500):
                    i = len(starts)
                    starts.append(batch.column(0)[0].as_py())
                    records = batch.column(1).to_pylist()
                    count += len(records)
                    payload = ("[" + ",".join(records) + "]").encode()
                    archive.writestr(f"{prefix}{i}.gz", gzip.compress(payload, compresslevel=5, mtime=0))
            print(prefix, count, archive.fp.tell(), flush=True)
            return starts, count

        keys, named = blocks("n", """select sortkey, json_array(name,company_number,town)
            from directory where sortkey<>'' order by sortkey,company_number""")
        # Trailing nulls are common. Omit them without shifting internal gaps.
        values = ",".join(fields)
        bounds = [""] + [x[0] for x in db.sql("select company_number from directory qualify row_number() over(order by company_number)%150000=0 order by 1").fetchall()] + ["~"]
        ranges = [f"where company_number>'{a}' and company_number<='{b}'" for a,b in zip(bounds,bounds[1:])]
        ids, total = blocks("c", f"""with histories as (
            select company_number, list(json_array(period_end,own_filing_held,
              regexp_replace(json_array({values})::varchar, '(,null)+\\]$', ']')::json)
              order by period_end) as periods from accounts {{where}} group by 1)
            select company_number,json_array(company_number,name,town,periods)
            from histories join directory using(company_number) order by company_number""", ranges)
        assert total == meta["companies"]
        archive.writestr("index.json", json.dumps(dict(fields=fields, names=keys, numbers=ids, named=named)))


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
