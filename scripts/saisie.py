#!/usr/bin/env python3
"""Saisie des matchs et des buts à partir d'un fichier texte (ou d'un calendrier CSV).

Usage :
    python3 scripts/saisie.py saisies/J11.txt            # met à jour data/*.csv puis régénère site/data.json
    python3 scripts/saisie.py saisies/J11.txt --dry-run  # vérifie et résume, n'écrit rien
    python3 scripts/saisie.py calendrier.csv             # import d'un calendrier (journee,date,domicile,exterieur[,scores])

Format texte (voir templates/journee.txt) :

    journee 11
    date 2026-11-21

    Équipe Alpha 2-1 Équipe Beta                  <- match joué
      Équipe Alpha: Moussa Diop 23' (Pape Sow), Omar Fall 55' pen
      Équipe Beta: Ibrahima Ba 70'
    Équipe Gamma - Équipe Delta                   <- match à venir (sans score)

Règles :
- Les équipes s'écrivent comme dans teams.csv : nom complet, sigle ou id, sans tenir compte des accents ni de la casse.
  Un nom partiel est accepté s'il ne désigne qu'une seule équipe (« Touba » pour « Touba Étoile »).
- Un match déjà présent (même journée, même domicile/extérieur) est mis à jour ; sinon il est ajouté.
- Une ligne sans score n'efface jamais un score existant.
- Les lignes de buts remplacent les buts déjà saisis pour ce match ; sans ligne de buts, les buts existants sont conservés.
- Rien n'est écrit si une seule erreur est détectée : les fichiers restent intacts.
"""
import argparse
import csv
import difflib
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
from build import DataError, fold, minute_key  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MATCH_COLS = ["matchday", "date", "home", "away", "home_goals", "away_goals"]
GOAL_COLS = ["matchday", "home", "away", "team", "player", "minute", "assist", "type"]

RE_MATCHDAY = re.compile(r"^(?:journ[ée]e|j)\s*[:=]?\s*(\d+)(?:\s+(.+))?$", re.I)
RE_DATE_LINE = re.compile(r"^(?:date\s*[:=]?\s*)?(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})$", re.I)
RE_PLAYED = re.compile(r"^(?P<home>.+?)\s+(?P<hg>\d+)\s*[-–]\s*(?P<ag>\d+)\s+(?P<away>.+)$")
RE_FIXTURE = re.compile(r"^(?P<home>.+?)\s+(?:-|–|vs|contre)\s+(?P<away>.+)$", re.I)
RE_GOAL = re.compile(
    r"^(?P<player>[^()\d]+?)"
    r"(?:\s+(?P<minute>\d{1,3}(?:\+\d{1,2})?)\s*['’′]?)?"
    r"(?:\s*\((?P<assist>[^)]*)\))?"
    r"(?:\s+(?P<type>pen|penalty|csc|og))?$",
    re.I,
)


def parse_date(text, where):
    text = text.strip()
    try:
        if "/" in text:
            d, m, y = (int(x) for x in text.split("/"))
            return date(y, m, d).isoformat()
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise DataError(f"{where}: date invalide {text!r} (attendu AAAA-MM-JJ ou JJ/MM/AAAA)")


