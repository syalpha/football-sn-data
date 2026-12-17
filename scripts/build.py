#!/usr/bin/env python3
"""Lit data/*.csv + data/meta.json et produit site/data.json (classement, stats...).

Usage : python3 scripts/build.py
Aucune dépendance externe (bibliothèque standard uniquement).
"""
import csv
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "site" / "data.json"
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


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
        if not row["id"] or row["id"] in teams:
            raise DataError(f"teams.csv ligne {i}: id vide ou en double ({row['id']!r})")
        if not COLOR_RE.match(row["color"]):
            raise DataError(f"teams.csv ligne {i}: couleur invalide {row['color']!r} (attendu #rrggbb)")
        teams[row["id"]] = {k: row[k] for k in ("name", "short", "city", "color")}
    if len(teams) < 2:
        raise DataError("teams.csv: au moins 2 équipes requises")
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


def compute_stats(teams, matches, standings):
    played = [m for m in matches if m["played"]]
    goals = sum(m["hg"] + m["ag"] for m in played)
    per_md = {}
    for m in played:
        d = per_md.setdefault(m["matchday"], {"matchday": m["matchday"], "goals": 0, "matches": 0})
        d["goals"] += m["hg"] + m["ag"]
        d["matches"] += 1
    biggest = max(played, key=lambda m: (abs(m["hg"] - m["ag"]), m["hg"] + m["ag"]), default=None)
    n = len(played)
    return {
        "played": n,
        "goals": goals,
        "goals_per_match": round(goals / n, 2) if n else 0,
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


def build(teams_path=DATA / "teams.csv", matches_path=DATA / "matches.csv", meta_path=DATA / "meta.json"):
    teams = load_teams(teams_path)
    matches = load_matches(teams, matches_path)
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
            "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "matchdays": all_mds,
            "current_matchday": max(played_mds) if played_mds else (all_mds[0] if all_mds else 1),
        },
        "teams": teams,
        "standings": standings,
        "matches": matches,
        "rank_history": rank_history(teams, matches),
        "stats": compute_stats(teams, matches, standings),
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
    print(f"OK : {len(out['teams'])} équipes, {s['played']}/{len(out['matches'])} matchs joués -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
