import csv
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build  # noqa: E402
import init_real  # noqa: E402
import saisie  # noqa: E402

TEAMS_CSV = """id,name,short,city,color
alpha,Équipe Alpha,ALP,Ville A,#111111
beta,Équipe Beta,BET,Ville B,#222222
gamma,Équipe Gamma,GAM,Ville C,#333333
delta,Équipe Delta,DEL,Ville D,#444444
"""


def make_dir(matches="", goals=""):
    d = Path(tempfile.mkdtemp())
    (d / "teams.csv").write_text(TEAMS_CSV, encoding="utf-8")
    (d / "meta.json").write_text(json.dumps({"competition": "Test", "season": "1", "demo": False}), encoding="utf-8")
    (d / "matches.csv").write_text("matchday,date,home,away,home_goals,away_goals\n" + matches, encoding="utf-8")
    (d / "goals.csv").write_text("matchday,home,away,team,player,minute,assist,type\n" + goals, encoding="utf-8")
    return d


def read(d, name):
    with open(d / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_input(d, text, name="saisie.txt"):
    p = d / name
    p.write_text(text, encoding="utf-8")
    return p


class ParseTest(unittest.TestCase):
    def setUp(self):
        d = make_dir()
        self.r = saisie.TeamResolver(build.load_teams(d / "teams.csv"))

    def parse(self, text):
        return saisie.parse_text(text, self.r)

    def test_played_fixture_goals_and_headers(self):
        recs, errs = self.parse("""# commentaire
journee 3
date 21/11/2026
Équipe Alpha 2-1 Équipe Beta
  Équipe Alpha: Moussa Diop 23' (passe Pape Sow), Omar Fall 90+2' pen
  Équipe Beta: Ibrahima Ba
GAM - DEL
""")
        self.assertEqual(errs, [])
        a, g = recs
        self.assertEqual((a["matchday"], a["date"], a["home"], a["away"], a["hg"], a["ag"]), (3, "2026-11-21", "alpha", "beta", 2, 1))
        self.assertEqual([(x["team"], x["player"], x["minute"], x["assist"], x["type"]) for x in a["goals"]],
                         [("alpha", "Moussa Diop", "23", "Pape Sow", ""), ("alpha", "Omar Fall", "90+2", "", "pen"),
                          ("beta", "Ibrahima Ba", "", "", "")])
        self.assertEqual((g["home"], g["away"], g["hg"], g["goals"]), ("gamma", "delta", None, None))

    def test_names_ignore_accents_case_and_accept_short_or_id(self):
        recs, errs = self.parse("journee 1\ndate 2026-01-01\nequipe alpha 1-0 BET\nGamma – delta\n")
        self.assertEqual(errs, [])
        self.assertEqual([(r["home"], r["away"]) for r in recs], [("alpha", "beta"), ("gamma", "delta")])

    def test_typographic_apostrophe_and_csc(self):
        recs, errs = self.parse("journee 1\ndate 2026-01-01\nAlpha 1-0 Beta\n  Alpha: Samba Ndiaye 40’ csc\n")
        self.assertEqual(errs, [])
        self.assertEqual((recs[0]["goals"][0]["minute"], recs[0]["goals"][0]["type"]), ("40", "og"))

    def test_hyphenated_team_name_with_score(self):
        d = make_dir()
        (d / "teams.csv").write_text(TEAMS_CSV.replace("Équipe Beta", "Saint-Louis Lagune"), encoding="utf-8")
        r = saisie.TeamResolver(build.load_teams(d / "teams.csv"))
        recs, errs = saisie.parse_text("journee 1\ndate 2026-01-01\nAlpha 2-3 Saint-Louis Lagune\nSaint-Louis Lagune - Gamma\n", r)
        self.assertEqual(errs, [])
        self.assertEqual([(x["home"], x["away"]) for x in recs], [("alpha", "beta"), ("beta", "gamma")])

    def test_all_errors_are_collected_with_line_numbers_and_suggestions(self):
        recs, errs = self.parse("""Alpha 1-0 Beta
journee 2
date 2026-01-01
Equipe Alphaa 1-0 Beta
Alpha 1-0 Alpha
Beta 2-2 Gamma
  Delta: Moussa 10'
  Gamma: ??? (((
date 31/02/2026
""")
        joined = "\n".join(errs)
        self.assertIn("ligne 1: indiquez d'abord la journée", joined)
        self.assertIn("ligne 4: équipe inconnue « Equipe Alphaa ». Vouliez-vous dire : Équipe Alpha", joined)
        self.assertIn("ligne 5: une équipe ne peut pas jouer contre elle-même", joined)
        self.assertIn("ligne 7: Équipe Delta ne joue pas dans ce match", joined)
        self.assertIn("ligne 8:", joined)
        self.assertIn("ligne 9: date invalide", joined)
        self.assertGreaterEqual(len(errs), 6)

    def test_partial_names_only_when_unambiguous(self):
        d = make_dir()
        (d / "teams.csv").write_text(
            "id,name,short,city,color\nt1,Touba Étoile,TOU,V,#111111\ns1,Saint-Louis Lagune,SLL,V,#222222\n"
            "s2,Saint-Louis Foot,SLF,V,#333333\nk1,Kaolack Sel FC,KAO,V,#444444\n", encoding="utf-8")
        r = saisie.TeamResolver(build.load_teams(d / "teams.csv"))
        self.assertEqual(r.resolve("touba", "x"), "t1")
        self.assertEqual(r.resolve("Étoile", "x"), "t1")
        self.assertEqual(r.resolve("kaolack sel", "x"), "k1")
        self.assertEqual(r.resolve("Lagune", "x"), "s1")
        with self.assertRaisesRegex(build.DataError, "ambigu.*Saint-Louis Lagune.*Saint-Louis Foot"):
            r.resolve("Saint-Louis", "x")
        with self.assertRaisesRegex(build.DataError, "équipe inconnue"):
            r.resolve("Zzz", "x")
        with self.assertRaisesRegex(build.DataError, "ambigu"):
            r.resolve("Louis", "x")  # générique : plusieurs équipes

    def test_goal_line_needs_a_match(self):
        _, errs = self.parse("journee 1\ndate 2026-01-01\n  Alpha: Moussa 10'\n")
        self.assertIn("sans match juste avant", errs[0])


class RunTest(unittest.TestCase):
    TEXT = """journee 1
date 2026-09-12
Alpha 2-1 Beta
  Alpha: Moussa Diop 23' (Pape Sow), Moussa Diop 60'
  Beta: Omar Fall 70'
Gamma - Delta
"""

    def test_adds_matches_and_goals(self):
        d = make_dir()
        summary, warns = saisie.run([write_input(d, self.TEXT)], d)
        self.assertIn("2 ajouté(s)", summary)
        ms = read(d, "matches.csv")
        self.assertEqual([(m["home"], m["home_goals"], m["away_goals"]) for m in ms], [("alpha", "2", "1"), ("gamma", "", "")])
        self.assertEqual(len(read(d, "goals.csv")), 3)
        self.assertEqual(warns, [])

    def test_idempotent(self):
        d = make_dir()
        p = write_input(d, self.TEXT)
        saisie.run([p], d)
        before = {n: (d / n).read_text(encoding="utf-8") for n in ("matches.csv", "goals.csv")}
        summary, _ = saisie.run([p], d)
        self.assertIn("2 inchangé(s)", summary)
        self.assertEqual(before, {n: (d / n).read_text(encoding="utf-8") for n in before})

    def test_update_score_and_replace_goals_but_keep_them_when_no_goal_lines(self):
        d = make_dir()
        saisie.run([write_input(d, self.TEXT)], d)
        # correction de score, sans lignes de buts : les buts existants (2 pour Alpha) restent valides
        saisie.run([write_input(d, "journee 1\ndate 2026-09-12\nAlpha 3-1 Beta\n", "b.txt")], d)
        self.assertEqual(len(read(d, "goals.csv")), 3)
        self.assertEqual(read(d, "matches.csv")[0]["home_goals"], "3")
        # remplacement des buts du match
        saisie.run([write_input(d, "journee 1\nAlpha 3-1 Beta\n  Alpha: Pape Sow 5'\n", "c.txt")], d)
        gs = read(d, "goals.csv")
        self.assertEqual([g["player"] for g in gs], ["Pape Sow"])

    def test_line_without_score_never_erases_existing_result(self):
        d = make_dir()
        saisie.run([write_input(d, self.TEXT)], d)
        saisie.run([write_input(d, "journee 1\nAlpha - Beta\n", "b.txt")], d)
        m = [x for x in read(d, "matches.csv") if x["home"] == "alpha"][0]
        self.assertEqual((m["home_goals"], m["away_goals"]), ("2", "1"))

    def test_nothing_written_when_any_error(self):
        d = make_dir("1,2026-09-12,alpha,beta,1,0\n")
        before = {n: (d / n).read_text(encoding="utf-8") for n in ("matches.csv", "goals.csv")}
        bad = "journee 2\ndate 2026-09-19\nGamma 1-0 Delta\nAlpha 1-0 Inconnue\n"
        with self.assertRaisesRegex(build.DataError, "1 erreur"):
            saisie.run([write_input(d, bad)], d)
        self.assertEqual(before, {n: (d / n).read_text(encoding="utf-8") for n in before})

    def test_inconsistent_result_is_rejected_by_full_validation(self):
        d = make_dir()
        with self.assertRaisesRegex(build.DataError, "rien n'a été écrit"):
            saisie.run([write_input(d, "journee 1\ndate 2026-09-12\nAlpha 1-0 Beta\n  Alpha: A 1', B 2'\n")], d)
        with self.assertRaisesRegex(build.DataError, "graphies"):
            saisie.run([write_input(d, "journee 1\ndate 2026-09-12\nAlpha 2-0 Beta\n  Alpha: Saliou Ba 1', saliou ba 2'\n", "b.txt")], d)
        self.assertEqual(read(d, "matches.csv"), [])

    def test_reversed_fixture_duplicate_and_missing_date(self):
        d = make_dir("1,2026-09-12,alpha,beta,,\n")
        with self.assertRaisesRegex(build.DataError, "inversés"):
            saisie.run([write_input(d, "journee 1\ndate 2026-09-12\nBeta - Alpha\n")], d)
        with self.assertRaisesRegex(build.DataError, "deux fois"):
            saisie.run([write_input(d, "journee 2\ndate 2026-09-19\nGamma - Delta\nGamma - Delta\n", "b.txt")], d)
        with self.assertRaisesRegex(build.DataError, "date manquante"):
            saisie.run([write_input(d, "journee 3\nGamma - Delta\n", "c.txt")], d)

    def test_existing_date_is_kept_when_not_given(self):
        d = make_dir("1,2026-09-12,alpha,beta,,\n")
        saisie.run([write_input(d, "journee 1\nAlpha 1-0 Beta\n")], d)
        self.assertEqual(read(d, "matches.csv")[0]["date"], "2026-09-12")

    def test_dry_run_writes_nothing(self):
        d = make_dir()
        summary, _ = saisie.run([write_input(d, self.TEXT)], d, dry_run=True)
        self.assertIn("rien écrit", summary)
        self.assertEqual(read(d, "matches.csv"), [])

    def test_warns_when_a_team_plays_twice_in_a_matchday(self):
        d = make_dir()
        _, warns = saisie.run([write_input(d, "journee 1\ndate 2026-09-12\nAlpha - Beta\nAlpha - Gamma\n")], d)
        self.assertTrue(any("Équipe Alpha joue 2 fois" in w for w in warns))

    def test_csv_calendar_with_aliases_and_semicolon_free_names(self):
        d = make_dir()
        cal = d / "cal.csv"
        cal.write_text("Journée,Date,Domicile,Extérieur\n1,12/09/2026,alpha,Équipe Beta\n1,12/09/2026,gam,DELTA\n", encoding="utf-8")
        summary, _ = saisie.run([cal], d)
        self.assertIn("2 ajouté(s)", summary)
        self.assertEqual([(m["home"], m["away"], m["date"]) for m in read(d, "matches.csv")],
                         [("alpha", "beta", "2026-09-12"), ("gamma", "delta", "2026-09-12")])

    def test_csv_calendar_errors(self):
        d = make_dir()
        cal = d / "cal.csv"
        cal.write_text("journee,date,domicile\n1,2026-09-12,alpha\n", encoding="utf-8")
        with self.assertRaisesRegex(build.DataError, "colonnes manquantes"):
            saisie.run([cal], d)
        cal.write_text("journee,date,domicile,exterieur,score_dom,score_ext\nx,2026-09-12,alpha,beta,,\n1,2026-09-12,alpha,beta,1,\n", encoding="utf-8")
        with self.assertRaisesRegex(build.DataError, "2 erreur"):
            saisie.run([cal], d)

    def test_templates_are_valid(self):
        d = make_dir()
        (d / "teams.csv").write_text("id,name,short,city,color\n" + "".join(
            f"{i},Équipe {n},{n[:3].upper()},V,#11111{k}\n" for k, (i, n) in enumerate(
                [("a", "Alpha"), ("b", "Beta"), ("c", "Gamma"), ("d", "Delta"), ("e", "Epsilon"), ("z", "Zeta"), ("h", "Eta"), ("t", "Theta")])), encoding="utf-8")
        saisie.run([ROOT / "templates" / "journee.txt", ROOT / "templates" / "calendrier.csv"], d)


class InitRealTest(unittest.TestCase):
    def test_make_teams_unique_ids_and_shorts(self):
        rows = init_real.make_teams(["Équipe Alpha", "Équipe Alpine", "Équipe Beta", "Équipe Alpha 2"])
        self.assertEqual(len({r[0] for r in rows}), 4)
        self.assertEqual(len({r[2] for r in rows}), 4)
        self.assertTrue(all(build.ID_RE.match(r[0]) for r in rows))
        self.assertEqual(rows[0][0], "equipe-alpha")
        with self.assertRaises(build.DataError):
            init_real.make_teams(["Seule"])
        with self.assertRaises(build.DataError):
            init_real.make_teams(["Équipe A", "equipe a"])

    def test_city_in_parentheses_and_readable_short_codes(self):
        rows = init_real.make_teams(["ASC HLM (Dakar)", "ASC Jaraaf", "ASC La Linguère (Saint-Louis)", "US Gorée", "AS Pikine",
                                     "Stade de Mbour", "Dakar Sacré-Cœur", "Diambars de Saly", "ASC Jaraaf Club"])
        by = {r[1]: r for r in rows}
        self.assertEqual((by["ASC HLM"][3], by["ASC HLM"][2]), ("Dakar", "HLM"))
        self.assertEqual(by["ASC La Linguère"][3], "Saint-Louis")
        self.assertEqual(by["ASC Jaraaf"][3], "")
        self.assertEqual([by[n][2] for n in ("ASC La Linguère", "US Gorée", "AS Pikine", "Stade de Mbour", "Diambars de Saly")],
                         ["LIN", "GOR", "PIK", "MBO", "DIA"])
        self.assertEqual(by["Dakar Sacré-Cœur"][2], "SAC")
        self.assertEqual(init_real.short_code("Dakar FC"), "DAK")  # seul mot distinctif : repli sur le nom complet
        self.assertEqual(len({r[2] for r in rows}), len(rows), "sigles uniques même en cas de collision")
        self.assertEqual(by["ASC Jaraaf"][2], "JAR")  # 1er servi ; « ASC Jaraaf Club » reçoit un sigle de repli distinct

    def test_refuses_real_data_without_force_and_does_nothing_without_oui(self):
        d = make_dir("1,2026-09-12,alpha,beta,1,0\n")
        args = ["--competition", "C", "--season", "S", "--equipes", "A1; B1", "--oui", "--data-dir", str(d)]
        self.assertEqual(init_real.main(args), 1)
        self.assertEqual(len(read(d, "matches.csv")), 1)  # intact
        (d / "meta.json").write_text(json.dumps({"demo": True}), encoding="utf-8")
        self.assertEqual(init_real.main([a for a in args if a != "--oui"]), 0)
        self.assertEqual(len(read(d, "matches.csv")), 1)  # sans --oui, rien d'écrit

    def test_init_from_demo(self):
        d = make_dir("1,2026-09-12,alpha,beta,1,0\n")
        (d / "meta.json").write_text(json.dumps({"demo": True}), encoding="utf-8")
        code = init_real.main(["--competition", "Ligue Test", "--season", "2026-27", "--source", "Source X",
                               "--equipes", "Équipe Un; Équipe Deux; Équipe Trois", "--oui", "--data-dir", str(d)])
        self.assertEqual(code, 0)
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["demo"], meta["competition"], meta["source"]), (False, "Ligue Test", "Source X"))
        self.assertEqual(read(d, "matches.csv"), [])
        self.assertEqual([t["id"] for t in read(d, "teams.csv")], ["equipe-un", "equipe-deux", "equipe-trois"])
        # le jeu de données obtenu est valide pour build
        out = build.build(d / "teams.csv", d / "matches.csv", d / "meta.json", d / "goals.csv")
        self.assertEqual((len(out["teams"]), out["stats"]["played"], out["meta"]["demo"]), (3, 0, False))

    def test_make_demo_refuses_real_data(self):
        import subprocess
        d = ROOT / "data" / "meta.json"
        original = d.read_text(encoding="utf-8")
        try:
            d.write_text(json.dumps({"demo": False}), encoding="utf-8")
            r = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_demo.py")], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("Refus", r.stderr + r.stdout)
        finally:
            d.write_text(original, encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