class TeamResolver:
    """Retrouve une équipe par id, nom ou sigle (sans accents ni casse) ; propose des corrections si inconnue."""

    def __init__(self, teams):
        self.teams = teams
        self.index = {}
        for tid, t in teams.items():
            for key in (tid, t["name"], t["short"]):
                self.index.setdefault(fold(key), set()).add(tid)

    @staticmethod
    def words(folded):
        return [w for w in re.split(r"[\s\-'’]+", folded) if w]

    def resolve(self, text, where):
        key = fold(" ".join(text.split()))
        ids = self.index.get(key, set())
        if len(ids) == 1:
            return next(iter(ids))
        if len(ids) > 1:
            raise DataError(f"{where}: « {text} » correspond à plusieurs équipes ({', '.join(sorted(ids))}) ; utilisez le nom complet")
        # nom partiel (« Touba » pour « Touba Étoile ») : accepté seulement s'il désigne une seule équipe
        words = set(self.words(key))
        partial = [tid for tid, t in self.teams.items() if words and words <= set(self.words(fold(t["name"])))]
        if len(partial) == 1:
            return partial[0]
        if len(partial) > 1:
            raise DataError(f"{where}: « {text} » est ambigu ({', '.join(self.teams[t]['name'] for t in partial)}) ; "
                            "écrivez le nom complet")
        names = {fold(t["name"]): t["name"] for t in self.teams.values()}
        close = difflib.get_close_matches(key, list(names), n=3, cutoff=0.5)
        hint = (f" Vouliez-vous dire : {', '.join(names[c] for c in close)} ?" if close
                else f" Équipes connues : {', '.join(t['name'] for t in self.teams.values())}.")
        raise DataError(f"{where}: équipe inconnue « {text} ».{hint}")


def parse_goal_item(item, where):
    m = RE_GOAL.match(item.strip())
    if not m:
        raise DataError(f"{where}: but illisible « {item.strip()} » (format : Nom 23' (Passeur) pen)")
    kind = (m["type"] or "").lower()
    assist = re.sub(r"^(?:passe(?:\s+de)?|pd)\s*:?\s*", "", (m["assist"] or "").strip(), flags=re.I)
    return {"player": " ".join(m["player"].split()), "minute": m["minute"] or "",
            "assist": " ".join(assist.split()), "type": {"penalty": "pen", "pen": "pen", "csc": "og", "og": "og"}.get(kind, "")}


def parse_text(text, resolver, source="saisie"):
    """Retourne (records, errors). Chaque erreur porte le numéro de ligne ; on les collecte toutes."""
    records, errors = [], []
    matchday = day = None
    current = None
    for n, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        where = f"{source} ligne {n}"
        try:
            m = RE_MATCHDAY.match(line)
            if m:
                matchday = int(m.group(1))
                if matchday < 1:
                    raise DataError(f"{where}: la journée doit être >= 1")
                day = parse_date(m.group(2), where) if m.group(2) else day
                current = None
                continue
            m = RE_DATE_LINE.match(line)
            if m:
                day = parse_date(m.group(1), where)
                current = None
                continue
            if ":" in line:  # ligne de buts : « Équipe: Joueur 23' (Passeur), ... »
                if current is None:
                    raise DataError(f"{where}: ligne de buts sans match juste avant")
                team_text, rest = line.split(":", 1)
                team = resolver.resolve(team_text, where)
                if team not in (current["home"], current["away"]):
                    raise DataError(f"{where}: {resolver.teams[team]['name']} ne joue pas dans ce match")
                if current["goals"] is None:
                    current["goals"] = []
                for item in filter(None, (x.strip() for x in rest.split(","))):
                    current["goals"].append({"team": team, **parse_goal_item(item, where)})
                continue
            m = RE_PLAYED.match(line) or RE_FIXTURE.match(line)
            if not m:
                raise DataError(f"{where}: ligne non reconnue « {line} »")
            if matchday is None:
                raise DataError(f"{where}: indiquez d'abord la journée (ex. « journee 11 »)")
            has_score = "hg" in m.groupdict()
            current = {
                "where": where, "matchday": matchday, "date": day,
                "home": resolver.resolve(m["home"], where), "away": resolver.resolve(m["away"], where),
                "hg": int(m["hg"]) if has_score else None, "ag": int(m["ag"]) if has_score else None, "goals": None,
            }
            if current["home"] == current["away"]:
                raise DataError(f"{where}: une équipe ne peut pas jouer contre elle-même")
            records.append(current)
        except DataError as e:
            errors.append(str(e))
            current = None
    return records, errors


CSV_ALIASES = {
    "matchday": {"matchday", "journee", "j"}, "date": {"date"},
    "home": {"home", "domicile", "dom", "equipe_domicile"}, "away": {"away", "exterieur", "ext", "equipe_exterieur"},
    "hg": {"home_goals", "score_dom", "buts_dom", "score_domicile"}, "ag": {"away_goals", "score_ext", "buts_ext", "score_exterieur"},
}


