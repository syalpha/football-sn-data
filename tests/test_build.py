import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build  # noqa: E402

TEAMS = {
    "a": {"name": "Alpha", "short": "ALP", "city": "X", "color": "#111111"},
    "b": {"name": "Beta", "short": "BET", "city": "Y", "color": "#222222"},
    "c": {"name": "Gamma", "short": "GAM", "city": "Z", "color": "#333333"},
}


def m(md, home, away, hg, ag, d="2026-01-01"):
    return {"matchday": md, "date": d, "home": home, "away": away,
            "hg": hg, "ag": ag, "played": hg is not None}


class StandingsTest(unittest.TestCase):
    def test_points_and_goal_difference(self):
        rows = build.compute_standings(TEAMS, [m(1, "a", "b", 2, 0), m(2, "b", "c", 1, 1), m(3, "c", "a", 0, 3)])
        by = {r["team"]: r for r in rows}
        self.assertEqual((by["a"]["pts"], by["a"]["gd"], by["a"]["p"]), (6, 5, 2))
        self.assertEqual((by["b"]["pts"], by["b"]["d"]), (1, 1))
        # b : -2 de différence de buts, c : -3 -> b devant c à points égaux (1 pt chacun)
        self.assertEqual([r["team"] for r in rows], ["a", "b", "c"])

    def test_tiebreak_goal_difference_then_goals_for(self):
        # b et c : 3 pts chacun ; b a une meilleure différence de buts
        rows = build.compute_standings(TEAMS, [m(1, "b", "a", 3, 0), m(1, "c", "a", 1, 0)])
        self.assertEqual([r["team"] for r in rows][:2], ["b", "c"])

    def test_unplayed_matches_ignored(self):
        rows = build.compute_standings(TEAMS, [m(1, "a", "b", None, None)])
        self.assertTrue(all(r["p"] == 0 and r["pts"] == 0 for r in rows))

    def test_form_keeps_last_five(self):
        ms = [m(i, "a", "b", 1, 0, f"2026-01-{i:02d}") for i in range(1, 8)]
        a = next(r for r in build.compute_standings(TEAMS, ms) if r["team"] == "a")
        self.assertEqual(a["form"], ["W"] * 5)

    def test_rank_history_follows_matchdays(self):
        h = build.rank_history(TEAMS, [m(1, "a", "b", 1, 0), m(2, "b", "c", 4, 0), m(3, "a", "c", None, None)])
        self.assertEqual(h["matchdays"], [1, 2])
        self.assertEqual(h["ranks"]["a"][0], 1)
        self.assertEqual(len(h["ranks"]["c"]), 2)


class ValidationTest(unittest.TestCase):
    def write(self, text):
        d = tempfile.mkdtemp()
        p = Path(d) / "matches.csv"
        p.write_text("matchday,date,home,away,home_goals,away_goals\n" + text, encoding="utf-8")
        return p

    def test_valid_file_with_upcoming_match(self):
        ms = build.load_matches(TEAMS, self.write("1,2026-01-01,a,b,2,1\n2,2026-01-08,b,c,,\n"))
        self.assertEqual([x["played"] for x in ms], [True, False])

    def test_rejects_unknown_team(self):
        with self.assertRaisesRegex(build.DataError, "inconnue"):
            build.load_matches(TEAMS, self.write("1,2026-01-01,a,zzz,1,0\n"))

    def test_rejects_half_score(self):
        with self.assertRaisesRegex(build.DataError, "incomplet"):
            build.load_matches(TEAMS, self.write("1,2026-01-01,a,b,1,\n"))

    def test_rejects_bad_date_and_self_match_and_duplicate(self):
        with self.assertRaisesRegex(build.DataError, "date invalide"):
            build.load_matches(TEAMS, self.write("1,01/01/2026,a,b,1,0\n"))
        with self.assertRaisesRegex(build.DataError, "elle-même"):
            build.load_matches(TEAMS, self.write("1,2026-01-01,a,a,1,0\n"))
        with self.assertRaisesRegex(build.DataError, "double"):
            build.load_matches(TEAMS, self.write("1,2026-01-01,a,b,1,0\n1,2026-01-01,a,b,2,0\n"))


def g(team, player, minute="", assist="", kind="", md=1, home="a", away="b"):
    return {"matchday": md, "home": home, "away": away, "team": team, "player": player,
            "minute": minute, "assist": assist, "type": kind}


