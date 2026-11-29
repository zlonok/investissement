# Décisions méthodologiques

Journal des choix pris en cours de route (date, choix, justification).

## 2026-11-29
- Rendements : simples (en %), pas logarithmiques. Newey-West appliqué sur ces valeurs.
- Épisodes non chevauchants : l'observation retenue est le premier jour (semaine) de l'épisode.
- `CLAUDE.md` déplacé de `docs/` vers la racine du projet.

## 2026-11-29 — Données COT
- Marchés identifiés par code CFTC (cuivre 085692, or 088691, argent 084691) avec contrôle du nom. Le nom du cuivre a changé
  au cours du temps (« COPPER- #1 » → « COPPER-GRADE #1 ») : le code est stable, d'où le filtre par code. « MICRO GOLD » (088695) est exclu.
- **Chauffe 2006-2009 (écart par rapport au cahier des charges, « depuis 2010 »)** : le rapport disaggregated démarre en 2006. Les
  indicateurs sur 156/260 semaines ne seraient autrement disponibles qu'à partir de 2013/2015, ce qui viderait la sous-période
  2010-2017. Les données 2006-2009 ne servent que de fenêtre de chauffe ; aucun signal ni rendement n'est évalué avant 2010-01-01.
- Les fichiers annuels de la CFTC n'existent qu'à partir de 2010 (404 avant) : 2006-2016 via `cot_hist`, 2017+ via `cot_year`.
- 14 dates de rapport ne tombent pas un mardi (13 lundis, 1 mercredi) : ce sont des jours fériés réels qui décalent la date d'arrêté
  (24/12, 31/12, 3/7, 10/11/2025, 2/1/2007 deuil national). Le calcul de la date de publication part du mardi nominal de la semaine.

## 2026-11-29 — Indicateurs
- **Base des indicateurs = position nette en % de l'open interest** (et non en contrats) pour l'indice COT, le rang percentile et le
  z-score : l'OI a fortement varié en 20 ans, ce qui rend les contrats bruts non stationnaires sur des fenêtres de 156/260 semaines.
  Alternative (contrats) : `BASE = "net"` dans `indicators.py`, non testée.
- Fenêtres glissantes causales, valeur courante incluse, fenêtre complète exigée (NaN sinon). Rang percentile = % des valeurs de la
  fenêtre <= valeur courante (le minimum vaut donc 100/N, pas 0).
- **Z-score et seuils 90/10, 80/20** : un z-score n'a pas d'échelle 0-100. Seuils équivalents en quantiles de la loi normale
  (90 -> ±1,28 ; 80 -> ±0,84). Sensibilité : 95/5, 85/15, 75/25, 70/30 (même logique).

## 2026-11-29 — Alignement temporel
- Publication = vendredi de la semaine du mardi nominal ; +1 jour ouvré par jour férié fédéral tombant du mercredi au vendredi
  (Thanksgiving, Noël, 1er janvier, 4 juillet... -> lundi). Règle vérifiée contre 10 dates du calendrier officiel CFTC (annonce du
  18/11/2025) et couverte par des tests.
- **Shutdown oct.-déc. 2025** : dates de publication réelles du rattrapage (calendrier accéléré CFTC du 9/12/2025, 13 semaines)
  codées en dur dans `align.py`. Ce sont les dates *prévues* par la CFTC, pas vérifiées une à une sur les fichiers publiés.
- Entrée = première clôture STRICTEMENT postérieure à la date de publication (publication à 15h30 ET, après le règlement du COMEX).
  Rendement à h semaines = clôture de la première séance >= entrée + 7h jours, divisée par la clôture d'entrée, moins 1 (simple).
- Les prix sont des séries continues front-month non ajustées : les sauts de roll sont inclus dans les rendements (non traités).

## 2026-11-29 — Tendance (confirmation par le prix)
- Barres hebdomadaires du vendredi ; MA30 hebdomadaire. « MA qui monte » = MA30 > MA30 d'il y a 4 semaines (1 semaine serait trop
  bruité). Stade 2 = clôture > MA30 et MA qui monte ; stade 4 = clôture < MA30 et MA qui baisse.
- Interprétation de « et l'inverse pour le baissier » : chaque extrême COT (haut et bas) est testé avec les DEUX filtres (stade 2 et
  stade 4), sans présumer de la lecture. Variantes exploratoires.
- Pour une variante filtrée, la référence est le rendement moyen de toutes les semaines ayant le même état de tendance.

## 2026-11-29 — Statistiques et significativité
- Signal = indicateur strictement > seuil haut ou < seuil bas. Épisode = suite de semaines consécutives en signal.
- Deux mesures de significativité, toujours rapportées ensemble :
  1. régression du rendement sur une indicatrice de signal (+ indicatrice de tendance pour les variantes filtrées), erreurs
     Newey-West (HAC), maxlags = horizon en semaines. Le coefficient compare signal vs semaines hors signal ;
  2. observations indépendantes : première semaine de chaque épisode, en écartant les débuts distants de moins de h semaines,
     test t contre la référence inconditionnelle (rapporté seulement si >= 5 observations indépendantes).
- Newey-West est approximatif avec peu d'épisodes ; le test indépendant est moins puissant mais plus honnête. Divergence = prudence.
- **Comparaisons multiples** : 12 960 cellules au total ; famille principale = 480 tests (niveaux 90/10 et 80/20, sans filtre, période
  complète), correction Benjamini-Hochberg (colonne `nw_q_bh`). Les autres lignes sont exploratoires. Les tests sont fortement
  corrélés (indicateurs et seuils emboîtés), donc 480 surestime le nombre de tests indépendants.
- Sous-périodes selon la date d'entrée : 2010-2017 et 2018+ (indicateurs calculés sur l'historique complet, donc causaux).
- **Garde-fou (ajouté après un premier run)** : la p-value Newey-West n'est calculée qu'avec >= 10 épisodes. Au premier run, des
  variantes filtrées à 3 observations affichaient p ≈ 0,000 (erreur-type HAC dégénérée) et 137/416 « significatives » : artefact,
  corrigé. Les cellules avec moins de 10 épisodes n'ont donc pas de p NW (mais gardent n, moyenne, écart vs référence).
