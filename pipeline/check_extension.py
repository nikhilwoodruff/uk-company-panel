"""Verify all parent records and all added cells without assuming physical row order."""
import sys
from pathlib import Path

import duckdb


def verify(base,out):
    db=duckdb.connect(config={"memory_limit":"4GB","threads":2})
    for name,folder,table in (("old",base,"accounts"),("a",out,"accounts"),("f",out,"figures"),("previous",base,"figures")):
        db.read_parquet(str(folder/(table+".parquet"))).create_view(name)
    keys = db.table("old").columns
    extra=db.table("a").columns[len(keys):]
    assert len(extra)==8
    db.execute(f"create view original as from f where field not in {tuple(extra)}")
    db.execute(f"create view kept as select {','.join(keys)} from a")
    bounds=[""]+[n for n, in db.sql("select company_number from old qualify row_number() over(order by company_number)%300000=0 order by 1").fetchall()]+["~"]
    for left,right in zip(bounds,bounds[1:]):
        for src,dst in [("old","kept"),("previous","original")]:
            for rel,alias in [(src,"prior"),(dst,"replay")]:
                db.execute(f"""create or replace temp table {alias} as from {rel}
                           where company_number>? and company_number<=?""",[left,right])
            if db.sql("""select (select count(*) from prior)<>(select count(*) from replay)
                   or exists (from prior except all from replay)""").fetchall()[0][0]:
                raise ValueError((src,left,right))
        print(right,"unchanged",flush=True)
    for field in extra:
        result=db.execute(f"""select count(*) from (select company_number,period_end,{field} x from a
            where {field} is not null) full join (from f where field=?) using(company_number,period_end)
            where x is distinct from value""",[field]).fetchall()[0][0]
        print(field,result,flush=True)
        if result: raise ValueError(field)


if __name__=="__main__":
    verify(*map(Path,sys.argv[1:]))