class ScorersTest(unittest.TestCase):
    def test_goals_assists_penalties_and_own_goals(self):
        goals = [g("a", "Moussa", "10", "Pape"), g("a", "Moussa", "50", kind="pen"),
                 g("a", "Pape", "70", "Moussa"), g("b", "Omar", "80"), g("b", "Moussa", "85", kind="og")]
        scorers, assisters = build.compute_scorers(goals)
        by = {(p["team"], p["player"]): p for p in scorers}
        self.assertEqual((by[("a", "Moussa")]["goals"], by[("a", "Moussa")]["pens"], by[("a", "Moussa")]["assists"]), (2, 1, 1))
        self.assertNotIn(("b", "Moussa"), by, "un csc ne compte pas comme but du joueur")
        self.assertEqual(scorers[0]["player"], "Moussa")
        self.assertEqual(assisters[0]["assists"], 1)

    def test_ranks_are_independent_between_lists_and_ties_share_rank(self):
        goals = [g("a", "X"), g("a", "X"), g("a", "Y"), g("b", "Z"), g("a", "W", assist="Y"), g("a", "W", assist="Y")]
        scorers, assisters = build.compute_scorers(goals)
        top = {p["player"]: p["rank"] for p in scorers}
        self.assertEqual(top["X"], 1)   # 2 buts
        self.assertEqual(top["W"], 1)   # 2 buts, 0 penalty, 0 passe -> ex æquo avec X
        self.assertEqual(top["Y"], 3)   # 1 but (Y a 2 passes mais il est classé sur les buts)
        self.assertEqual(assisters[0]["player"], "Y")
        self.assertEqual(assisters[0]["rank"], 1)
        self.assertEqual(top["Y"], 3, "le classement des passeurs ne doit pas écraser celui des buteurs")

    def test_attach_goals_sorted_by_minute(self):
        ms = [m(1, "a", "b", 2, 1)]
        build.attach_goals(ms, [g("a", "P", "90+2"), g("b", "Q", "12"), g("a", "R", "45")])
        self.assertEqual([x["player"] for x in ms[0]["goals"]], ["Q", "R", "P"])


class GoalsValidationTest(unittest.TestCase):
    MATCHES = [m(1, "a", "b", 2, 1), m(2, "b", "c", None, None)]

    def load(self, text):
        d = tempfile.mkdtemp()
        p = Path(d) / "goals.csv"
        p.write_text("matchday,home,away,team,player,minute,assist,type\n" + text, encoding="utf-8")
        return build.load_goals(self.MATCHES, p)

    def test_missing_file_is_ok(self):
        self.assertEqual(build.load_goals(self.MATCHES, Path(tempfile.mkdtemp()) / "nope.csv"), [])

    def test_valid_partial_goals(self):
        self.assertEqual(len(self.load("1,a,b,a,Moussa,10,,\n")), 1)  # 1 but sur 2 : partiel autorisé

    def test_rejections(self):
        cases = {
            "1,a,b,a,Moussa,10,,\n1,a,b,a,Pape,20,,\n1,a,b,a,Omar,30,,\n": "score",     # trop de buts
            "1,a,c,a,Moussa,10,,\n": "aucun match",
            "2,b,c,b,Moussa,10,,\n": "pas encore de score",
            "1,a,b,c,Moussa,10,,\n": "ne joue pas",
            "1,a,b,a,,10,,\n": "buteur manquant",
            "1,a,b,a,Moussa,10,,xx\n": "type invalide",
            "1,a,b,a,Moussa,abc,,\n": "minute invalide",
            "1,a,b,a,Moussa,10,Pape,pen\n": "passeur",
            "1,a,b,a,Moussa,10,Moussa,\n": "passeur",
        }
        for text, msg in cases.items():
            with self.subTest(text=text), self.assertRaisesRegex(build.DataError, msg):
                self.load(text)


class FullBuildTest(unittest.TestCase):
    def test_repo_data_builds(self):
        out = build.build()
        self.assertEqual(len(out["standings"]), len(out["teams"]))
        self.assertEqual(sum(r["pts"] for r in out["standings"]) > 0, out["stats"]["played"] > 0)
        self.assertEqual(sum(r["gf"] for r in out["standings"]), sum(r["ga"] for r in out["standings"]))


if __name__ == "__main__":
    unittest.main()
