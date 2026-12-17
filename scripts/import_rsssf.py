#!/usr/bin/env python3
"""Importe une saison depuis un document RSSSF (Rec.Sport.Soccer Statistics Foundation, https://rsssf.org/).

Le document RSSSF autorise la copie « à condition de citer l'auteur » : la source, l'auteur et la date de mise à jour
sont donc enregistrés dans data/meta.json et affichés au bas du site.

Usage :
    # première fois : remplace les données de démo par la saison (équipes lues dans le tableau du document)
    python3 scripts/import_rsssf.py https://rsssf.org/tabless/sene2027.html --competition "Ligue 1 Sénégal" --init

    # ensuite, pour récupérer les nouvelles journées (idempotent)
    python3 scripts/import_rsssf.py https://rsssf.org/tabless/sene2027.html

    --dry-run     vérifie et résume sans rien écrire
    un fichier local peut remplacer l'URL (page enregistrée)

Garde-fou : avant d'écrire, le classement recalculé à partir des matchs extraits doit correspondre EXACTEMENT au tableau
du document (joués, gagnés, nuls, perdus, buts, points de chaque équipe). Sinon, rien n'est écrit.
Le document ne contient ni buteurs ni passeurs : data/goals.csv reste vide.
"""
import argparse
import html
import re
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
import init_real  # noqa: E402
import saisie  # noqa: E402
from build import DataError  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], start=1)}
RE_TABLE_ROW = re.compile(
    r"^\s*\d+\.\s*(?P<name>.+?)\s{2,}(?P<p>\d+)\s+(?P<w>\d+)\s+(?P<d>\d+)\s+(?P<l>\d+)\s+(?P<gf>\d+)-\s*(?P<ga>\d+)\s+(?P<pts>\d+)(?:\s+\[.*\])?\s*$")
RE_ROUND = re.compile(r"^Round\s+(\d+)\s*$", re.I)
RE_DATE = re.compile(r"^\[(?P<mon>[A-Z][a-z]{2})\s+(?P<day>\d{1,2})\]\s*$")
RE_MATCH = re.compile(r"^(?P<home>.+?)\s+(?P<hg>\d+)-(?P<ag>\d+)\s+(?P<away>.+?)\s*$")


