#!/usr/bin/env python3
"""Génère data/matches.csv et data/goals.csv avec des résultats FICTIFS (démo uniquement).

Round-robin aller-retour entre les équipes de data/teams.csv ; les `PLAYED`
premières journées reçoivent un score, les suivantes restent à jouer.
"""
import csv
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAYED = 10
START = date(2026, 9, 12)  # un samedi
SEED = 2026

# Noms inventés par tirage aléatoire (prénom + nom courants) : toute ressemblance avec un joueur réel est fortuite.
FIRST = ["Ablaye", "Moussa", "Ibrahima", "Cheikh", "Mamadou", "Pape", "Seydou", "Alioune", "Boubacar", "Abdou",
         "Omar", "Lamine", "Babacar", "Modou", "Saliou", "Assane", "Mbaye", "Demba", "Souleymane", "Malick",
         "Ousmane", "Samba", "Birame", "Daouda", "Matar", "Idy", "Fallou", "Thierno", "Khalifa", "Bamba",
         "Ismaïla", "Tidiane", "Gora", "Aliou", "Youssou", "Mor", "Djibril", "Yaya", "Amadou", "Elhadji",
         "Massamba", "Serigne", "Abdoulaye", "Diaga", "Bocar", "Sidy", "Moustapha", "Latyr"]
LAST = ["Ndiaye", "Diop", "Fall", "Sarr", "Faye", "Sow", "Ba", "Diallo", "Mbaye", "Gueye",
        "Thiam", "Cissé", "Seck", "Sène", "Badji", "Diouf", "Ndao", "Kane", "Camara", "Coly",
        "Sy", "Niang", "Mendy", "Dione", "Tine", "Bâ", "Samb", "Lô", "Wade", "Sané",
        "Diagne", "Gomis", "Sagna", "Dramé", "Ndour", "Toure", "Keita", "Bassène", "Manga", "Sonko"]
WEIGHTS = [6, 4, 2.5, 1.5, 1, 0.5]  # un buteur vedette, des compléments


def poisson(rng, lam):
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def round_robin(ids):
    """Méthode du cercle : liste de journées, chacune une liste de (dom, ext)."""
    ids = list(ids)
    if len(ids) % 2:
        ids.append(None)
    n = len(ids)
    rounds = []
    for r in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = ids[i], ids[n - 1 - i]
            if a is None or b is None:
                continue
            pairs.append((a, b) if (r + i) % 2 == 0 else (b, a))
        rounds.append(pairs)
        ids = [ids[0]] + [ids[-1]] + ids[1:-1]
    return rounds


def make_goals(rng, teams, played):
    """Répartit les buts de chaque match entre les joueurs fictifs des deux équipes."""
    names = rng.sample([f"{f} {l}" for f in FIRST for l in LAST], len(teams) * len(WEIGHTS))
    roster = {t: names[i * len(WEIGHTS):(i + 1) * len(WEIGHTS)] for i, t in enumerate(teams)}
    rows = []
    for md, home, away, hg, ag in played:
        evs = []
        for team, other, n in ((home, away, hg), (away, home, ag)):
            for _ in range(n):
                kind = rng.random()
                minute = rng.randint(1, 90)
                if kind < 0.04:  # csc : crédité à `team`, marqué par un joueur adverse
                    evs.append((minute, team, rng.choice(roster[other]), "", "og"))
                elif kind < 0.14:
                    evs.append((minute, team, rng.choices(roster[team], WEIGHTS)[0], "", "pen"))
                else:
                    scorer = rng.choices(roster[team], WEIGHTS)[0]
                    assist = ""
                    if rng.random() < 0.6:
                        assist = rng.choice([p for p in roster[team] if p != scorer])
                    evs.append((minute, team, scorer, assist, ""))
        for minute, team, player, assist, kind in sorted(evs):
            rows.append([md, home, away, team, player, minute, assist, kind])
    return rows


def main():
    meta = ROOT / "data" / "meta.json"
    if meta.exists() and not json.loads(meta.read_text(encoding="utf-8")).get("demo", False):
        raise SystemExit("Refus : data/meta.json indique des données réelles (demo=false). "
                         "make_demo.py écraserait vos matchs et vos buts.")
    rng = random.Random(SEED)
    with open(ROOT / "data" / "teams.csv", encoding="utf-8", newline="") as f:
        ids = [row["id"] for row in csv.DictReader(f)]
    strength = {t: rng.uniform(0.75, 1.45) for t in ids}

    first_leg = round_robin(ids)
    second_leg = [[(b, a) for a, b in rnd] for rnd in first_leg]
    rows, played = [], []
    for md, pairs in enumerate(first_leg + second_leg, start=1):
        day = START + timedelta(days=7 * (md - 1))
        for home, away in pairs:
            hg = ag = ""
            if md <= PLAYED:
                hg = poisson(rng, 1.25 * strength[home] / strength[away] ** 0.5 * 1.1)
                ag = poisson(rng, 1.0 * strength[away] / strength[home] ** 0.5)
                played.append((md, home, away, hg, ag))
            rows.append([md, day.isoformat(), home, away, hg, ag])

    out = ROOT / "data" / "matches.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["matchday", "date", "home", "away", "home_goals", "away_goals"])
        w.writerows(rows)
    print(f"{len(rows)} matchs écrits dans {out}")

    goals = make_goals(random.Random(SEED + 1), ids, played)
    out = ROOT / "data" / "goals.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["matchday", "home", "away", "team", "player", "minute", "assist", "type"])
        w.writerows(goals)
    print(f"{len(goals)} buts écrits dans {out}")


if __name__ == "__main__":
    main()
