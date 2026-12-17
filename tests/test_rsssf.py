import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build  # noqa: E402
import import_rsssf as imp  # noqa: E402
import init_real  # noqa: E402

# Document fictif au format RSSSF (noms inventés), avec entités HTML comme sur la vraie page
DOC = """<HTML><BODY><H2>Testland 2026/27</H2><pre>
<h4>Ligue 1</h4>
Table:

 1.FC Alpha (Ville A)      3   3  0  0   5- 1   9
 2.Gamma Club              3   1  1  1   2- 2   4
 3.US B&egrave;ta          3   0  2  1   3- 4   2  [P]
 4.AS Delta (Ville D)      3   0  1  2   1- 4   1
--------------------------------------------------------
Round 1
[Aug 30]
Alpha  2-0 Delta
B&egrave;ta   1-1 Gamma
Round 2
[Sep 6]
Gamma  0-1 Alpha
[Jan 3]
Delta  1-1 B&egrave;ta
Round 3
[Jan 10]
Alpha  2-1 B&egrave;ta
Delta  0-1 Gamma

Table:

 1.FC Alpha (Ville A)      3   3  0  0   5- 1   9

About this document
Author: Jean Test
Last updated: 12 Jan 2027
</pre></BODY></HTML>"""


def doc_from(text):
    return imp.parse(imp.to_text(text))


class ParseTest(unittest.TestCase):
    def test_metadata_table_and_matches(self):
        d = doc_from(DOC)
        self.assertEqual((d["title"], d["season"], d["author"], d["updated"]), ("Testland 2026/27", "2026-27", "Jean Test", "12 Jan 2027"))
        self.assertEqual([(r["name"], r["pts"]) for r in d["table"]],
                         [("FC Alpha (Ville A)", 9), ("Gamma Club", 4), ("US Bèta", 2), ("AS Delta (Ville D)", 1)])
        self.assertEqual(len(d["matches"]), 6)
        self.assertEqual((d["matches"][1]["home"], d["matches"][1]["round"]), ("Bèta", 1))  # entité HTML décodée

    def test_year_follows_the_season_across_new_year(self):
        d = doc_from(DOC)
        dates = [m["date"] for m in d["matches"]]
        self.assertEqual(dates[0], "2026-08-30")
        self.assertEqual(dates[2], "2026-09-06")
        self.assertEqual(dates[3], "2027-01-03")  # janvier = année suivante
        self.assertEqual(dates[-1], "2027-01-10")

    def test_second_table_and_footer_are_not_parsed_as_matches(self):
        self.assertEqual(len(doc_from(DOC)["matches"]), 6)

    def test_errors(self):
        with self.assertRaisesRegex(build.DataError, "saison introuvable"):
            doc_from("Pas de saison ici\nTable:\n")
        with self.assertRaisesRegex(build.DataError, "Table:"):
            doc_from("Testland 2026/27\nRound 1\n")
        with self.assertRaisesRegex(build.DataError, "sans date"):
            doc_from(DOC.replace("[Aug 30]\n", ""))
        # une date illisible ne doit jamais être devinée : les matchs qui la suivent sont refusés
        with self.assertRaisesRegex(build.DataError, "sans date"):
            doc_from(DOC.replace("[Sep 6]", "[Xxx 6]"))


