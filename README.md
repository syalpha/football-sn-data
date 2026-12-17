# Football SN Data

Site de classements, résultats et statistiques du football sénégalais, alimenté par de simples fichiers CSV. Il sert de base à une activité média / contenu data (idée 4 du plan) : chaque donnée saisie produit automatiquement un classement, des stats, des graphiques et une image prête à publier sur les réseaux.

> **Les données fournies sont fictives** (équipes inventées, scores aléatoires générés par `scripts/make_demo.py`). Un bandeau le signale tant que `"demo": true` dans `data/meta.json`. Remplacez-les par les vraies données avant toute publication.

## Fonctionnalités
- **Classement** avec forme récente, et **export PNG 1080×1350** pour Instagram, TikTok et X.
- **Journées** : résultats et calendrier, avec les buteurs et les minutes sous chaque score.
- **Buteurs** : classement des buteurs et des passeurs, filtre par équipe, **export PNG du top 10** pour les réseaux.
- **Joueurs** : recherche (sans tenir compte des accents ni de la casse) et filtre par équipe, puis une **page par joueur** : buts, passes, penalties, matchs avec un but, meilleure série, graphique des buts par match, journal détaillé (adversaire, score, minute, passeur), rang chez les buteurs et les passeurs, et **export PNG de la fiche**. Chaque page a un lien partageable de la forme `…/#joueur=tou-saliou-ba`. Les noms de joueurs sont cliquables partout dans le site.
- **Comparer** : choisissez deux équipes pour un face-à-face (classement, points, buts, moyennes par match, matchs sans encaisser, domicile et extérieur, séries), la forme, le meilleur buteur, les **confrontations directes** (bilan et matchs), l'évolution de leur classement et un **export PNG**. Le lien est partageable : `…/#compare=tou~sai`. Un lien « Comparer avec une autre équipe » figure aussi sur chaque fiche équipe.
- **Stats** : buts par match, domicile/nul/extérieur, meilleures attaques et défenses, buts par journée, évolution du classement.
- **Équipes** : fiche de chaque club avec ses buteurs et passeurs, et son historique de matchs.
- Mobile d'abord, mode sombre automatique, aucune dépendance (Python standard + JavaScript pur, graphiques en SVG).

## Utiliser le site en local

```bash
python3 scripts/build.py          # valide les CSV et génère site/data.json
python3 -m http.server -d site    # puis ouvrir http://localhost:8000
python3 -m unittest discover -s tests
```

## Passer aux vraies données

Le parcours complet tient en quatre commandes. Rien n'est écrit si une erreur est détectée : vos fichiers restent intacts.

### 1. Initialiser la saison (une seule fois)
```bash
python3 scripts/init_real.py --competition "Nom du championnat" --season "2026-27" \
    --source "D'où viennent vos données" \
    --equipes "Équipe A; Équipe B; Équipe C; Équipe D"
```
Sans `--oui`, le script montre seulement ce qu'il ferait. Relancez avec `--oui` pour confirmer : il remplace les données de démo (`meta.json`, `teams.csv`, `matches.csv`, `goals.csv`) et règle `"demo": false`, ce qui retire le bandeau jaune. Il refuse d'écraser des données déjà réelles (sauf `--force`), et `make_demo.py` refuse aussi de s'exécuter dessus.

Ouvrez ensuite **`data/teams.csv`** pour vérifier ce qui a été généré automatiquement : le **sigle** (3 lettres, affiché sur les graphiques), la **ville** (facultative) et la **couleur** (`#rrggbb`). L'`id` ne doit contenir que des minuscules, chiffres, `-` ou `_` car il sert dans les liens.

### 2. Importer le calendrier (une seule fois)
Préparez un tableur avec les colonnes `journee, date, domicile, exterieur` (modèle : `templates/calendrier.csv`), exportez-le en CSV, puis :
```bash
python3 scripts/saisie.py calendrier.csv
```
Les équipes peuvent s'écrire par nom complet, sigle, id, ou **nom partiel** s'il est sans ambiguïté (« Touba » pour « Touba Étoile »), sans souci d'accents ni de majuscules. Les dates acceptent `AAAA-MM-JJ` ou `JJ/MM/AAAA`.

