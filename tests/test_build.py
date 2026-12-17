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


class PlayersTest(unittest.TestCase):
    MS = [m(1, "a", "b", 3, 1, "2026-01-01"), m(2, "c", "a", 0, 2, "2026-01-08"), m(3, "a", "b", 1, 1, "2026-01-15"),
          m(4, "b", "a", 0, 0, "2026-01-22")]

    def build(self, goals):
        scorers, assisters = build.compute_scorers(goals)
        players = build.compute_players(TEAMS, self.MS, goals, scorers, assisters)
        return {(p["team"], p["player"]): p for p in players}

    def test_totals_log_opponent_venue_and_score(self):
        goals = [g("a", "Moussa", "10", "Pape"), g("a", "Moussa", "55", kind="pen"),
                 g("b", "Omar", "70"), g("a", "Moussa", "30", md=2, home="c", away="a")]
        pl = self.build(goals)
        mou = pl[("a", "Moussa")]
        self.assertEqual((mou["goals"], mou["pens"], mou["contributions"]), (3, 1, 3))
        first = mou["log"][0]
        self.assertEqual((first["matchday"], first["opponent"], first["venue"], first["score"]), (1, "b", "home", "3-1"))
        away = [e for e in mou["log"] if e["matchday"] == 2][0]
        self.assertEqual((away["opponent"], away["venue"], away["score"]), ("c", "away", "2-0"))
        pape = pl[("a", "Pape")]
        self.assertEqual((pape["goals"], pape["assists"]), (0, 1))
        self.assertEqual(pape["log"][0]["scorer"], "Moussa")

    def test_own_goal_is_logged_for_the_opposing_player_only(self):
        # csc de Pape (équipe b) crédité à a dans le match 1 (a 3 - b 1)
        pl = self.build([g("a", "Pape", "40", kind="og")])
        pape = pl[("b", "Pape")]
        self.assertEqual((pape["goals"], pape["own_goals"]), (0, 1))
        e = pape["log"][0]
        self.assertEqual((e["kind"], e["opponent"], e["venue"], e["score"]), ("og", "a", "away", "1-3"))
        self.assertNotIn(("a", "Pape"), pl)

    def test_streak_counts_consecutive_team_matches(self):
        goals = [g("a", "Moussa", md=1), g("a", "Moussa", md=2, home="c", away="a"), g("a", "Moussa", md=4, home="b", away="a")]
        mou = self.build(goals)[("a", "Moussa")]
        # matchs de a : J1, J2, J3, J4 -> marqué en J1, J2, (pas J3), J4
        self.assertEqual((mou["matches_scored"], mou["best_streak"]), (3, 2))

    def test_ranks_attached_and_ids_unique(self):
        goals = [g("a", "Moussa"), g("a", "Moussa"), g("b", "Omar", assist="Zoé")]
        pl = self.build(goals)
        self.assertEqual(pl[("a", "Moussa")]["scorer_rank"], 1)
        self.assertIsNone(pl[("b", "Zoé")]["scorer_rank"])
        self.assertEqual(pl[("b", "Zoé")]["assist_rank"], 1)
        self.assertEqual(len({p["id"] for p in pl.values()}), len(pl))

    def test_slugify_removes_accents(self):
        self.assertEqual(build.slugify("Ismaïla Bâ-Diop"), "ismaila-ba-diop")


class NameSpellingTest(unittest.TestCase):
    MATCHES = [m(1, "a", "b", 3, 1)]

    def load(self, text):
        d = tempfile.mkdtemp()
        p = Path(d) / "goals.csv"
        p.write_text("matchday,home,away,team,player,minute,assist,type\n" + text, encoding="utf-8")
        return build.load_goals(self.MATCHES, p)

    def test_inconsistent_spelling_is_rejected(self):
        with self.assertRaisesRegex(build.DataError, "graphies"):
            self.load("1,a,b,a,Saliou Ba,10,,\n1,a,b,a,saliou ba,20,,\n")
        with self.assertRaisesRegex(build.DataError, "graphies"):
            self.load("1,a,b,a,Ismaila Ba,10,,\n1,a,b,a,Ismaïla Ba,20,,\n")
        with self.assertRaisesRegex(build.DataError, "graphies"):
            self.load("1,a,b,a,Omar Sy,10,,\n1,a,b,a,Pape,20,Omar  sy,\n")

    def test_extra_spaces_are_normalised_and_same_name_in_two_teams_is_fine(self):
        goals = self.load("1,a,b,a,Saliou   Ba,10,,\n1,a,b,b,Saliou Ba,20,,\n")
        self.assertEqual({g["player"] for g in goals}, {"Saliou Ba"})

    def test_own_goal_player_belongs_to_opponent_team(self):
        # même nom dans l'équipe b (csc) et dans l'équipe a : deux joueurs, pas de conflit
        goals = self.load("1,a,b,a,Omar Sy,10,,og\n1,a,b,a,Omar Sy,20,,\n")
        self.assertEqual(len(goals), 2)