def parse_csv_calendar(path, resolver):
    """Calendrier CSV : journee,date,domicile,exterieur[,score_dom,score_ext] (noms d'équipes ou sigles)."""
    records, errors = [], []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        cols = {}
        for name in reader.fieldnames or []:
            for key, aliases in CSV_ALIASES.items():
                if fold(name).strip() in aliases:
                    cols[key] = name
        missing = [k for k in ("matchday", "date", "home", "away") if k not in cols]
        if missing:
            raise DataError(f"{Path(path).name}: colonnes manquantes {missing} (attendu : journee, date, domicile, exterieur)")
        for n, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue
            where = f"{Path(path).name} ligne {n}"
            try:
                get = lambda k: (row.get(cols[k]) or "").strip() if k in cols else ""  # noqa: E731
                try:
                    md = int(get("matchday"))
                except ValueError:
                    raise DataError(f"{where}: journée invalide {get('matchday')!r}")
                hg, ag = get("hg"), get("ag")
                if (hg == "") != (ag == ""):
                    raise DataError(f"{where}: score incomplet (les deux buts ou aucun)")
                try:
                    scores = (int(hg), int(ag)) if hg != "" else (None, None)
                except ValueError:
                    raise DataError(f"{where}: score invalide {hg!r}-{ag!r}")
                rec = {"where": where, "matchday": md, "date": parse_date(get("date"), where),
                       "home": resolver.resolve(get("home"), where), "away": resolver.resolve(get("away"), where),
                       "hg": scores[0], "ag": scores[1], "goals": None}
                if rec["home"] == rec["away"]:
                    raise DataError(f"{where}: une équipe ne peut pas jouer contre elle-même")
                records.append(rec)
            except DataError as e:
                errors.append(str(e))
    return records, errors


def load_rows(path, columns):
    path = Path(path)
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [{c: (r.get(c) or "").strip() for c in columns} for r in csv.DictReader(f)
                if any((v or "").strip() for v in r.values())]


def write_rows(path, columns, rows):
    tmp = Path(str(path) + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)  # remplacement atomique : jamais de fichier à moitié écrit


def goal_key(g):
    return (int(g["matchday"]), g["home"], g["away"])


def apply_records(records, matches, goals):
    """Fusionne les enregistrements dans `matches` (dict clé -> ligne) et `goals` (liste de lignes), en place."""
    stats = {"added": 0, "updated": 0, "unchanged": 0, "goals": 0}
    seen = set()
    for rec in records:
        key = (rec["matchday"], rec["home"], rec["away"])
        if key in seen:
            raise DataError(f"{rec['where']}: ce match apparaît deux fois dans la saisie")
        seen.add(key)
        if (key[0], key[2], key[1]) in matches:
            raise DataError(f"{rec['where']}: ce match existe déjà à la journée {key[0]} avec domicile et extérieur inversés")
        old = matches.get(key)
        day = rec["date"] or (old["date"] if old else "")
        if not day:
            raise DataError(f"{rec['where']}: date manquante (ajoutez une ligne « date AAAA-MM-JJ » avant ce match)")
        if rec["hg"] is None and old:  # une ligne sans score n'efface jamais un résultat existant
            hg, ag = old["home_goals"], old["away_goals"]
        else:
            hg = "" if rec["hg"] is None else str(rec["hg"])
            ag = "" if rec["ag"] is None else str(rec["ag"])
        new = {"matchday": str(rec["matchday"]), "date": day, "home": rec["home"], "away": rec["away"],
               "home_goals": hg, "away_goals": ag}
        stats["added" if old is None else "updated" if old != new else "unchanged"] += 1
        matches[key] = new
        if rec["goals"] is not None:
            goals[:] = [g for g in goals if goal_key(g) != key]
            for g in rec["goals"]:
                goals.append({"matchday": str(rec["matchday"]), "home": rec["home"], "away": rec["away"],
                              "team": g["team"], "player": g["player"], "minute": g["minute"],
                              "assist": g["assist"], "type": g["type"]})
            stats["goals"] += len(rec["goals"])
    return stats