def fetch(source, cache_dir):
    """Retourne le texte du document ; une copie brute est conservée dans data/sources/ (traçabilité)."""
    if re.match(r"^https?://", source):
        req = urllib.request.Request(source, headers={"User-Agent": "football-sn-data-importer/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "latin-1"
        if cache_dir is not None:
            name = source.rstrip("/").rsplit("/", 1)[-1] or "rsssf.html"
            cache = Path(cache_dir) / f"rsssf-{name}"
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_bytes(raw)
    else:
        raw, charset = Path(source).read_bytes(), "latin-1"
    return raw.decode(charset, errors="replace")


def to_text(page):
    return html.unescape(re.sub(r"<[^>]+>", "", page))


def parse(text):
    """Extrait titre, saison, auteur, date de mise à jour, tableau et matchs par journée. Ignore le reste."""
    lines = [l.rstrip() for l in text.splitlines()]
    doc = {"title": "", "season_start": None, "season": "", "author": "", "updated": "", "table": [], "matches": [], "warnings": []}
    for l in lines:
        s = l.strip()
        if not doc["title"] and s:
            doc["title"] = s
            m = re.search(r"(\d{4})/(\d{2})", s)
            if m:
                doc["season_start"] = int(m.group(1))
                doc["season"] = f"{m.group(1)}-{m.group(2)}"
        if s.startswith("Author:"):
            doc["author"] = s.split(":", 1)[1].strip()
        if s.startswith("Last updated:"):
            doc["updated"] = s.split(":", 1)[1].strip()
    if doc["season_start"] is None:
        raise DataError("saison introuvable dans le titre du document (attendu « … 2026/27 »)")

    try:
        first = next(i for i, l in enumerate(lines) if l.strip() == "Table:")
    except StopIteration:
        raise DataError("tableau du classement (« Table: ») introuvable dans le document")
    i = first + 1
    while i < len(lines) and (not lines[i].strip() or RE_TABLE_ROW.match(lines[i]) or set(lines[i].strip()) == {"-"}):
        m = RE_TABLE_ROW.match(lines[i])
        if m:
            doc["table"].append({"name": m["name"].strip(), **{k: int(m[k]) for k in ("p", "w", "d", "l", "gf", "ga", "pts")}})
        i += 1

    round_no = day = None
    for l in lines[i:]:
        s = l.strip()
        if s == "Table:" or s.startswith("About this document"):
            break  # fin des journées : le 2e tableau est le même que le premier
        if not s:
            continue
        m = RE_ROUND.match(s)
        if m:
            round_no, day = int(m.group(1)), None
            continue
        m = RE_DATE.match(s)
        if m and round_no is not None:
            if m["mon"] not in MONTHS:
                doc["warnings"].append(f"date illisible ignorée : {s}")
                continue
            month = MONTHS[m["mon"]]
            year = doc["season_start"] if month >= 7 else doc["season_start"] + 1  # saison août -> mai
            try:
                day = date(year, month, int(m["day"])).isoformat()
            except ValueError:
                raise DataError(f"date impossible : {s} (année déduite {year})")
            continue
        if round_no is None:
            continue
        m = RE_MATCH.match(s)
        if m:
            if day is None:
                raise DataError(f"journée {round_no} : match sans date avant « {s} »")
            doc["matches"].append({"round": round_no, "date": day, "home": m["home"], "away": m["away"],
                                   "hg": int(m["hg"]), "ag": int(m["ag"])})
        else:
            doc["warnings"].append(f"journée {round_no} : ligne non reconnue, ignorée : « {s} »")
    if not doc["matches"]:
        raise DataError("aucun match trouvé dans le document")
    return doc


def verify_against_table(doc, teams):
    """Recalcule le classement depuis les matchs extraits et le compare au tableau du document. Retourne la liste des écarts."""
    resolver = saisie.TeamResolver(teams)
    matches = [{"matchday": m["round"], "date": m["date"], "home": resolver.resolve(m["home"], "match"),
                "away": resolver.resolve(m["away"], "match"), "hg": m["hg"], "ag": m["ag"], "played": True} for m in doc["matches"]]
    mine = {r["team"]: r for r in build.compute_standings(teams, matches)}
    problems = []
    seen = set()
    for row in doc["table"]:
        tid = resolver.resolve(re.sub(r"\s*\([^)]*\)\s*$", "", row["name"]), "tableau")  # la ville est une colonne à part
        seen.add(tid)
        r = mine[tid]
        for k in ("p", "w", "d", "l", "gf", "ga", "pts"):
            if r[k] != row[k]:
                problems.append(f"{row['name']} : {k} = {r[k]} d'après les matchs, {row[k]} dans le tableau du document")
    for tid, r in mine.items():
        if tid not in seen and r["p"]:
            problems.append(f"{teams[tid]['name']} a des matchs mais n'est pas dans le tableau du document")
    return problems


def to_saisie_files(doc, out_dir, url):
    """Un fichier saisies/JNN.txt par journée (historique lisible de ce qui a été importé)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for n in sorted({m["round"] for m in doc["matches"]}):
        lines = [f"# Importé de RSSSF — {doc['title']} — mis à jour le {doc['updated'] or '?'}", f"# {url}", f"journee {n}"]
        last = None
        for m in (x for x in doc["matches"] if x["round"] == n):
            if m["date"] != last:
                lines.append(f"date {m['date']}")
                last = m["date"]
            lines.append(f"{m['home']} {m['hg']}-{m['ag']} {m['away']}")
        path = out_dir / f"J{n:02d}.txt"
        if path.exists() and not path.read_text(encoding="utf-8").startswith("# Importé de RSSSF"):
            path = out_dir / f"J{n:02d}-rsssf.txt"  # ne jamais écraser une saisie manuelle (source, buteurs)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        paths.append(path)
    return paths


def main(argv=None):
    ap = argparse.ArgumentParser(description="Importe une saison depuis un document RSSSF (avec vérification du classement).")
    ap.add_argument("source", help="URL du document RSSSF, ou chemin d'un fichier enregistré")
    ap.add_argument("--competition", help="nom affiché (obligatoire avec --init)")
    ap.add_argument("--season", help="ex. 2026-27 (par défaut : déduit du titre du document)")
    ap.add_argument("--init", action="store_true", help="remplace les données de démo (équipes lues dans le tableau du document)")
    ap.add_argument("--force", action="store_true", help="avec --init : autorise l'écrasement de données déjà réelles")
    ap.add_argument("--dry-run", action="store_true", help="vérifie et résume, n'écrit rien")
    ap.add_argument("--data-dir", default=str(ROOT / "data"))
    ap.add_argument("--saisies-dir", default=str(ROOT / "saisies"))
    args = ap.parse_args(argv)
    data, saisies = Path(args.data_dir), Path(args.saisies_dir)

    try:
        doc = parse(to_text(fetch(args.source, None if args.dry_run else data / "sources")))
        season = args.season or doc["season"]
        url = args.source if args.source.startswith("http") else ""
        if args.init:
            if not args.competition:
                raise DataError("--competition est obligatoire avec --init (ex. --competition \"Ligue 1 Sénégal\")")
            if not init_real.is_demo(data) and not args.force:
                raise DataError("data/meta.json indique déjà des données réelles : --init ne les écrase pas (ajoutez --force si voulu)")
            rows = init_real.make_teams([t["name"] for t in doc["table"]])
            teams = {r[0]: {"name": r[1], "short": r[2], "city": r[3], "color": r[4]} for r in rows}
        else:
            teams = build.load_teams(data / "teams.csv")

        problems = verify_against_table(doc, teams)
        n_matches = len(doc["matches"])
        print(f"Document : {doc['title']} — {n_matches} matchs sur {len({m['round'] for m in doc['matches']})} journée(s), "
              f"{len(doc['table'])} équipes, mis à jour le {doc['updated'] or '?'}")
        for w in doc["warnings"]:
            print(f"Attention : {w}")
        if problems:
            raise DataError("le classement recalculé ne correspond pas au tableau du document, rien n'a été écrit :\n  - "
                            + "\n  - ".join(problems[:15]))
        print("Vérification : le classement recalculé correspond exactement au tableau du document "
              f"({len(doc['table'])} équipes : joués, gagnés, nuls, perdus, buts, points).")
        if args.dry_run:
            print("Simulation : rien n'a été écrit.")
            return 0

        label = f"RSSSF (Rec.Sport.Soccer Statistics Foundation) — {doc['author'] or 'auteur du document'}, « {doc['title']} »"
        extra = {"source_updated": doc["updated"]}
        if args.init:
            init_real.write_season(data, args.competition, season, label, rows, url, extra)
        else:
            import json
            meta = json.loads((data / "meta.json").read_text(encoding="utf-8"))
            meta.update({"source": label, "source_updated": doc["updated"], "demo": False, **({"source_url": url} if url else {})})
            (data / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        files = to_saisie_files(doc, saisies, url or args.source)
        summary, warns = saisie.run(files, data)
        print(summary)
        for w in warns:
            print(w)
    except (DataError, OSError, urllib.error.URLError) as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1
    return build.main() if data == ROOT / "data" else 0


if __name__ == "__main__":
    sys.exit(main())