### 3. Saisir chaque journée
Copiez `templates/journee.txt` dans un nouveau fichier `saisies/J11.txt`, adaptez-le, puis :
```bash
python3 scripts/saisie.py saisies/J11.txt --dry-run   # vérifie et résume, n'écrit rien
python3 scripts/saisie.py saisies/J11.txt             # écrit data/*.csv et régénère site/data.json
```
```
journee 11
date 2026-11-21

Touba Étoile 2-1 Saint-Louis Lagune
  Touba Étoile: Saliou Ba 23' (Mor Ba), Mor Ba 55' pen
  Saint-Louis Lagune: Abdou Diouf 70'
Kaolack Sel FC - Thiès Rail Club          <- match à venir (sans score)
```
- Les lignes de buts sont facultatives. `minute`, `(passeur)` et `pen` / `csc` le sont aussi. Un contre son camp s'écrit sous l'équipe qui **reçoit** le but, avec le nom du joueur adverse : `Samba Ndiaye 40' csc`.
- Les apostrophes typographiques (`’`) des claviers de téléphone sont acceptées.
- **Relancer le même fichier est sans danger** : le résultat est identique. Un match déjà présent (même journée, même domicile/extérieur) est mis à jour, sinon il est ajouté.
- Une ligne **sans score** n'efface jamais un résultat existant. Les lignes de buts d'un match **remplacent** ses buts déjà saisis ; sans ligne de buts, les buts existants sont conservés.
- Toutes les erreurs du fichier sont listées d'un coup, avec le numéro de ligne et des suggestions (« équipe inconnue… Vouliez-vous dire : … ? »). Les données obtenues sont revalidées en entier (score cohérent avec les buts, noms de joueurs cohérents…) avant la moindre écriture.
- Avertissement (non bloquant) si une équipe joue deux fois dans la même journée.

### 4. Publier
```bash
git add -A && git commit -m "Journée 11" && git push
```
Le site se met à jour en une à deux minutes.

### Saisie directe des CSV (alternative)
Vous pouvez aussi éditer `data/*.csv` à la main puis lancer `python3 scripts/build.py`, qui valide tout et indique la ligne fautive.
- **`matches.csv`** : `matchday,date,home,away,home_goals,away_goals` (`home` et `away` sont des `id` ; deux scores vides = match à venir).
- **`goals.csv`** : `matchday,home,away,team,player,minute,assist,type`. Une ligne par but. `team` est l'équipe **à laquelle le but est crédité** ; `type` est vide, `pen` ou `og` (pour un `og`, `player` est le joueur de l'équipe adverse et le but compte pour `team`). Pas de passeur sur un `pen` ni un `og`. Les buts peuvent être partiels (jamais plus que le score) : le site affiche la part de buts détaillés.
- Les ex æquo partagent le même rang (buts, puis penalties, puis passes).
- Un joueur est identifié par son nom **et** son équipe. `build.py` refuse deux graphies d'un même nom dans une équipe (« Saliou Ba » et « saliou ba », ou avec/sans accent) et ignore les espaces en trop.
- L'identifiant d'une page joueur (`tou-saliou-ba`) = identifiant de l'équipe + nom sans accents. Corriger l'orthographe d'un nom change son lien : les anciens liens partagés affichent « Joueur introuvable ».

### Début de saison
Le site fonctionne dès l'étape 1 : sans match joué, il affiche le classement par ordre alphabétique avec un message explicatif ; avec le calendrier seul, l'onglet Journées montre les matchs « à jouer ». Les statistiques, les exports PNG et les comparaisons se remplissent avec les premiers résultats.

