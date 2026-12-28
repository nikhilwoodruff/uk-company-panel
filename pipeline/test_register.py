import tempfile
import unittest
from datetime import date
from pathlib import Path
from zipfile import ZipFile

import pyarrow as pa
import pyarrow.parquet as pq

import panel
import register

COLUMNS = ["CompanyName", " CompanyNumber", *register.FIELDS, *register.DATES, *register.SIC]


def line(number, **values):
    return ",".join(f'"{values.get(c, number if c == " CompanyNumber" else "")}"' for c in COLUMNS)


class RegisterTest(unittest.TestCase):
    def join(self, *lines):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out, snapshot = Path(tmp.name), Path(tmp.name) / "BasicCompanyDataAsOneFile-2025-02-01.zip"
        with ZipFile(snapshot, "w") as z:
            z.writestr("x.csv", "\r\n".join([",".join(COLUMNS), *lines]) + "\r\n")
        keys = [("SC001234", 2024), ("00001234", 2023), ("00001234", 2024), ("00000099", 2024)]
        rows = [dict(company_number=n, period_end=date(y, 12, 31), scope="company") for n, y in keys]
        accounts = pa.Table.from_pylist(rows, schema=panel.ACCOUNTS)
        pq.write_table(accounts, out / "accounts.parquet")
        report = register.build(snapshot, out)
        joined = pq.read_table(out / "accounts_register.parquet")
        self.assertTrue(joined.select(accounts.column_names).equals(accounts))
        return report, joined.to_pylist()

    def test_join(self):
        sic = {"SICCode.SicText_1": "01110 - Growing of cereals", "SICCode.SicText_2": "None Supplied"}
        report, rows = self.join(line("00001234", IncorporationDate="02/01/1900", **sic), '"broken","row"',
                                 line("1234"), line("SC001234", CompanyStatus="Active"))
        self.assertEqual([r["register_matched"] for r in rows], [True, True, True, False])
        self.assertEqual(rows[0]["company_status"], "Active")
        self.assertEqual((rows[1]["incorporated"], rows[1]["sic_codes"]), (date(1900, 1, 2), ["01110"]))
        self.assertEqual({r["register_snapshot"] for r in rows}, {date(2025, 2, 1)})
        self.assertIsNone(rows[3]["company_status"])
        self.assertEqual((report["malformed_row_widths"], report["unmatched_by_prefix"]), ([2], {"digits": 1}))

    def test_duplicate_key(self):
        with self.assertRaises(ValueError):
            self.join(line("00001234"), line("00001234"))


if __name__ == "__main__":
    unittest.main()