def warnings_for(records, matches, teams):
    """Avertissements non bloquants : une équipe qui joue deux fois dans la même journée."""
    out = []
    for md in sorted({r["matchday"] for r in records}):
        count = {}
        for (m, home, away) in matches:
            if m == md:
                for t in (home, away):
                    count[t] = count.get(t, 0) + 1
        for t, c in sorted(count.items()):
            if c > 1:
                out.append(f"Attention : {teams[t]['name']} joue {c} fois à la journée {md} (match reporté ? doublon ?)")
    return out


def run(paths, data_dir=ROOT / "data", dry_run=False, do_build=True):
    """Applique les fichiers de saisie. Retourne (résumé, avertissements). Lève DataError sans rien écrire en cas de problème."""
    data_dir = Path(data_dir)
    teams = build.load_teams(data_dir / "teams.csv")
    resolver = TeamResolver(teams)
    records, errors = [], []
    for path in map(Path, paths):
        if not path.exists():
            errors.append(f"{path}: fichier introuvable")
            continue
        r, e = parse_csv_calendar(path, resolver) if path.suffix.lower() == ".csv" else parse_text(
            path.read_text(encoding="utf-8-sig"), resolver, path.name)
        records += r
        errors += e
    if errors:
        shown = errors[:10]
        more = f"\n… et {len(errors) - 10} autre(s) erreur(s)" if len(errors) > 10 else ""
        raise DataError(f"{len(errors)} erreur(s) dans la saisie, rien n'a été écrit :\n  - " + "\n  - ".join(shown) + more)

    matches = {(int(r["matchday"]), r["home"], r["away"]): r for r in load_rows(data_dir / "matches.csv", MATCH_COLS)}
    goals = load_rows(data_dir / "goals.csv", GOAL_COLS)
    stats = apply_records(records, matches, goals)
    match_rows = sorted(matches.values(), key=lambda r: (int(r["matchday"]), r["date"], r["home"]))
    goal_rows = sorted(goals, key=lambda g: (int(g["matchday"]), g["home"], g["away"], minute_key(g["minute"])))

    with tempfile.TemporaryDirectory() as tmp:  # validation complète avant toute écriture
        tm, tg = Path(tmp) / "matches.csv", Path(tmp) / "goals.csv"
        write_rows(tm, MATCH_COLS, match_rows)
        write_rows(tg, GOAL_COLS, goal_rows)
        try:
            build.build(data_dir / "teams.csv", tm, data_dir / "meta.json", tg)
        except DataError as e:
            raise DataError(f"les données obtenues seraient incohérentes, rien n'a été écrit :\n  - {e}")

    if not dry_run:
        write_rows(data_dir / "matches.csv", MATCH_COLS, match_rows)
        write_rows(data_dir / "goals.csv", GOAL_COLS, goal_rows)
    verb = "Vérifié (rien écrit)" if dry_run else "Écrit"
    summary = (f"{verb} : {len(records)} match(s) traité(s) — {stats['added']} ajouté(s), {stats['updated']} mis à jour, "
               f"{stats['unchanged']} inchangé(s) ; {stats['goals']} but(s) saisi(s).")
    return summary, warnings_for(records, matches, teams)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Saisie des matchs et des buts (texte ou calendrier CSV).")
    ap.add_argument("fichiers", nargs="+", help="fichier(s) .txt de saisie ou .csv de calendrier")
    ap.add_argument("--dry-run", action="store_true", help="vérifie et résume sans rien écrire")
    ap.add_argument("--no-build", action="store_true", help="ne régénère pas site/data.json")
    args = ap.parse_args(argv)
    try:
        summary, warns = run(args.fichiers, dry_run=args.dry_run)
    except DataError as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1
    print(summary)
    for w in warns:
        print(w)
    if args.dry_run or args.no_build:
        return 0
    return build.main()


if __name__ == "__main__":
    sys.exit(main())
