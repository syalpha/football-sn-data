#!/usr/bin/env python3
"""Lit data/*.csv + data/meta.json et produit site/data.json (classement, stats...).

Usage : python3 scripts/build.py
Aucune dépendance externe (bibliothèque standard uniquement).
"""
import csv
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "site" / "data.json"
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
ID_RE = re.compile(r"^[a-z0-9_-]+$")  # sert dans les liens (#joueur=..., #compare=a~b)
MINUTE_RE = re.compile(r"^\d{1,3}(\+\d{1,2})?$")
GOAL_TYPES = {"", "pen", "og"}  # normal, penalty, csc (contre son camp)


class DataError(Exception):
    pass


def read_csv(path, required):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in required if c not in (reader.fieldnames or [])]
        if missing:
            raise DataError(f"{path.name}: colonnes manquantes {missing}")
        return [
            {k: (v or "").strip() for k, v in row.items()}
            for row in reader
            if any((v or "").strip() for v in row.values())
        ]


def load_teams(path=DATA / "teams.csv"):
    teams = {}
    for i, row in enumerate(read_csv(path, ["id", "name", "short", "city", "color"]), start=2):
        if not ID_RE.match(row["id"]):
            raise DataError(f"teams.csv ligne {i}: id invalide {row['id']!r} (minuscules, chiffres, - et _ uniquement)")
        if row["id"] in teams:
            raise DataError(f"teams.csv ligne {i}: id vide ou en double ({row['id']!r})")
        if not COLOR_RE.match(row["color"]):
            raise DataError(f"teams.csv ligne {i}: couleur invalide {row['color']!r} (attendu #rrggbb)")
        teams[row["id"]] = {k: row[k] for k in ("name", "short", "city", "color")}
    if len(teams) < 2:
        raise DataError("teams.csv: au moins 2 équipes requises")
    return teams


LOGO_EXT = ("svg", "png", "webp", "jpg", "jpeg")
LOGOS = ROOT / "site" / "logos"


def find_logos(teams, logos_dir=LOGOS):
    """Ajoute à chaque équipe « logo » : chemin relatif à site/ du fichier logos/<id>.<ext> s'il existe, sinon ''."""
    for tid, t in teams.items():
        t["logo"] = ""
        for ext in LOGO_EXT:
            if (Path(logos_dir) / f"{tid}.{ext}").is_file():
                t["logo"] = f"logos/{tid}.{ext}"
                break
    return teams


def load_matches(teams, path=DATA / "matches.csv"):
    cols = ["matchday", "date", "home", "away", "home_goals", "away_goals"]
    matches = []
    for i, row in enumerate(read_csv(path, cols), start=2):
        where = f"matches.csv ligne {i}"
        try:
            md = int(row["matchday"])
        except ValueError:
            raise DataError(f"{where}: journée invalide {row['matchday']!r}")
        if md < 1:
            raise DataError(f"{where}: la journée doit être >= 1")
        try:
            date.fromisoformat(row["date"])
        except ValueError:
            raise DataError(f"{where}: date invalide {row['date']!r} (attendu AAAA-MM-JJ)")
        for side in ("home", "away"):
            if row[side] not in teams:
                raise DataError(f"{where}: équipe inconnue {row[side]!r}")
        if row["home"] == row["away"]:
            raise DataError(f"{where}: une équipe ne peut pas jouer contre elle-même")
        hg, ag = row["home_goals"], row["away_goals"]
        if (hg == "") != (ag == ""):
            raise DataError(f"{where}: score incomplet (les deux buts ou aucun)")
        if hg == "":
            hg = ag = None
        else:
            try:
                hg, ag = int(hg), int(ag)
            except ValueError:
                raise DataError(f"{where}: score invalide {row['home_goals']!r}-{row['away_goals']!r}")
            if hg < 0 or ag < 0:
                raise DataError(f"{where}: score négatif")
        matches.append({
            "matchday": md, "date": row["date"], "home": row["home"], "away": row["away"],
            "hg": hg, "ag": ag, "played": hg is not None,
        })
    seen = set()
    for m in matches:
        key = (m["matchday"], m["home"], m["away"])
        if key in seen:
            raise DataError(f"matches.csv: match en double {key}")
        seen.add(key)
    matches.sort(key=lambda m: (m["matchday"], m["date"], m["home"]))
    return matches