class TeamStatsTest(unittest.TestCase):
    MS = [m(1, "a", "b", 3, 0, "2026-01-01"), m(2, "c", "a", 1, 1, "2026-01-08"), m(3, "a", "c", 0, 2, "2026-01-15"),
          m(4, "b", "a", 0, 4, "2026-01-22"), m(5, "a", "b", None, None, "2026-01-29")]

    def stats(self, goals=()):
        standings = build.compute_standings(TEAMS, self.MS)
        scorers, assisters = build.compute_scorers(list(goals))
        players = build.compute_players(TEAMS, self.MS, list(goals), scorers, assisters)
        return build.compute_team_stats(TEAMS, self.MS, standings, players)

    def test_averages_sides_and_clean_sheets(self):
        a = self.stats()["a"]
        self.assertEqual((a["p"], a["pts"], a["gf"], a["ga"]), (4, 7, 8, 3))
        self.assertEqual((a["ppm"], a["gf_pm"], a["ga_pm"]), (1.75, 2.0, 0.75))
        self.assertEqual((a["home"]["p"], a["home"]["pts"], a["home"]["gf"], a["home"]["ga"]), (2, 3, 3, 2))
        self.assertEqual((a["away"]["p"], a["away"]["pts"], a["away"]["gf"], a["away"]["ga"]), (2, 4, 5, 1))
        self.assertEqual((a["clean_sheets"], a["failed_to_score"]), (2, 1))

    def test_streaks_ignore_unplayed_matches(self):
        a = self.stats()["a"]
        # a : V, N, D, V -> invaincu 2 d'affilée (V, N), victoires d'affilée 1
        self.assertEqual((a["unbeaten_streak"], a["win_streak"]), (2, 1))

    def test_biggest_win(self):
        bw = self.stats()["a"]["biggest_win"]
        self.assertEqual((bw["matchday"], bw["opponent"], bw["venue"], bw["score"]), (4, "b", "away", "4-0"))
        self.assertIsNone(self.stats()["b"]["biggest_win"])

    def test_top_scorer_and_team_without_match(self):
        ts = self.stats([g("a", "Moussa"), g("a", "Moussa", md=4, home="b", away="a"), g("a", "Pape")])
        self.assertEqual((ts["a"]["top_scorer"]["player"], ts["a"]["top_scorer"]["goals"]), ("Moussa", 2))
        self.assertIsNone(ts["b"]["top_scorer"])
        empty = build.compute_team_stats(TEAMS, [m(1, "a", "b", None, None)], build.compute_standings(TEAMS, []), [])
        self.assertEqual((empty["c"]["ppm"], empty["c"]["unbeaten_streak"], empty["c"]["biggest_win"]), (0, 0, None))


class TeamIdTest(unittest.TestCase):
    def write(self, ident):
        import csv
        d = tempfile.mkdtemp()
        p = Path(d) / "teams.csv"
        with open(p, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "name", "short", "city", "color"])
            w.writerow([ident, "A", "A", "X", "#111111"])
            w.writerow(["b", "B", "B", "Y", "#222222"])
        return p

    def test_valid_and_invalid_ids(self):
        self.assertEqual(set(build.load_teams(self.write("dak_1-a"))), {"dak_1-a", "b"})
        for bad in ("Dak", "d~k", "d k", "d,k", "é"):
            with self.subTest(bad=bad), self.assertRaisesRegex(build.DataError, "id invalide"):
                build.load_teams(self.write(bad))


class FullBuildTest(unittest.TestCase):
    def test_repo_data_builds(self):
        out = build.build()
        self.assertEqual(len(out["standings"]), len(out["teams"]))
        self.assertEqual(sum(r["pts"] for r in out["standings"]) > 0, out["stats"]["played"] > 0)
        self.assertEqual(sum(r["gf"] for r in out["standings"]), sum(r["ga"] for r in out["standings"]))

    def test_extra_sources_are_exposed_and_malformed_ones_dropped(self):
        d = Path(tempfile.mkdtemp())
        for f in ("teams.csv", "matches.csv", "goals.csv"):
            (d / f).write_text((build.DATA / f).read_text(encoding="utf-8"), encoding="utf-8")
        meta = {"competition": "C", "season": "S", "demo": False,
                "extra_sources": [{"label": "Journée 6 : un journal", "url": "https://exemple.org/a"}, {"url": "x"}, "texte"]}
        (d / "meta.json").write_text(__import__("json").dumps(meta), encoding="utf-8")
        out = build.build(d / "teams.csv", d / "matches.csv", d / "meta.json", d / "goals.csv")
        self.assertEqual(out["meta"]["extra_sources"], [{"label": "Journée 6 : un journal", "url": "https://exemple.org/a"}])

    def test_logos_are_detected_by_team_id(self):
        d = Path(tempfile.mkdtemp())
        (d / "us-goree.png").write_bytes(b"x")
        (d / "ajel.svg").write_bytes(b"x")
        (d / "ajel.png").write_bytes(b"x")   # svg prioritaire
        (d / "inconnu.png").write_bytes(b"x")  # sans équipe : ignoré
        teams = {"us-goree": {}, "ajel": {}, "casa-sports": {}}
        build.find_logos(teams, d)
        self.assertEqual({k: v["logo"] for k, v in teams.items()},
                         {"us-goree": "logos/us-goree.png", "ajel": "logos/ajel.svg", "casa-sports": ""})


if __name__ == "__main__":
    unittest.main()
