# Conclusions — backtest du positionnement COT (cuivre, or, argent)

Période testée : entrées de janvier 2010 à fin 2026 (≈ 880 semaines par marché ; 2006-2009 ne sert qu'à la chauffe des indicateurs).
Rapport CFTC Disaggregated, futures only ; prix front-month continus (HG=F, GC=F, SI=F). Détail des choix : `docs/DECISIONS.md`.
Résultats complets : `output/results.csv` ; tableaux et graphiques : `output/report.html`.

## Ce que les données montrent
- **Pas de pouvoir prédictif robuste démontré.** Sur la famille principale (476 tests testables : seuils 90/10 et 80/20, sans filtre, période
  complète), 47 ont p < 0,05 (Newey-West) contre ≈ 24 attendus par hasard. **Après correction de comparaisons multiples
  (Benjamini-Hochberg), aucun ne passe** (q minimal = 0,21). Seuls 8 des 47 le sont aussi avec les observations indépendantes
  (débuts d'épisodes non chevauchants).
- **Les rares résultats « les moins improbables » se concentrent chez Producer/Merchant** (41 des 47 p < 0,05, dont 25 sur l'or) et à
  court horizon (15 à 4 semaines, 6 à 26 semaines). Exemple : argent, Producer/Merchant, indice COT 26 semaines bas → rendement à 4
  semaines inférieur de ≈ 3 points à la référence, stable de 95/5 à 70/30 en signe. C'est, dans la lecture « même sens que les
  producteurs » (producteurs peu vendeurs → rendement plus faible), compatible avec la lecture attendue, mais cela reste un résultat isolé.
- **Managed Money** : presque rien (6 cellules à p < 0,05 sur ~240). Aucune lecture contrariante nette ; les écarts moyens changent de signe
  selon l'horizon et le côté.

## Ce que les données ne montrent pas
- **Pas de stabilité dans le temps.** Entre 2010-2017 et 2018+, le signe de l'écart vs référence est identique dans 52,5 % des cellules
  (≈ pile ou face) ; la corrélation des écarts entre les deux sous-périodes est de 0,22. Seules 5 cellules sont à p < 0,10 dans les deux
  sous-périodes avec le même signe (≈ 2 attendues par hasard).
- **Pas d'apport démontré de la confirmation par le prix.** Les variantes « stade 2 » paraissent très significatives (107 cellules sur
  324 à p NW < 0,05, ≈ 16 attendues), mais c'est un artefact de comptage et de fragilité : ce sont les mêmes ~10-12 épisodes répétés
  par les 5 indicateurs, 2 seuils et 4 horizons, et seules 9 de ces cellules restent significatives avec les observations indépendantes.
  Les variantes « stade 4 » ne s'écartent pas du hasard (16 cellules à p < 0,05 sur 264, ≈ 13 attendues). Ces variantes sont exploratoires.
- **Pas de lecture contrariante systématique pour Managed Money**, contrairement à l'hypothèse de départ.
- **Pas de rendement exploitable** : aucun coût de transaction, aucune simulation de portefeuille ; on mesure seulement des écarts de
  rendements moyens.

## Incertain
- Les écarts les plus marqués (or, Producer/Merchant) reposent sur 12 à 20 épisodes : un ou deux épisodes (2011-2013, 2020) peuvent les
  déterminer. Le rang percentile 260 semaines donne 10 à 12 épisodes seulement.
- Les p-values Newey-West et celles des observations indépendantes divergent souvent ; la seconde est moins puissante mais plus fiable
  avec peu d'épisodes. En cas de divergence, il faut retenir la plus prudente.

## Limites
- **Taille d'échantillon** : ≈ 16 ans, 25 épisodes médians par cellule, 10 à 20 observations indépendantes à 13 et 26 semaines. La puissance
  pour détecter un écart de 1-2 points de rendement est faible.
- **Comparaisons multiples et choix des seuils** : 12 960 cellules calculées. Seuils 90/10 et 80/20 imposés a priori, mais le choix des
  indicateurs, des horizons et des filtres laisse de la place au data mining. Les cellules ne sont pas indépendantes (indicateurs et seuils
  emboîtés), donc la correction BH sur 476 tests est conservatrice sur le nombre de tests indépendants, mais le constat tient quand même.
- **Rolls** : les séries front-month continues non ajustées contiennent des sauts au roll qui entrent dans les rendements (potentiellement
  dans les deux sens, notamment pour le cuivre) ; non traités.
- **Dates de publication** : règle « mardi + 3 jours + jours fériés », validée sur 10 dates du calendrier CFTC et sur les 13 semaines
  de rattrapage du shutdown 2025 (dates prévues par la CFTC, non vérifiées une à une). Un décalage ponctuel d'un jour est possible ailleurs.
- **Base des indicateurs** : position nette en % de l'open interest ; la version en contrats bruts n'a pas été testée.
- **Chauffe 2006-2009** : écart assumé par rapport au cahier des charges (voir `DECISIONS.md`).
- Biais de survie / de période : une seule période de 16 ans, incluant des régimes très particuliers (2020, 2022, forte hausse de l'or).
