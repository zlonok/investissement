# Screener Weinstein — Stage Analysis

Screener fondé sur la méthode *Stage Analysis* de Stan Weinstein (*Secrets for Profiting in Bull and Bear Markets*).
Il télécharge les cours journaliers sur Yahoo Finance (`yfinance`), les convertit en barres **hebdomadaires**, puis :
- classe chaque action en **Stage 1/2/3/4** sur tout l'historique ;
- détecte les **cassures de base avec volume** ;
- calcule la **force relative de Mansfield** ;
- génère un **tableau de bord HTML autonome**, utilisable hors-ligne.

> ⚠ Outil d'analyse technique. Ce n'est pas un conseil en investissement. Aucune performance ni aucun backtest n'est revendiqué.

## Installation

```bash
cd weinstein-screener
uv venv --python 3.12 .venv            # ou : python3 -m venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m playwright install chromium   # facultatif : vérification headless
```

## Utilisation

```bash
.venv/bin/python -m weinstein run                                 # univers de config.yaml (tickers.txt)
.venv/bin/python -m weinstein run --universe uranium              # watchlists/uranium.txt
.venv/bin/python -m weinstein run --universe sp500                # S&P 500 (Wikipedia, cache 7 jours)
.venv/bin/python -m weinstein run --universe tickers.txt,uranium --out output/
.venv/bin/python -m weinstein run --refresh                       # ignore le cache
.venv/bin/python -m weinstein run --include-partial-week          # classe sur la semaine en cours
.venv/bin/python -m weinstein run --benchmark ^NDX                # indice par défaut
.venv/bin/python -m weinstein run --diagnose AAPL                 # calibrage du seuil de pente
.venv/bin/python -m weinstein run --config autre_config.yaml
```

Sorties :
- `output/weinstein_dashboard.html` : tableau de bord, un seul fichier, à ouvrir directement en `file://` ;
- `output/weinstein_screener.csv` : synthèse au format `;` / UTF-8, lisible par Excel.

Un récapitulatif s'affiche en fin d'exécution : stades, signaux, avertissements et tickers en échec. Un ticker invalide ou sans données ne fait jamais planter le run.

### Univers
- `tickers.txt` : un ticker Yahoo par ligne, `#` pour commenter (y compris en fin de ligne).
- `watchlists/<nom>.txt` : même format, appelé avec `--universe <nom>`.
- Plusieurs univers se combinent avec des virgules. Les doublons sont supprimés.

### Indice de référence
Il est résolu dans cet ordre :
1. `benchmarks.overrides[ticker]` ;
2. le suffixe du ticker (`.SW→^SSMI`, `.PA→^FCHI`, `.DE→^GDAXI`, `.L→^FTSE`, extensible dans `config.yaml`) ;
3. `benchmarks.default` (`^GSPC`, ou la valeur de `--benchmark`).

`--benchmark` ne remplace que l'indice par défaut : les suffixes et les overrides restent prioritaires.

## Méthode

### Données
- Barres journalières sur `period_years` ans (10 par défaut), avec `auto_adjust=True`, téléchargées en lot par `yf.download(threads=True)`.
- Rééchantillonnage en semaines finissant le **vendredi** (`W-FRI`) : Open=first, High=max, Low=min, Close=last, Volume=sum. Une semaine écourtée par un jour férié garde le vendredi comme étiquette, ce qui aligne action et indice.
- Cache parquet par ticker dans `cache/daily/`, valable `cache_ttl_hours` (12 h). En cas d'échec, le programme réessaie avec un backoff exponentiel. Si le téléchargement échoue mais qu'un cache périmé existe, ce cache est utilisé (avec un avertissement).
- **Semaine en cours** : une semaine est considérée comme clôturée après le vendredi `week_close_utc_hour` (22 h UTC). Par défaut, le classement porte sur la dernière semaine clôturée. La semaine en cours apparaît sur le graphique avec une bougie estompée et le marqueur « en cours ».
- **Alignement avec l'indice** : la série de l'indice est réindexée sur les semaines de l'action, avec un `ffill` limité à une semaine. Au-delà, le MRS vaut NaN et les critères correspondants passent en « non évaluable ».
- **Historique insuffisant** : avec moins de `ma_weeks + mansfield_weeks` semaines clôturées (30 + 52 = 82), le ticker est marqué « historique insuffisant ». Les indicateurs calculables restent affichés.

