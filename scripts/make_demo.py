#!/usr/bin/env python3
"""Génère data/matches.csv avec des résultats FICTIFS (démo uniquement).

Round-robin aller-retour entre les équipes de data/teams.csv ; les `PLAYED`
premières journées reçoivent un score, les suivantes restent à jouer.
"""
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAYED = 10
START = date(2026, 9, 12)  # un samedi
SEED = 2026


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


def main():
    rng = random.Random(SEED)
    with open(ROOT / "data" / "teams.csv", encoding="utf-8", newline="") as f:
        ids = [row["id"] for row in csv.DictReader(f)]
    strength = {t: rng.uniform(0.75, 1.45) for t in ids}

    first_leg = round_robin(ids)
    second_leg = [[(b, a) for a, b in rnd] for rnd in first_leg]
    rows = []
    for md, pairs in enumerate(first_leg + second_leg, start=1):
        day = START + timedelta(days=7 * (md - 1))
        for home, away in pairs:
            hg = ag = ""
            if md <= PLAYED:
                hg = poisson(rng, 1.25 * strength[home] / strength[away] ** 0.5 * 1.1)
                ag = poisson(rng, 1.0 * strength[away] / strength[home] ** 0.5)
            rows.append([md, day.isoformat(), home, away, hg, ag])

    out = ROOT / "data" / "matches.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["matchday", "date", "home", "away", "home_goals", "away_goals"])
        w.writerows(rows)
    print(f"{len(rows)} matchs écrits dans {out}")


if __name__ == "__main__":
    main()