def minute_key(minute):
    if not minute:
        return 999
    base, _, extra = minute.partition("+")
    return int(base) * 100 + (int(extra) if extra else 0)


def load_goals(matches, path=DATA / "goals.csv"):
    """Lit les buts (fichier optionnel). Colonnes : matchday,home,away,team,player,minute,assist,type.

    `team` = équipe à laquelle le but est crédité. Pour un csc (`type=og`), `player` est
    le joueur de l'équipe adverse. Les buts peuvent être partiels (jamais plus que le score).
    """
    path = Path(path)
    if not path.exists():
        return []
    cols = ["matchday", "home", "away", "team", "player", "minute", "assist", "type"]
    by_key = {(m["matchday"], m["home"], m["away"]): m for m in matches}
    goals, counts = [], {}
    for i, row in enumerate(read_csv(path, cols), start=2):
        where = f"goals.csv ligne {i}"
        try:
            key = (int(row["matchday"]), row["home"], row["away"])
        except ValueError:
            raise DataError(f"{where}: journée invalide {row['matchday']!r}")
        m = by_key.get(key)
        if m is None:
            raise DataError(f"{where}: aucun match {key[1]}-{key[2]} à la journée {key[0]}")
        if not m["played"]:
            raise DataError(f"{where}: le match {key[1]}-{key[2]} (J{key[0]}) n'a pas encore de score")
        if row["team"] not in (m["home"], m["away"]):
            raise DataError(f"{where}: l'équipe {row['team']!r} ne joue pas ce match")
        row["player"] = " ".join(row["player"].split())
        row["assist"] = " ".join(row["assist"].split())
        if not row["player"]:
            raise DataError(f"{where}: nom du buteur manquant")
        if row["type"] not in GOAL_TYPES:
            raise DataError(f"{where}: type invalide {row['type']!r} (vide, pen ou og)")
        if row["minute"] and not MINUTE_RE.match(row["minute"]):
            raise DataError(f"{where}: minute invalide {row['minute']!r} (ex. 23 ou 90+2)")
        if row["assist"] and row["type"]:
            raise DataError(f"{where}: pas de passeur sur un penalty ou un csc")
        if row["assist"] and row["assist"] == row["player"]:
            raise DataError(f"{where}: le passeur ne peut pas être le buteur")
        counts[(key, row["team"])] = counts.get((key, row["team"]), 0) + 1
        goals.append({"matchday": key[0], "home": key[1], "away": key[2], "team": row["team"],
                      "player": row["player"], "minute": row["minute"],
                      "assist": row["assist"], "type": row["type"]})
    check_name_spelling(goals, by_key)
    for (key, team), n in counts.items():
        m = by_key[key]
        allowed = m["hg"] if team == m["home"] else m["ag"]
        if n > allowed:
            raise DataError(f"goals.csv: {n} buts renseignés pour {team} dans {key[1]}-{key[2]} (J{key[0]}) "
                            f"mais le score n'en compte que {allowed}")
    return goals


def fold(text):
    """Clé de comparaison : sans accents, sans casse."""
    text = text.replace("œ", "oe").replace("Œ", "OE").replace("æ", "ae").replace("Æ", "AE")  # ligatures : « Cœur » = « Coeur »
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


def player_team(g):
    """Équipe du joueur : pour un csc, le buteur joue dans l'équipe adverse de celle qui reçoit le but."""
    if g["type"] == "og":
        return g["away"] if g["team"] == g["home"] else g["home"]
    return g["team"]


def check_name_spelling(goals, by_key=None):
    """Refuse deux graphies d'un même nom dans une équipe (« Saliou Ba » / « saliou ba ») :
    elles créeraient deux joueurs distincts sans qu'on s'en rende compte."""
    seen = {}
    for g in goals:
        names = [(player_team(g), g["player"])]
        if g["assist"]:
            names.append((g["team"], g["assist"]))
        for team, name in names:
            variants = seen.setdefault((team, fold(name)), set())
            variants.add(name)
            if len(variants) > 1:
                a, b = sorted(variants)[:2]
                raise DataError(f"goals.csv: graphies différentes pour un même joueur de {team} : {a!r} et {b!r}")