class VerifyTest(unittest.TestCase):
    def teams(self, doc):
        rows = init_real.make_teams([t["name"] for t in doc["table"]])
        return {r[0]: {"name": r[1], "short": r[2], "city": r[3], "color": r[4]} for r in rows}

    def test_consistent_document_has_no_problem(self):
        d = doc_from(DOC)
        self.assertEqual(imp.verify_against_table(d, self.teams(d)), [])

    def test_altered_score_and_missing_match_are_reported(self):
        d = doc_from(DOC)
        d["matches"][0]["hg"] = 3  # Alpha 3-0 au lieu de 2-0
        problems = "\n".join(imp.verify_against_table(d, self.teams(d)))
        self.assertIn("FC Alpha (Ville A) : gf = 6", problems)
        self.assertIn("Delta", problems)
        d = doc_from(DOC)
        del d["matches"][4]
        self.assertTrue(any("p = " in p for p in imp.verify_against_table(d, self.teams(d))))


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.data, self.saisies = self.tmp / "data", self.tmp / "saisies"
        self.data.mkdir()
        (self.data / "meta.json").write_text(json.dumps({"demo": True}), encoding="utf-8")
        self.page = self.tmp / "page.html"
        self.page.write_text(DOC, encoding="latin-1")
        self.args = [str(self.page), "--competition", "Ligue Test", "--init", "--data-dir", str(self.data), "--saisies-dir", str(self.saisies)]

    def test_manual_entry_file_is_never_overwritten(self):
        self.saisies.mkdir()
        manual = self.saisies / "J01.txt"
        manual.write_text("# saisie manuelle, source : un journal\njournee 1\n", encoding="utf-8")
        self.assertEqual(imp.main(self.args), 0)
        self.assertEqual(manual.read_text(encoding="utf-8"), "# saisie manuelle, source : un journal\njournee 1\n")
        self.assertTrue((self.saisies / "J01-rsssf.txt").exists())
        self.assertIn("Importé de RSSSF", (self.saisies / "J02.txt").read_text(encoding="utf-8"))

    def test_import_writes_meta_teams_matches_and_history_files(self):
        self.assertEqual(imp.main(self.args), 0)
        meta = json.loads((self.data / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["demo"], meta["competition"], meta["season"], meta["source_updated"]), (False, "Ligue Test", "2026-27", "12 Jan 2027"))
        self.assertIn("RSSSF", meta["source"])
        self.assertIn("Jean Test", meta["source"])
        out = build.build(self.data / "teams.csv", self.data / "matches.csv", self.data / "meta.json", self.data / "goals.csv")
        self.assertEqual((out["stats"]["played"], len(out["teams"])), (6, 4))
        self.assertEqual([r["pts"] for r in out["standings"]], [9, 4, 2, 1])
        self.assertEqual({t["name"]: t["city"] for t in out["teams"].values()}["FC Alpha"], "Ville A")
        self.assertEqual(sorted(p.name for p in self.saisies.glob("*.txt")), ["J01.txt", "J02.txt", "J03.txt"])

    def test_rerun_is_idempotent_and_picks_up_new_results(self):
        self.assertEqual(imp.main(self.args), 0)
        before = (self.data / "matches.csv").read_text(encoding="utf-8")
        self.assertEqual(imp.main([self.args[0], "--data-dir", str(self.data), "--saisies-dir", str(self.saisies)]), 0)
        self.assertEqual(before, (self.data / "matches.csv").read_text(encoding="utf-8"))

    def test_dry_run_and_bad_document_write_nothing(self):
        self.assertEqual(imp.main(self.args + ["--dry-run"]), 0)
        self.assertFalse((self.data / "matches.csv").exists())
        self.assertFalse((self.data / "sources").exists())
        bad = self.tmp / "bad.html"
        bad.write_text(DOC.replace("Alpha  2-0 Delta", "Alpha  5-0 Delta"), encoding="latin-1")
        self.assertEqual(imp.main([str(bad)] + self.args[1:]), 1)
        self.assertFalse((self.data / "matches.csv").exists())

    def test_init_refuses_real_data_without_force(self):
        (self.data / "meta.json").write_text(json.dumps({"demo": False}), encoding="utf-8")
        self.assertEqual(imp.main(self.args), 1)
        self.assertFalse((self.data / "matches.csv").exists())

    def test_init_requires_competition(self):
        self.assertEqual(imp.main([a for a in self.args if a not in ("--competition", "Ligue Test")]), 1)


if __name__ == "__main__":
    unittest.main()
