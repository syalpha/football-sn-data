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

1. **`data/meta.json`** : nom de la compétition, saison, `"demo": false`, et la source de vos données.
2. **`data/teams.csv`** : `id,name,short,city,color` (`id` court et unique, en minuscules, chiffres, `-` ou `_` uniquement car il sert dans les liens ; `color` au format `#rrggbb`).
3. **`data/matches.csv`** : `matchday,date,home,away,home_goals,away_goals`.
   - `date` au format `AAAA-MM-JJ`, `home` et `away` sont des `id` de `teams.csv`.
   - Pour un match à venir, laissez les deux scores vides.
   - Après un match, il suffit de remplir les deux scores.
4. **`data/goals.csv`** (facultatif) : `matchday,home,away,team,player,minute,assist,type`.
   - Une ligne par but. `matchday`, `home` et `away` identifient le match (le match doit déjà avoir un score).
   - `team` est l'équipe **à laquelle le but est crédité** ; `minute` est facultative (`23` ou `90+2`) ; `assist` est facultatif.
   - `type` : vide pour un but normal, `pen` pour un penalty, `og` pour un contre son camp. Pour un `og`, `player` est le joueur de l'équipe adverse ; le but compte pour `team`, pas pour le joueur. Pas de passeur sur un `pen` ni un `og`.
   - Les buts peuvent être saisis **partiellement** (jamais plus que le score) : le site affiche la part de buts détaillés.
   - Les ex æquo partagent le même rang (buts, puis penalties, puis passes).
   - Un joueur est identifié par son nom **et** son équipe. `build.py` refuse deux graphies d'un même nom dans une équipe (« Saliou Ba » et « saliou ba », ou avec/sans accent) pour éviter de créer deux joueurs sans s'en apercevoir, et il ignore les espaces en trop.
   - L'identifiant d'une page joueur (`tou-saliou-ba`) = identifiant de l'équipe + nom sans accents. Si vous corrigez l'orthographe d'un nom, son lien change : les anciens liens partagés affichent « Joueur introuvable ».
5. Relancez `python3 scripts/build.py`. Il refuse les données incohérentes (équipe inconnue, score à moitié rempli, doublon, date invalide) en indiquant la ligne fautive.

Supprimez `scripts/make_demo.py` quand vous n'en avez plus besoin : il écrase `data/matches.csv` et `data/goals.csv`.

### Où trouver les vraies données
Je n'ai pas pu en récupérer automatiquement. Les pistes : la Ligue Sénégalaise de Football Professionnel et la FSF (calendriers et résultats officiels), la presse sportive locale, et la saisie manuelle après chaque journée (5 minutes pour 8 matchs). Vérifiez les conditions d'utilisation de toute source avant de la réutiliser, et citez-la dans `meta.json`.

## Mise en ligne (GitHub Pages)
Le workflow `.github/workflows/pages.yml` teste, génère `data.json` et publie `site/` à chaque push sur `main`.
À faire une seule fois : dépôt → **Settings → Pages → Source : GitHub Actions**. Une limite à connaître : GitHub Pages sur un dépôt privé dépend de votre offre GitHub ; sinon, hébergez le dossier `site/` ailleurs (Netlify, Cloudflare Pages).

## Organisation du dépôt
```
data/        teams.csv, matches.csv, goals.csv, meta.json  (vos données)
scripts/     build.py (CSV -> site/data.json), make_demo.py (matchs et buts fictifs)
site/        index.html, style.css, app.js, data.json
tests/       tests unitaires de build.py
docs_calendrier_editorial.md   plan de contenu sur 90 jours
```

## Idées de suite
Minutes jouées et buts par 90 minutes, transferts entre équipes, comparaison de deux joueurs, chatbot WhatsApp (français/wolof), newsletter hebdomadaire générée à partir de `data.json`.