def attach_goals(matches, goals):
    """Ajoute à chaque match la liste de ses buts, triée par minute."""
    index = {}
    for g in goals:
        index.setdefault((g["matchday"], g["home"], g["away"]), []).append(g)
    for m in matches:
        evs = sorted(index.get((m["matchday"], m["home"], m["away"]), []), key=lambda g: minute_key(g["minute"]))
        m["goals"] = [{k: g[k] for k in ("team", "player", "minute", "assist", "type")} for g in evs]


def rank_by(items, key):
    """Rang « compétition » : les ex æquo partagent le même rang."""
    items = sorted((dict(it) for it in items), key=key)  # copies : un joueur peut figurer dans 2 classements
    prev, rank = None, 0
    for pos, it in enumerate(items, start=1):
        k = key(it)[:-1]  # le dernier élément du tuple est le nom : simple départage d'affichage
        if k != prev:
            rank, prev = pos, k
        it["rank"] = rank
    return items


def compute_scorers(goals):
    players = {}

    def get(team, name):
        return players.setdefault((team, name), {"player": name, "team": team, "goals": 0, "pens": 0, "assists": 0})

    for g in goals:
        if g["type"] != "og":
            p = get(g["team"], g["player"])
            p["goals"] += 1
            p["pens"] += g["type"] == "pen"
        if g["assist"]:
            get(g["team"], g["assist"])["assists"] += 1
    scorers = rank_by([p for p in players.values() if p["goals"]],
                      lambda p: (-p["goals"], p["pens"], -p["assists"], p["player"]))
    assisters = rank_by([p for p in players.values() if p["assists"]],
                        lambda p: (-p["assists"], -p["goals"], p["player"]))
    return scorers, assisters


def slugify(text):
    text = fold(text)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") or "joueur"


def compute_players(teams, matches, goals, scorers, assisters):
    """Un profil par joueur : totaux, rangs, journal des buts/passes/csc, matchs avec but et meilleure série."""
    by_key = {(m["matchday"], m["home"], m["away"]): m for m in matches}
    players = {}

    def get(team, name):
        if (team, name) not in players:
            players[(team, name)] = {"id": f"{team}-{slugify(name)}", "player": name, "team": team, "goals": 0,
                                     "pens": 0, "assists": 0, "own_goals": 0, "log": []}
        return players[(team, name)]

    def entry(g, kind, **extra):
        m = by_key[(g["matchday"], g["home"], g["away"])]
        return {"matchday": g["matchday"], "date": m["date"], "kind": kind, "minute": g["minute"], **extra}

    for g in sorted(goals, key=lambda g: (g["matchday"], minute_key(g["minute"]))):
        m = by_key[(g["matchday"], g["home"], g["away"])]
        credited = g["team"]
        opp = m["away"] if credited == m["home"] else m["home"]
        mine, theirs = (m["hg"], m["ag"]) if credited == m["home"] else (m["ag"], m["hg"])
        if g["type"] == "og":
            p = get(opp, g["player"])
            p["own_goals"] += 1
            # vue du joueur : son équipe est `opp`, l'adversaire est l'équipe créditée
            p["log"].append(entry(g, "og", opponent=credited, venue="home" if opp == m["home"] else "away",
                                  score=f"{theirs}-{mine}"))
            continue
        p = get(credited, g["player"])
        p["goals"] += 1
        p["pens"] += g["type"] == "pen"
        venue = "home" if credited == m["home"] else "away"
        p["log"].append(entry(g, "goal", opponent=opp, venue=venue, score=f"{mine}-{theirs}",
                              pen=g["type"] == "pen", assist=g["assist"]))
        if g["assist"]:
            a = get(credited, g["assist"])
            a["assists"] += 1
            a["log"].append(entry(g, "assist", opponent=opp, venue=venue, score=f"{mine}-{theirs}", scorer=g["player"]))

    # matchs avec but + meilleure série (matchs consécutifs de l'équipe, dans l'ordre du calendrier)
    team_matches = {t: sorted((m for m in matches if m["played"] and t in (m["home"], m["away"])),
                              key=lambda m: (m["matchday"], m["date"])) for t in teams}
    for (team, _name), p in players.items():
        scored = {e["matchday"] for e in p["log"] if e["kind"] == "goal"}
        p["matches_scored"] = len(scored)
        best = run = 0
        for m in team_matches[team]:
            run = run + 1 if m["matchday"] in scored else 0
            best = max(best, run)
        p["best_streak"] = best
        p["contributions"] = p["goals"] + p["assists"]
        p["log"].sort(key=lambda e: (e["matchday"], minute_key(e["minute"]), e["kind"]))

    scorer_rank = {(x["team"], x["player"]): x["rank"] for x in scorers}
    assist_rank = {(x["team"], x["player"]): x["rank"] for x in assisters}
    out = []
    for (team, name), p in players.items():
        p["scorer_rank"] = scorer_rank.get((team, name))
        p["assist_rank"] = assist_rank.get((team, name))
        out.append(p)
    out.sort(key=lambda p: (-p["goals"], -p["assists"], p["player"], p["team"]))
    return out