### Indicateurs (`indicators`)
| Indicateur | Définition |
|---|---|
| MM30 | SMA 30 semaines du Close |
| Pente | `(MM30_t / MM30_{t-4} − 1) / 4 × 100` en %/sem. ; haussière si > `flat_threshold`, baissière si < −seuil, plate sinon |
| Écart | `(Close / MM30 − 1) × 100` |
| RS de Mansfield | `RS = Close / Close_indice` ; `MRS = (RS / SMA52(RS) − 1) × 100` ; sens = signe de `MRS_t − MRS_{t-4}` ; croisements de la ligne zéro |
| Résistance de la base | plus haut des 26 semaines **précédant** la semaine testée |
| Cassure | Close > résistance. Seule la **première** semaine au-dessus compte comme événement (voir ci-dessous) |
| Volume de cassure | `Volume / moyenne des 4 semaines précédentes`, validé si ≥ ×2 |
| Cassure fraîche | ≤ 4 semaines depuis la dernière cassure |
| Cassure baissière | symétrique : Close < plus bas des 26 semaines précédentes |
| Stop indicatif | plus bas des 12 dernières semaines (semaine courante incluse) |

Tous les indicateurs reposent uniquement sur des fenêtres glissantes et des décalages vers le passé : **aucun look-ahead**. Un test le vérifie en tronquant les données.

### Stades (`stages.py`)
Une machine à états parcourt tout l'historique. Les règles de la spécification s'appliquent au stade **confirmé** précédent. La « dernière tendance nette » est le dernier stade confirmé 2 ou 4.

| Pente MM30 | Close vs MM30 | Stade candidat |
|---|---|---|
| haussière | au-dessus | 2 |
| baissière | en dessous | 4 |
| plate | — | 1 après un Stage 4 (ou sans tendance antérieure), 3 après un Stage 2 |
| haussière | en dessous | 2 + alerte si le stade précédent est 2 ; 3 s'il est 3 ; **1 s'il est 1 ou 4** (déviation) |
| baissière | au-dessus | 1 après un Stage 4 (ou sans tendance antérieure), 3 sinon |

**Anti-flicker** : un changement de stade n'est confirmé qu'après `confirm_weeks` (2) semaines consécutives avec le même stade candidat. En attendant, le stade affiché reste l'ancien, avec la mention « →Sx » (colonne `stage_pending`).

### Signaux et score (`signals.py`)
La checklist comprend 7 critères, chacun OK / KO / non évaluable : Stage 2 confirmé, pente haussière, prix > MM30, MRS > 0, MRS en hausse, cassure fraîche, volume de cassure ≥ seuil.

| Signal | Condition |
|---|---|
| ACHAT (cassure) | Stage 2 sans alerte + cassure fraîche dont le volume est validé + MRS > 0 et en hausse |
| VENTE / SHORT | Stage 4 + MRS < 0 et en baisse + cassure baissière appartenant au déclin en cours |
| ALLÉGER | Stage 3, ou Stage 2 avec alerte « clôture sous la MM30 » |
| SURVEILLER (base) | Stage 1 + Close à moins de 5 % sous la résistance + MRS en hausse |
| NEUTRE | sinon |
| HISTORIQUE INSUFFISANT | moins de 82 semaines |

Les signaux sont évalués dans l'ordre du tableau : le premier qui s'applique l'emporte.

**Score** = somme des poids des critères OK ÷ somme des poids des critères **évaluables** × 100. Les poids se règlent dans `weights`.

