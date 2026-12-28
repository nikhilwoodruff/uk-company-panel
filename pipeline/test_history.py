import tempfile
import unittest
from datetime import date
from pathlib import Path
from zipfile import ZipFile

import pyarrow.parquet as pq

import extract
import history
import panel
from test_panel import AMENDED, CONTEXTS, CONTEXTS_DUE, END, HEAD, START, assets, ctx


def document(body):
    return HEAD + CONTEXTS + START + END + body + "</html>"


class HistoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def archive(self, name, **members):
        """Each keyword is a company letter mapped to its document."""
        source, out = self.root / f"{name}.zip", self.root / name
        with ZipFile(source, "w") as z:
            for i, (letter, body) in enumerate(members.items()):
                z.writestr(f"Prod1_{len(name)}{i}_0000000{letter[1]}_20241231.html", document(body))
        extract.build(source, out)
        panel.build(out)
        return out

    def view(self, day, *directories):
        out = self.root / f"view{len(list(self.root.iterdir()))}"
        self.report = history.build(directories, date(2025, 1, day), out)
        return pq.read_table(out / "accounts.parquet").to_pylist()

    def test_replays_revisions_and_order(self):
        first = self.archive("Accounts_Bulk_Data-2025-01-01", c1=assets("5"), c2=assets("7"))
        second = self.archive("Accounts_Bulk_Data-2025-01-02", c1=assets("5"), c2=assets("8") + AMENDED, c3=assets("1"))
        third = self.archive("Accounts_Bulk_Data-2025-01-03", c2=assets("9") + AMENDED, c3=assets("2"))
        everything = first, second, third
        original = self.view(1, first)
        self.assertEqual([r["net_assets"] for r in original], [5, 7])
        # Later archives leave the earlier view unchanged, in any order and loaded twice.
        self.assertEqual(self.view(1, *reversed(everything)), original)
        latest = self.view(3, *everything)
        self.assertEqual(self.view(3, *reversed(everything), *everything), latest)
        self.assertEqual([(r["net_assets"], r["net_assets_status"]) for r in latest],
                         [(5, "accepted"), (9, "accepted"), (None, "conflicting")])
        # The replayed document keeps its first source.
        self.assertEqual(latest[0]["net_assets_observation_id"], original[0]["net_assets_observation_id"])
        self.assertEqual((self.report["filings"], self.report["distinct_documents"]), (7, 6))
        self.assertEqual([r["net_assets"] for r in self.view(2, *everything)], [5, 8, 1])

    def test_undated_creditors(self):
        sheet = lambda net: "".join(assets(v).replace("NetAssetsLiabilities", tag) for tag, v in (
            ("CurrentAssets", "9"), ("Creditors", "4"), ("NetCurrentAssetsLiabilities", net)))
        proven, unproven = self.view(1, self.archive("Accounts_Bulk_Data-2025-01-01", c1=sheet("5"), c2=sheet("7")))
        self.assertEqual((proven["creditors_within_one_year"], proven["creditors_within_one_year_status"]), (4, "accepted"))
        self.assertEqual(proven["creditors_within_one_year_observation_id"], proven["creditors_observation_id"])
        self.assertIsNone(unproven["creditors_within_one_year"])

    def test_untagged_totals(self):
        sheet = lambda cash: "".join(assets(v).replace("NetAssetsLiabilities", tag) for tag, v in (
            ("CashBankOnHand", cash), ("PropertyPlantEquipment", "20"), ("NetCurrentAssetsLiabilities", "5"), ("TotalAssetsLessCurrentLiabilities", "25"))) \
            + CONTEXTS_DUE.replace("NAME", "soon").replace("MEMBER", "WithinOneYear") + assets("4", "soon").replace("NetAssetsLiabilities", "Creditors")
        proven, unproven = self.view(1, self.archive("Accounts_Bulk_Data-2025-01-01", c1=sheet("9"), c2=sheet("30")))
        self.assertEqual((proven["fixed_assets"], proven["fixed_assets_status"], proven["current_assets"]), (20, "calculated", 9))
        self.assertIsNone(unproven["current_assets"])

    def test_availability(self):
        for name in "Accounts_Monthly_Data-January2025", "accounts":
            with self.assertRaises(ValueError):
                self.view(31, self.archive(name, c1=assets("5")))
        self.assertEqual(panel.publication("Accounts_Monthly_Data-December2024.zip"), date(2025, 1, 8))
        self.assertEqual(len(self.view(8, self.archive("Accounts_Monthly_Data-December2024", c1=assets("5")))), 1)

    def test_years(self):
        def years(day, *directories):
            self.view(day, *directories)
            out = max(self.root.glob("view*"), key=lambda p: p.stat().st_mtime_ns)
            return {(r["company_number"][-1], r["metric"], r["period_end"].year): (r["value"], r["basis"], r["restated"])
                    for r in pq.read_table(out / "figures.parquet").to_pylist()}, pq.read_table(out / "years.parquet").to_pylist()

        equity = lambda value, **k: assets(value, **k).replace("NetAssetsLiabilities", "Equity")
        first = self.archive("Accounts_Bulk_Data-2025-01-01", c1=assets("5") + assets("4", "p"), c2=equity("7"),
                             c3=equity("7") + assets("7", extra='sign="?"'), c4=assets("6", "p") + assets("8", "p"),
                             c5=ctx("typo", "0022-01-01", "0022-12-31") + assets("3") + assets("2", "typo"))
        # The next year's filing of company 1 repeats 2024 with a different value.
        source, second = self.root / "Accounts_Bulk_Data-2025-01-02.zip", self.root / "second"
        with ZipFile(source, "w") as z:
            z.writestr("Prod1_1_00000001_20251231.html", document(assets("9") + assets("6", "p"))
                       .replace("2024", "2025").replace("2023", "2024"))
        extract.build(source, second)
        panel.build(second)
        figures, rows = years(1, first)
        self.assertEqual(figures["1", "net_assets", 2024], (5, "own", False))
        self.assertEqual(figures["1", "net_assets", 2023], (4, "comparative", False))
        # Equity stands in only where no net assets are tagged, and says so.
        self.assertEqual(figures["2", "net_assets", 2024], (7, "equity own", False))
        self.assertNotIn(("3", "net_assets", 2024), figures)
        self.assertNotIn(("4", "net_assets", 2023), figures)
        self.assertEqual([k for k in figures if k[0] == "5"], [("5", "net_assets", 2024)])  # a mistyped year is dropped
        self.assertEqual([(r["period_end"].year, r["filed"], r["net_assets"]) for r in rows if r["company_number"][-1] == "1"],
                         [(2023, False, 4), (2024, True, 5)])
        self.assertEqual([r["net_assets_change"] for r in rows if r["company_number"][-1] == "1"], [None, 1])
        figures, _ = years(2, second, first)
        self.assertEqual([figures["1", "net_assets", y] for y in (2023, 2024, 2025)],
                         [(4, "comparative", False), (5, "own", True), (9, "own", False)])


if __name__ == "__main__":
    unittest.main()
