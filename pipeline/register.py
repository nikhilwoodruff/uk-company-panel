"""Attach one official company snapshot to accounts by text company number."""
import argparse
import json
import re
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as csv
import pyarrow.parquet as pq

SIC = [f"SICCode.SicText_{i}" for i in range(1, 5)]
FIELDS = {"CompanyCategory": "category", "CompanyStatus": "company_status", "CountryOfOrigin": "country_of_origin",
          "RegAddress.PostTown": "registered_town", "RegAddress.Country": "registered_country",
          "RegAddress.PostCode": "registered_postcode"}
DATES = {"IncorporationDate": "incorporated", "DissolutionDate": "dissolved"}
SCHEMA = pa.schema([("register_snapshot", pa.date32()), ("register_matched", pa.bool_())]
                   + [(name, pa.string()) for name in FIELDS.values()]
                   + [(name, pa.date32()) for name in DATES.values()] + [("sic_codes", pa.list_(pa.string()))])


def lookup(snapshot, wanted):
    """Stream the snapshot. Return wanted rows by company number, rows read and malformed rows."""
    found, total, malformed = {}, 0, []

    def skip(row):
        malformed.append(row.actual_columns)
        return "skip"

    with ZipFile(snapshot) as archive:
        name, = archive.namelist()
        with archive.open(name) as f:
            # Header names carry stray spaces.
            names = [n.strip().strip('"') for n in f.readline().decode("utf-8-sig").strip().split(",")]
            columns = ["CompanyNumber", *FIELDS, *DATES, *SIC]
            for batch in csv.open_csv(
                    f, read_options=csv.ReadOptions(column_names=names, use_threads=False, block_size=8 << 20),
                    parse_options=csv.ParseOptions(invalid_row_handler=skip),
                    convert_options=csv.ConvertOptions(include_columns=columns,
                                                       column_types=dict.fromkeys(columns, pa.string()))):
                total += batch.num_rows
                for row in batch.filter(pc.is_in(batch["CompanyNumber"], wanted)).to_pylist():
                    if found.setdefault(row["CompanyNumber"], row) is not row:
                        raise ValueError("duplicate company number in snapshot")
    return found, total, malformed


def attributes(row, date):
    if row is None:
        return dict(register_snapshot=date, register_matched=False)
    return dict(
        register_snapshot=date, register_matched=True,
        **{new: row[old] or None for old, new in FIELDS.items()},
        **{new: datetime.strptime(row[old], "%d/%m/%Y").date() if row[old] else None for old, new in DATES.items()},
        sic_codes=[m[0] for m in (re.match(r"\d{5}", row[s]) for s in SIC) if m])


def build(snapshot, out):
    started = time.perf_counter()
    date = datetime.strptime(re.search(r"\d{4}-\d\d-\d\d", snapshot.name)[0], "%Y-%m-%d").date()
    accounts = pq.read_table(out / "accounts.parquet")
    # Describe each company once, then repeat its row for each of its accounts.
    coded = accounts["company_number"].combine_chunks().dictionary_encode()
    numbers = coded.dictionary.to_pylist()
    found, total, malformed = lookup(snapshot, coded.dictionary.cast(pa.string()))
    joined = pa.Table.from_pylist([attributes(found.get(n), date) for n in numbers], schema=SCHEMA).take(coded.indices)
    for field in accounts.schema:
        joined = joined.add_column(accounts.schema.get_field_index(field.name), field, accounts[field.name])
    pq.write_table(joined, out / "accounts_register.parquet", compression="zstd")
    prefix = {n: re.match(r"[A-Z]*", n)[0] or "digits" for n in numbers}
    report = dict(
        snapshot=snapshot.name, register_rows=total, malformed_row_widths=malformed,
        accounts_rows=accounts.num_rows, joined_rows=joined.num_rows, companies=len(prefix), matched=len(found),
        unmatched_by_prefix=Counter(p for n, p in prefix.items() if n not in found),
        companies_by_prefix=Counter(prefix.values()), seconds=round(time.perf_counter() - started, 3))
    (out / "register.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="BasicCompanyDataAsOneFile ZIP")
    parser.add_argument("directory", type=Path, help="output directory of panel.py")
    args = parser.parse_args()
    print(json.dumps(build(args.snapshot, args.directory), indent=2))