### Où trouver les vraies données
**Import automatique depuis RSSSF** (Rec.Sport.Soccer Statistics Foundation), qui publie le championnat sénégalais en texte :
```bash
python3 scripts/import_rsssf.py https://rsssf.org/tabless/sene2027.html --competition "Ligue 1 Sénégal" --init
```
Ajoutez `--dry-run` pour tout contrôler sans rien écrire. L'importeur :
- extrait équipes, villes, dates et scores, et **recalcule le classement pour le comparer au tableau du document** (J, G, N, P, BP, BC, Pts) ; au moindre écart, rien n'est écrit ;
- conserve une copie brute dans `data/sources/` et génère `saisies/J01.txt`… ;
- renseigne la source, l'auteur, la date de mise à jour et l'URL dans `data/meta.json` ; le site les affiche en pied de page (la licence RSSSF exige de citer l'auteur).

Limites : le document ne contient **ni buteurs ni passeurs** (onglets Buteurs et Joueurs vides tant que vous ne remplissez pas `data/goals.csv`) et n'est à jour que jusqu'à sa date de mise à jour (19 nov. 2026, 5 journées). Pour rafraîchir à la main, relancez la commande **sans `--init`** (elle ne touche ni aux équipes ni à `goals.csv`). Le workflow `.github/workflows/refresh.yml` le fait chaque lundi : il vérifie le classement, commite seulement s'il y a du nouveau, puis redéploie le site ; si RSSSF change de format ou si le classement ne colle plus, il échoue sans rien écrire. Au-delà, la saisie manuelle (`scripts/saisie.py`) reste possible : les journées 6 à 9 ont ainsi été saisies avec leurs buteurs et minutes (`saisies/J06.txt` à `J09.txt`, 54 buts) depuis Score SN et Seneweb, contrôlées contre le classement affiché par Score SN (points, V/N/D, différence de buts, 72 matchs et 119 buts au total), et créditées dans `extra_sources` de `data/meta.json` (affiché en pied de page). Les conditions d'utilisation de Score SN interdisent l'aspiration automatisée : ces données ont été relevées à la main, quelques pages seulement, et ne doivent pas être récupérées par un script ; vérifiez les conditions d'utilisation de toute autre source avant de la réutiliser.

## Logos des équipes
Déposez un fichier par équipe dans `site/logos/`, nommé comme l'`id` de `data/teams.csv` : `us-goree.png`, `asc-jaraaf.svg`, etc. (formats `svg`, `png`, `webp`, `jpg`). Après `python3 scripts/build.py` (fait automatiquement au déploiement), le logo remplace la pastille de couleur dans le classement, les matchs, les listes de joueurs, la comparaison et les images PNG. Sans fichier, ou si le fichier est illisible, la pastille reste.

Fichiers attendus : `us-goree`, `diambars-de-saly`, `asc-jaraaf`, `generation-foot`, `asc-hlm`, `ajel`, `wally-daan`, `as-pikine`, `guediawaye-fc`, `essamaye-fc`, `dakar-sacre-coeur`, `teungueth-fc`, `asc-la-linguere`, `us-ouakam`, `stade-de-mbour`, `casa-sports`.

Les écussons sont des marques des clubs : n'utilisez que des fichiers dont vous avez le droit de vous servir (accord du club, de la ligue, ou fichiers que vous avez créés). Ne les copiez pas depuis le site d'un tiers : score.sn, par exemple, indique que logos et photos appartiennent à leurs détenteurs.

## Mise en ligne (GitHub Pages)
Le workflow `.github/workflows/pages.yml` teste, génère `data.json` et publie `site/` à chaque push sur `main`.
À faire une seule fois : dépôt → **Settings → Pages → Source : GitHub Actions**. Une limite à connaître : GitHub Pages sur un dépôt privé dépend de votre offre GitHub ; sinon, hébergez le dossier `site/` ailleurs (Netlify, Cloudflare Pages).

## Organisation du dépôt
```
data/        teams.csv, matches.csv, goals.csv, meta.json  (vos données), sources/ (copie brute importée)
scripts/     build.py (CSV -> site/data.json), saisie.py (saisie texte / calendrier CSV),
             init_real.py (passage de la démo à une vraie saison), import_rsssf.py (import RSSSF vérifié),
             make_demo.py (données fictives)
templates/   journee.txt (modèle de saisie), calendrier.csv (modèle de calendrier)
saisies/     (à créer) vos fichiers de saisie J01.txt, J02.txt… : historique de ce qui a été saisi
site/        index.html, style.css, app.js, data.json
tests/       tests unitaires de build.py et de la saisie
docs_calendrier_editorial.md   plan de contenu sur 90 jours
```

## Idées de suite
Minutes jouées et buts par 90 minutes, transferts entre équipes, comparaison de deux joueurs, chatbot WhatsApp (français/wolof), newsletter hebdomadaire générée à partir de `data.json`.
