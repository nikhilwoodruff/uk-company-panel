"""Combine panel.py directories into the accounts known on a given date, and a history for each company.

accounts.parquet  one row per company-period filed, with a status and source for every figure
figures.parquet   one row per company, period end and metric, from its own filing or a later one's comparative
years.parquet     the same figures as one row per company and period end"""
import argparse
import json
import time
from collections import Counter
from datetime import date
from pathlib import Path

import duckdb
import pyarrow.parquet as pq

import panel

# A company's own filing for the period comes first, then the latest filing that repeats it as a comparative.
FIGURES = """
create table own as
    select * exclude period_start
    from (select * exclude (scope, amended) from accounts)
        unpivot include nulls ((value, status, observation_id) for metric in ({pairs}))
    where status <> 'missing'
    qualify row_number() over (partition by company_number, period_end, metric order by value is null, period_start desc) = 1;
create table later as
    select o.company_number, o.period_end, o.metric, f.published,
           min(o.value) filter (o.status = 'accepted') as value, max(o.value) filter (o.status = 'accepted') as other,
           min(o.observation_id) filter (o.status = 'accepted') as observation_id, bool_or(o.status = 'rejected') as rejected
    from observations o join filings f using (source_sha256, member)
    where o.role = 'comparative' and o.scope = 'company'
        and o.period_end > f.period_end - 1100  -- some filers mistype the year, even as 0001
    group by 1, 2, 3, 4
    qualify row_number() over (partition by o.company_number, o.period_end, o.metric order by f.published desc) = 1;
create table joined as
    select company_number, period_end, metric, coalesce(own.value, if(later.value = later.other, later.value, null)) as value,
           case when own.status = 'calculated' then 'calculated own' when own.value is not null then 'own' else 'comparative' end as basis,
           coalesce(later.value = later.other and later.value <> own.value, false) as restated,
           if(own.value is not null, own.observation_id, later.observation_id) as observation_id,
           coalesce(own.status, 'missing') <> 'missing' or coalesce(later.rejected or later.value <> later.other, false) as seen
    from own full join later using (company_number, period_end, metric);
create table figures as
    select * exclude seen from joined where value is not null
    union all
    -- Where a filing does not tag a figure at all, take the same figure from where it does.
    select e.company_number, e.period_end, s.metric, e.value, s.label || e.basis, e.restated, e.observation_id
    from joined e join (values ('net_assets', 'equity', 'equity '), ('profit', 'profit_in_reserves', 'reserves ')) s(metric, source, label)
        on e.metric = s.source
    left join joined n on n.metric = s.metric and n.company_number = e.company_number
        and n.period_end = e.period_end and (n.value is not null or n.seen)
    where e.value is not null and n.metric is null;
"""


