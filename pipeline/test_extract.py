import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import pyarrow.parquet as pq

from extract import build

DOC = b"""<html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" xmlns:x="http://www.xbrl.org/2003/instance">
<x:context id="p"><x:period><x:instant>2023-12-31</x:instant></x:period></x:context>
<x:context id="c"><x:period><x:instant>2024-12-31</x:instant></x:period></x:context>
<x:unit id="u"><x:measure>iso4217:GBP</x:measure></x:unit>
<ix:nonFraction name="a:NetAssetsLiabilities" contextRef="p" unitRef="u">0</ix:nonFraction>
<ix:nonFraction name="a:NetAssetsLiabilities" contextRef="c" unitRef="u" sign="-" scale="3">12</ix:nonFraction>
</html>"""


class BatchTest(unittest.TestCase):
    def test_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp) / "sample.zip", Path(tmp) / "out"
            with ZipFile(source, "w") as z:
                z.writestr("Prod1_2_00001234_20241231.html", DOC)
                z.writestr("Prod1_2_SC123456_20241231.html", b"<bad>")
                z.writestr("Prod1_2_00000002_20241231.html", b"<html/>")
                z.writestr("scan.pdf", b"")
            report = build(source, out)
            self.assertEqual(report["filings_by_tag"], {"NetAssetsLiabilities": 1})
            statuses = [json.loads(line)[1] for line in (out / "members.jsonl").read_text().splitlines()]
            self.assertEqual(statuses, ["ok", "invalid_xml", "no_selected_facts", "unsupported_member"])
            previous, current = pq.read_table(out / "facts.parquet").to_pylist()
            self.assertEqual(previous["instant"], "2023-12-31")
            self.assertEqual(previous["raw"], "0")
            self.assertEqual(current["company_number"], "00001234")
            self.assertEqual((current["raw"], current["sign"], current["scale"]), ("12", "-", "3"))
            self.assertIn("GBP", current["unit"])
            with self.assertRaises(FileExistsError):
                build(source, out)