def empty_row(team):
    return {"team": team, "p": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "gd": 0, "pts": 0, "form": []}


def compute_standings(teams, matches):
    """Classement : points, différence de buts, buts marqués, puis ordre alphabétique."""
    rows = {t: empty_row(t) for t in teams}
    for m in sorted((m for m in matches if m["played"]), key=lambda m: (m["date"], m["matchday"])):
        for team, gf, ga in ((m["home"], m["hg"], m["ag"]), (m["away"], m["ag"], m["hg"])):
            r = rows[team]
            r["p"] += 1
            r["gf"] += gf
            r["ga"] += ga
            r["gd"] = r["gf"] - r["ga"]
            res = "W" if gf > ga else "D" if gf == ga else "L"
            r[{"W": "w", "D": "d", "L": "l"}[res]] += 1
            r["pts"] += {"W": 3, "D": 1, "L": 0}[res]
            r["form"].append(res)
    ordered = sorted(rows.values(), key=lambda r: (-r["pts"], -r["gd"], -r["gf"], teams[r["team"]]["name"]))
    for rank, r in enumerate(ordered, start=1):
        r["rank"] = rank
        r["form"] = r["form"][-5:]
    return ordered


def rank_history(teams, matches):
    """Rang de chaque équipe après chaque journée (cumul des matchs joués jusqu'à cette journée)."""
    played_mds = sorted({m["matchday"] for m in matches if m["played"]})
    history = {t: [] for t in teams}
    for md in played_mds:
        upto = [m for m in matches if m["played"] and m["matchday"] <= md]
        for row in compute_standings(teams, upto):
            history[row["team"]].append(row["rank"])
    return {"matchdays": played_mds, "ranks": history}


def best_streak(flags):
    best = run = 0
    for ok in flags:
        run = run + 1 if ok else 0
        best = max(best, run)
    return best


def compute_team_stats(teams, matches, standings, players):
    """Indicateurs par équipe pour la comparaison : moyennes, domicile/extérieur, séries, meilleur buteur."""
    row = {r["team"]: r for r in standings}
    top_scorer = {}
    for p in players:  # `players` est trié par buts décroissants : le premier de chaque équipe est son meilleur buteur
        if p["goals"] > 0 and p["team"] not in top_scorer:
            top_scorer[p["team"]] = {"id": p["id"], "player": p["player"], "goals": p["goals"]}
    out = {}
    for t in teams:
        games = sorted((m for m in matches if m["played"] and t in (m["home"], m["away"])),
                       key=lambda m: (m["matchday"], m["date"]))
        side = {"home": {"p": 0, "pts": 0, "gf": 0, "ga": 0}, "away": {"p": 0, "pts": 0, "gf": 0, "ga": 0}}
        clean = failed = 0
        biggest = None
        results = []
        for m in games:
            venue = "home" if m["home"] == t else "away"
            gf, ga = (m["hg"], m["ag"]) if venue == "home" else (m["ag"], m["hg"])
            pts = 3 if gf > ga else 1 if gf == ga else 0
            sd = side[venue]
            sd["p"] += 1
            sd["pts"] += pts
            sd["gf"] += gf
            sd["ga"] += ga
            clean += ga == 0
            failed += gf == 0
            results.append((gf, ga))
            if gf > ga and (biggest is None or (gf - ga, gf) > biggest[0]):
                opp = m["away"] if venue == "home" else m["home"]
                biggest = ((gf - ga, gf), {"matchday": m["matchday"], "opponent": opp, "venue": venue, "score": f"{gf}-{ga}"})
        r = row[t]
        n = r["p"]
        out[t] = {
            "rank": r["rank"], "p": n, "w": r["w"], "d": r["d"], "l": r["l"], "gf": r["gf"], "ga": r["ga"],
            "gd": r["gd"], "pts": r["pts"], "form": r["form"],
            "ppm": round(r["pts"] / n, 2) if n else 0,
            "gf_pm": round(r["gf"] / n, 2) if n else 0,
            "ga_pm": round(r["ga"] / n, 2) if n else 0,
            "clean_sheets": clean, "failed_to_score": failed,
            "home": side["home"], "away": side["away"],
            "unbeaten_streak": best_streak(gf >= ga for gf, ga in results),
            "win_streak": best_streak(gf > ga for gf, ga in results),
            "biggest_win": biggest[1] if biggest else None,
            "top_scorer": top_scorer.get(t),
        }
    return out


