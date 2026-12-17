#!/usr/bin/env python3
"""Passe le projet des données de démonstration à une vraie saison.

Usage :
    python3 scripts/init_real.py --competition "Nom du championnat" --season "2026-27" \\
        --source "Fédération / site officiel" --equipes "Équipe A; Équipe B; Équipe C" --oui

Ce que fait le script (uniquement si les données actuelles sont celles de la démo) :
- écrit data/meta.json avec "demo": false et votre source ;
- vide data/matches.csv et data/goals.csv (ne garde que l'en-tête) ;
- remplace data/teams.csv par vos équipes (id, sigle et couleur générés : modifiez-les ensuite si besoin) ;
- régénère site/data.json.
Sans --oui, il montre seulement ce qu'il ferait. Sur de vraies données (demo=false), il refuse sauf --force.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
from build import DataError, fold, slugify  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PALETTE = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#e08a00", "#17becf", "#8c564b", "#e377c2",
           "#7f7f7f", "#bcbd22", "#0b5394", "#a61c00", "#38761d", "#674ea7", "#b45f06", "#134f5c",
           "#cc0000", "#3d85c6", "#6aa84f", "#c27ba0"]


def make_teams(names):
    """[(id, name, short, city, color)] à partir d'une liste de noms ; ids et sigles uniques."""
    names = [" ".join(n.split()) for n in names if n.strip()]
    if len(names) < 2:
        raise DataError("indiquez au moins 2 équipes avec --equipes \"A; B; ...\"")
    if len({fold(n) for n in names}) != len(names):
        raise DataError("deux équipes ont le même nom")
    ids, shorts, rows = set(), set(), []
    for i, name in enumerate(names):
        base = slugify(name)[:20].strip("-") or "equipe"
        tid, k = base, 2
        while tid in ids:
            tid, k = f"{base}-{k}", k + 1
        ids.add(tid)
        letters = "".join(c for c in fold(name) if c.isalnum()).upper()
        short, k = letters[:3] or "EQ", 2
        while short in shorts:
            short, k = f"{letters[:2]}{k}", k + 1
        shorts.add(short)
        rows.append((tid, name, short, "", PALETTE[i % len(PALETTE)]))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description="Initialise une vraie saison à la place de la démo.")
    ap.add_argument("--competition", required=True)
    ap.add_argument("--season", required=True)
    ap.add_argument("--source", default="", help="d'où viennent vos données (affiché dans le README/meta)")
    ap.add_argument("--equipes", default="", help="noms des équipes séparés par des points-virgules")
    ap.add_argument("--oui", action="store_true", help="confirme l'écriture")
    ap.add_argument("--force", action="store_true", help="autorise l'écrasement de données déjà réelles (dangereux)")
    ap.add_argument("--data-dir", default=str(ROOT / "data"))
    args = ap.parse_args(argv)
    data = Path(args.data_dir)
    try:
        meta_path = data / "meta.json"
        current_demo = json.loads(meta_path.read_text(encoding="utf-8")).get("demo", False) if meta_path.exists() else True
        if not current_demo and not args.force:
            raise DataError("data/meta.json indique déjà des données réelles (demo=false) : je ne les écrase pas. "
                            "Ajoutez --force si c'est vraiment voulu (pensez à une sauvegarde).")
        teams = make_teams(args.equipes.split(";")) if args.equipes.strip() else []
    except (DataError, json.JSONDecodeError) as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1

    print(f"Saison : {args.competition} — {args.season} (demo=false)")
    if teams:
        print("Équipes (id / sigle générés automatiquement, à corriger dans data/teams.csv si besoin) :")
        for t in teams:
            print(f"  {t[1]:<30} id={t[0]:<22} sigle={t[2]}")
    else:
        print("Équipes : (aucune : data/teams.csv sera vidé, à remplir)")
    print("Seront remplacés : data/meta.json, data/teams.csv, data/matches.csv, data/goals.csv")
    if not args.oui:
        print("\nRien n'a été écrit. Relancez avec --oui pour confirmer.")
        return 0

    (data / "meta.json").write_text(json.dumps({
        "competition": args.competition, "season": args.season, "demo": False, "source": args.source,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(data / "teams.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "name", "short", "city", "color"])
        w.writerows(teams)
    for name, cols in (("matches.csv", ["matchday", "date", "home", "away", "home_goals", "away_goals"]),
                       ("goals.csv", ["matchday", "home", "away", "team", "player", "minute", "assist", "type"])):
        with open(data / name, "w", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerow(cols)
    print("\nÉcrit. Prochaines étapes :")
    if not teams:
        print("  1. remplissez data/teams.csv (id, name, short, city, color)")
    else:
        print("  - vérifiez data/teams.csv : sigles (3 lettres, affichés sur les graphiques), villes et couleurs")
    print("  - importez le calendrier :  python3 scripts/saisie.py calendrier.csv")
    print("  - puis chaque journée :     python3 scripts/saisie.py saisies/J01.txt")
    return build.main() if teams and data == ROOT / "data" else 0


if __name__ == "__main__":
    sys.exit(main())