## Déviations et cas limites (assumés)
1. **Pente haussière + clôture sous la MM30 après un Stage 1 ou 4** : la spécification indique « Stage 3 ». Le code renvoie Stage 1, car une MM qui se redresse sous le prix après un déclin signale une fin de base, pas un sommet. Après un Stage 3, le stade reste 3.
2. **Pas de tendance antérieure** (début d'historique) : traité comme « après un Stage 4 ». Une pente plate, ou une pente baissière avec le prix au-dessus, donne donc Stage 1.
3. **Première semaine calculable** : elle est classée directement, sans attendre de confirmation.
4. **Cassure = événement de franchissement** : seule la première semaine qui clôture au-dessus de la résistance compte. Sinon, chaque nouveau plus haut d'un Stage 2 serait une « cassure ». Les « semaines depuis cassure » se mesurent à partir de cet événement.
5. **VENTE / SHORT** : il faut une cassure baissière survenue pendant le Stage 4 en cours, c'est-à-dire datant de moins de `stage_weeks + confirm_weeks` semaines (avec un minimum de `fresh_breakout_weeks`). Sans cette condition, un Stage 4 qui dure depuis des mois resterait indéfiniment signalé.
6. **Volume nul ou absent** : le volume 0 est traité comme une donnée manquante. Le ratio et le critère de volume passent alors en « non évaluable », jamais en KO. Les indices n'ont souvent pas de volume, mais leur volume n'est jamais utilisé.
7. **`stage_weeks`** compte les semaines depuis la **confirmation**. Le changement réel a eu lieu `confirm_weeks − 1` semaines plus tôt.
8. **Semaine clôturée** : la règle « vendredi 22 h UTC » couvre les places européennes et américaines. Pour une place asiatique, la semaine est déclarée close plus tard que nécessaire, ce qui ne pose pas de problème.
9. **Valeurs du tableau** : elles correspondent à la dernière semaine clôturée. L'encart de détail rappelle le cours de la semaine en cours, non utilisé pour le classement.

## Paramètres à calibrer
- `flat_threshold` (0,10 %/sem.) : c'est le paramètre le plus sensible. `--diagnose TICKER` affiche les quantiles de la pente et, pour plusieurs seuils, la répartition des stades et le nombre de changements de stade par an. Les valeurs défensives ou peu volatiles (par exemple NESN.SW) produisent beaucoup de changements par an avec le seuil par défaut.
- `confirm_weeks` (2) : plus élevé, moins de faux changements, mais plus de retard.
- `breakout_volume_mult` (×2) : c'est une valeur indicative. Sur des titres très liquides, une cassure hebdomadaire à ×2 est rare, d'où peu de signaux ACHAT.
- `base_lookback` (26), `near_resistance_pct` (5 %), `stop_lookback` (12), `weights`.

## Tableau de bord
- **Bandeau** : date des données et nombre de tickers par stade. Les pastilles sont cliquables et filtrent le tableau. On y trouve aussi le nombre de signaux ACHAT et les échecs (cliquer pour afficher la liste).
- **Tableau** :
  - tri sur toutes les colonnes ;
  - filtres par stade et par signal, recherche instantanée (`/`) ;
  - pagination ;
  - export CSV de la vue filtrée.
- **Détail** :
  - ouverture par clic sur une ligne ou par l'URL `#AAPL` ; navigation avec `↑`/`↓`, fermeture avec `Échap` ;
  - graphique Lightweight Charts 5.3 vendorisé, avec 3 panneaux synchronisés : chandeliers + MM30 (MM10 en option), volume + moyenne 4 semaines, RS de Mansfield avec ligne zéro ;
  - bandes de fond colorées par stade, flèches de cassure (verte si le volume est validé, grise sinon), paliers de résistance, stop indicatif ;
  - légende OHLC qui suit le réticule ;
  - boutons de période 1A / 2A / 5A / Max ;
  - encart avec la checklist, le stade, le signal, le stop et l'indice de référence.
- Thème clair/sombre (mémorisé dans `localStorage`, si disponible).

## Tests et vérification
```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m weinstein run --universe verification     # 29 tickers + 1 invalide
.venv/bin/python scripts/verify_dashboard.py --ticker AAPL --ticker NESN.SW
```
Le script Playwright vérifie plusieurs points : absence d'erreur console, chargement du tableau, 3 panneaux dans la vue détail, mise à jour de l'URL, navigation clavier et export CSV. Il enregistre aussi des captures (tableau et détail, thèmes clair et sombre) dans `output/screenshots/`.

## Structure
```
weinstein/        config, universe, data, indicators, stages, signals, pipeline, report, cli
templates/        dashboard.html (gabarit ; la librairie JS et les données y sont injectées)
assets/           lightweight-charts.standalone.production.js (Apache-2.0, voir LICENSE)
watchlists/       listes nommées
tests/            pytest sur séries synthétiques
scripts/          verify_dashboard.py (Playwright)
```

Le graphique utilise [TradingView Lightweight Charts™](https://www.tradingview.com/lightweight-charts/) (Apache-2.0), avec le logo d'attribution activé.