def compute_stats(teams, matches, standings, goals=()):
    played = [m for m in matches if m["played"]]
    total_goals = sum(m["hg"] + m["ag"] for m in played)
    per_md = {}
    for m in played:
        d = per_md.setdefault(m["matchday"], {"matchday": m["matchday"], "goals": 0, "matches": 0})
        d["goals"] += m["hg"] + m["ag"]
        d["matches"] += 1
    biggest = max(played, key=lambda m: (abs(m["hg"] - m["ag"]), m["hg"] + m["ag"]), default=None)
    n = len(played)
    return {
        "played": n,
        "goals": total_goals,
        "goals_recorded": len(goals),
        "goals_per_match": round(total_goals / n, 2) if n else 0,
        "home_wins_pct": round(100 * sum(m["hg"] > m["ag"] for m in played) / n) if n else 0,
        "draws_pct": round(100 * sum(m["hg"] == m["ag"] for m in played) / n) if n else 0,
        "away_wins_pct": round(100 * sum(m["hg"] < m["ag"] for m in played) / n) if n else 0,
        "goals_per_matchday": [per_md[k] for k in sorted(per_md)],
        "best_attack": [{"team": r["team"], "value": r["gf"], "p": r["p"]}
                        for r in sorted(standings, key=lambda r: (-r["gf"], r["team"]))[:5]],
        "best_defense": [{"team": r["team"], "value": r["ga"], "p": r["p"]}
                         for r in sorted((r for r in standings if r["p"]), key=lambda r: (r["ga"], r["team"]))[:5]],
        "biggest_win": biggest,
    }


def build(teams_path=DATA / "teams.csv", matches_path=DATA / "matches.csv", meta_path=DATA / "meta.json",
          goals_path=DATA / "goals.csv", logos_dir=LOGOS):
    teams = find_logos(load_teams(teams_path), logos_dir)
    matches = load_matches(teams, matches_path)
    goals = load_goals(matches, goals_path)
    attach_goals(matches, goals)
    scorers, assisters = compute_scorers(goals)
    players = compute_players(teams, matches, goals, scorers, assisters)
    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    standings = compute_standings(teams, matches)
    played_mds = [m["matchday"] for m in matches if m["played"]]
    all_mds = sorted({m["matchday"] for m in matches})
    return {
        "meta": {
            "competition": meta.get("competition", ""),
            "season": meta.get("season", ""),
            "demo": bool(meta.get("demo", False)),
            "source": meta.get("source", ""),
            "source_url": meta.get("source_url", ""),
            "source_updated": meta.get("source_updated", ""),
            "extra_sources": [{"label": str(x.get("label", "")), "url": str(x.get("url", ""))}
                              for x in meta.get("extra_sources", []) if isinstance(x, dict) and x.get("label")],
            "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "matchdays": all_mds,
            "current_matchday": max(played_mds) if played_mds else (all_mds[0] if all_mds else 1),
        },
        "teams": teams,
        "standings": standings,
        "matches": matches,
        "rank_history": rank_history(teams, matches),
        "stats": compute_stats(teams, matches, standings, goals),
        "scorers": scorers,
        "assisters": assisters,
        "players": players,
        "team_stats": compute_team_stats(teams, matches, standings, players),
    }


def main():
    try:
        out = build()
    except (DataError, OSError, json.JSONDecodeError) as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    s = out["stats"]
    print(f"OK : {len(out['teams'])} équipes, {s['played']}/{len(out['matches'])} matchs joués, "
          f"{s['goals_recorded']}/{s['goals']} buts détaillés, {len(out['players'])} joueurs -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
