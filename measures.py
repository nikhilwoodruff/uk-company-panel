"""Build an optional distinct-year index per measure from the static site data."""
import gzip
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc


def build(data, out):
    index = json.loads((data / "index.json").read_text())
    out.mkdir(parents=True, exist_ok=True)
    counts = [bytearray(2500 * len(index["numbers"])) for _ in index["fields"]]
    positions = {}
    for i in range(len(index["numbers"])):
        with gzip.open(data / f"c{i}.gz") as stream:
            for j, (number, _, _, periods) in enumerate(json.load(stream)):
                pos = i * 2500 + j
                positions[number] = pos
                previous = [None] * len(counts)
                # Periods are sorted. Count zeroes, skip blanks and repeated years.
                for date, _, values in periods:
                    year = date[:4]
                    for k, value in enumerate(values):
                        if value is not None and previous[k] != year:
                            counts[k][pos] += 1
                            previous[k] = year
    order = []
    for i in range(len(index["names"])):
        with gzip.open(data / f"n{i}.gz") as stream:
            rows = json.load(stream)
        order.extend(positions[number] for _, number, _ in rows)
        order.extend([None] * (2500 - len(rows)))
    order = pa.array(order, type=pa.int32())
    for field, values in zip(index["fields"], counts):
        raw = pa.Array.from_buffers(pa.uint8(), len(values), [None, pa.py_buffer(values)])
        named = pc.fill_null(pc.take(raw, order), 0).buffers()[1]
        for prefix, buf in (("n", named), ("c", values)):
            (out / f"{prefix}-{field}.gz").write_bytes(gzip.compress(buf, compresslevel=4, mtime=0))


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
