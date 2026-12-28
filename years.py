"""One byte per result, in the same order as the compressed browser blocks."""
import gzip
import json
import sys
from pathlib import Path

import duckdb


def build(companies, blocks, out):
    index = json.loads((blocks / "index.json").read_text())
    years = dict(duckdb.read_parquet(str(companies)).project("company_number,years_held").fetchall())
    out.mkdir(exist_ok=True)
    for key, prefix in [("names", "n"), ("numbers", "c")]:
        data = bytearray()
        for i in range(len(index[key])):
            with gzip.open(blocks / f"{prefix}{i}.gz") as stream:
                rows = json.load(stream)
            # Fixed-width blocks allow fast offset arithmetic, including short final batches.
            counts = bytes(years[r[1 if prefix == "n" else 0]] for r in rows)
            assert len(counts) <= 2500 and 0 not in counts
            data.extend(counts.ljust(2500, b"\x00"))
        assert len(data) - data.count(0) == (len(years) if prefix == "c" else index["named"])
        (out / f"{prefix}.gz").write_bytes(gzip.compress(data, compresslevel=6, mtime=0))


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