def build(directories, as_of, out):
    started = time.perf_counter()
    out.mkdir(parents=True, exist_ok=False)
    sources = {}
    for directory in directories:
        summary = json.loads((directory / "summary.json").read_text())
        published = pq.read_table(directory / "filings.parquet", columns=["published"])["published"]
        # Unknown availability is ineligible for a point-in-time view.
        if summary["sha256"] not in {s for s, _ in sources.values()} and len(published) \
                and published[0].as_py() and published[0].as_py() <= as_of:
            sources[directory] = summary["sha256"], summary["source"]
    if not sources:
        raise ValueError("no archive was available on that date")
    db = duckdb.connect(config=dict(threads=2, memory_limit="4GB", temp_directory=str(out / "tmp")))
    paths = lambda name: [str(d / f"{name}.parquet") for d in sources]
    db.execute("create view filings as select * from read_parquet(%r) where reason is null" % paths("filings"))
    db.execute("create view days as select * from read_parquet(%r)" % paths("accounts"))
    db.execute("""create view observations as select *, split_part(observation_id, '/', 1) as source_sha256
                  from read_parquet(%r)""" % paths("observations"))
    # Only periods filed on more than one day need choosing between. The rest are already settled.
    db.execute("""create table repeated as select company_number, period_start, period_end from days
                  group by all having count(*) > 1""")
    rows = lambda sql: db.sql(sql).to_arrow_table().to_pylist()
    chosen = panel.select(
        rows("select * from filings semi join repeated using (company_number, period_start, period_end)"),
        rows("""select o.* exclude source_sha256 from observations o semi join repeated using (company_number)
                where role = 'current' and scope = 'company'"""))
    panel.write(chosen, panel.ACCOUNTS, out / "chosen.parquet")
    db.execute(f"""create table accounts as
        select * from days anti join repeated using (company_number, period_start, period_end)
        union all by name select * from read_parquet('{out}/chosen.parquet')""")
    (out / "chosen.parquet").unlink()
    # Some creditors are tagged without a due date. The balance sheet settles it: current assets less these leaves net current assets.
    db.execute("""update accounts set creditors_within_one_year = abs(creditors), creditors_within_one_year_status = 'accepted',
                  creditors_within_one_year_observation_id = creditors_observation_id
                  where creditors_status = 'accepted' and creditors_within_one_year_status = 'missing'
                  and abs(current_assets - abs(creditors) - net_current_assets) <= 1""")
    # A total printed without a tag, where the lines above it and the balance sheet below it give the same figure.
    for total, lines, below, source in (
            ("fixed_assets", "intangible_assets property_plant_equipment investment_property investments",
             "total_assets_less_current_liabilities - net_current_assets - coalesce(unpaid_share_capital, 0) - coalesce(separate_prepayments, 0)",
             "total_assets_less_current_liabilities"),
            ("current_assets", "stock debtors cash", "net_current_assets + creditors_within_one_year", "net_current_assets")):
        above = " + ".join(f"coalesce({line}, 0)" for line in lines.split())
        db.execute(f"""update accounts set {total} = {below}, {total}_status = 'calculated', {total}_observation_id = {source}_observation_id
                       where {total}_status = 'missing' and {below} > 0 and abs({above} - ({below})) <= 1""")
    db.execute(f"""copy (from accounts order by company_number, period_start, period_end)
                   to '{out}/accounts.parquet' (compression zstd)""")
    db.execute(FIGURES.format(pairs=", ".join(f"({m}, {m}_status, {m}_observation_id) as '{m}'" for m in panel.METRICS)))
    db.execute(f"copy (from figures order by company_number, metric, period_end) to '{out}/figures.parquet' (compression zstd)")
    columns = ", ".join(f"any_value(value) filter (metric = '{m}') as {m}" for m in panel.METRICS)
    # Most companies file no profit. What they kept is the change in retained earnings: profit less dividends.
    # The change in net assets also includes share issues.
    db.execute(f"""create table years as
        select *, period_end - lag(period_end) over company between 330 and 400 as follows,
               if(follows, retained_earnings - lag(retained_earnings) over company, null) as retained_earnings_change,
               if(follows, net_assets - lag(net_assets) over company, null) as net_assets_change
        from (select company_number, period_end, bool_or(basis like '%own') as filed,
                     any_value(basis) filter (metric = 'net_assets') as net_assets_basis,
                     any_value(basis) filter (metric = 'profit') as profit_basis, {columns}
              from figures group by company_number, period_end)
        window company as (partition by company_number order by period_end)""")
    db.execute(f"copy (select * exclude follows from years order by company_number, period_end) to '{out}/years.parquet' (compression zstd)")
    one = lambda sql: db.execute(sql).fetchall()
    documents, resolved = one("select count(distinct document_sha256), count(*) from filings")[0]
    report = dict(
        as_of=str(as_of), sources={s: name for s, name in sources.values()}, filings=resolved,
        company_periods=one("select count(*) from accounts")[0][0],
        distinct_documents=documents, amended=one("select count(*) from accounts where amended")[0][0],
        accounts={m: dict(sorted(one(f"select {m}_status, count(*) from accounts group by 1"))) for m in panel.METRICS},
        companies_by_years=dict(one("""select n, count(*) from (select count(distinct period_end) n from figures
                                       group by company_number) group by 1 order by 1""")),
        figures=dict(one("select basis, count(*) from figures group by 1 order by 1")),
        restated=one("select count(*) from figures where restated")[0][0],
        seconds=round(time.perf_counter() - started, 3))
    (out / "history.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("as_of", type=date.fromisoformat)
    parser.add_argument("output", type=Path)
    parser.add_argument("directories", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(build(args.directories, args.as_of, args.output), indent=2))
