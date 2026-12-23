# Toxic Flow Ranking : plan initial

Écrit le 23/12/2026 vers 11 h, avant toute collecte. Vérifié auparavant : format des messages, champ `users` (documentation :
`[buyer, seller]`), limites de débit. Critères figés ; toute déviation est datée dans CHANGELOG.md avec sa raison.

## Question
Un teneur de marché peut-il classer ses contreparties selon ce qu'elles lui coûtent après la transaction, et ce classement tient-il
le lendemain ? Combien vaut-il en points de base de spread ?

## Hypothèse et mécanisme
- H1. Le flux agressif mélange des ordres informés (arbitrage entre bourses, signal court) et des ordres de besoin (couverture, levier,
  détail). Le type d'un compte change lentement : son coût pour l'ordre passif persiste.
- H2. L'écart entre le quintile le plus coûteux et le reste est assez grand pour justifier un prix différent.
- H3. Une partie du classement se lit dans des caractéristiques visibles sans l'identité (taille, rafale, carnet).
- Hypothèse nulle : après rétrécissement, le classement de la période 1 est sans lien avec le markout de la période 2.

## Univers et collecte
- Hyperliquid, contrats perpétuels du marché principal, non radiés, classés par volume notionnel sur 24 h à l'heure du lancement.
  Liquides : rangs 1, 2, 3, 4. Minces : rangs 15, 20, 25, 30. Huit contrats, fixés une fois.
- WebSocket public : `trades` (deux adresses, côté agresseur) et `bbo` (meilleurs prix et tailles à chaque changement). Cinq jours, trous notés.
- Historique complémentaire : `userFillsByTime` (agrégé par ordre) d'un échantillon aléatoire (graine 20261223) des adresses agressives éligibles
  vues en direct, contre les bougies 1 minute du même marché (5 000 au plus, soit 3,4 jours). Biais : ces adresses sont choisies parce
  qu'elles traitent encore aujourd'hui, et les comptes très actifs ont un historique tronqué.
- Au plus 60 % du quota de débit (720 points de poids par minute).

## Définitions
- Ordre agressif : exécutions de même contrat, même adresse agressive, même bloc, même sens. Adresse agressive : acheteur si `side` = B,
  vendeur si `side` = A ; vérifié par `userFills.crossed`.
- Markout de l'ordre passif à l'horizon h, en points de base : m(h) = -s (mid(T+h) - prix moyen) / mid(T-), s = +1 si l'agresseur achète.
  mid(T-) : dernier mid strictement avant le bloc ; mid(T+h) : dernier mid connu à T+h. Positif : le passif gagne.
- Horizons : 1 s, 10 s, 1 min, 5 min. Horizon principal : 10 s. Les ordres dont l'intervalle touche un trou sont exclus.
- Poids : notionnel plafonné au 90e centile des ordres du contrat en période 1.
- Coût relatif : markout moins la moyenne pondérée du contrat, mesurée dans la même période. Les contrats sont ensuite regroupés.
- TWAP (hachage nul dans le flux, à vérifier), liquidations (champ `liquidation` de l'historique) et coffres (liste publique) sont décrits à part.
  Le classement principal garde tout le flux hors liquidations identifiables.

## Classement
- Éligibilité, fixée ici : au moins 10 ordres agressifs répartis sur au moins 5 minutes distinctes en période 1.
- Score : moyenne pondérée rétrécie vers la moyenne des adresses, poids du prior estimé par la méthode des moments
  (bayésien empirique), variance d'erreur calculée sur des grappes d'une minute.
- Quintiles d'adresses (même nombre d'adresses) sur le score : Q1 bénin, Q5 toxique. Le reste : « non classé ».

## Test hors échantillon
- Découpage principal, dès que deux jours UTC existent : jour J pour classer, jour J+1 pour mesurer, tous les couples.
- Première version : première moitié des heures collectées pour classer, seconde moitié pour mesurer, embargo de 5 minutes.
- Historique : couples de jours complets, horizons 1 min et 5 min seulement (la bougie donne un horizon réel de 1 à 2 min, 5 à 6 min).
- Corrélation de Spearman entre score et markout moyen de la période 2 (10 ordres au moins en période 2) ; markout par quintile sur
  tous les ordres de période 2. Bootstrap par blocs de 10 minutes dans les deux périodes (2 000 tirages). Placebo : permutation des
  scores entre adresses classées (2 000 tirages).
- Variantes déclarées : 4 horizons x 1 classement ; robustesse : effet fixe contrat x sens x bloc de 10 min, médiane au lieu de moyenne, sans l'adresse et
  sans le bloc les plus influents, par contrat. Le verdict ne se lit que sur l'horizon principal et les critères ci-dessous.

## Valeur
- Élargissement nécessaire : markout moyen des quintiles 1 à 4 moins celui de Q5 (points de base à demander en plus à Q5).
- Refus : markout moyen de tout le flux sans Q5 moins celui de tout le flux.
- Comparaison : demi-spread effectif payé, frais maker (1,5 pb au premier palier, 0 au palier haut).
- Identité cachée : régression ridge du markout sur des caractéristiques visibles (taille relative, taille contre la profondeur, nombre de niveaux balayés, rafale à 1 s et
  10 s, retour du mid à 1 s et 10 s dans le sens de l'ordre, déséquilibre, spread, heure), estimée en période 1, mesurée en période 2 par quintile d'ordres.

## Critères de kill (période 2, horizon 10 s)
- K1 persistance : Spearman >= 0,10, borne basse à 95 % > 0, p du placebo < 0,01.
- K2 taille : élargissement nécessaire >= 1,0 pb, borne basse à 95 % > 0.
- K3 valeur : le refus de Q5 améliore le markout moyen du flux restant d'au moins 0,25 pb, borne basse > 0.
- K4 durée : élargissement > 0 à 1 min avec borne basse > 0, et > 0 à 5 min.
- K5 lendemain : élargissement > 0 sur chaque couple de jours disponible (direct ou historique), borne basse de la moyenne > 0.
- KILL si K1 ou K2 échoue. GO si les cinq passent avec au moins 5 couples de jours collectés en direct. CONDITIONNEL sinon.
  Tant que la collecte n'a pas 5 couples de jours, le verdict est provisoire et plafonné à CONDITIONNEL.

## Facteurs de confusion et biais
- Tendance commune : une adresse qui achète toute la journée dans une hausse paraît toxique (effet fixe sens x bloc).
- Composition : les contrats minces ont des markouts plus grands (moyenne du contrat retirée).
- Lookahead : scores, plafonds, moyennes et coefficients estimés en période 1 seulement ; le placebo passe par le même code.
- Une personne peut avoir plusieurs adresses ; une adresse peut changer d'usage.
- Sur cette bourse, l'identité n'apparaît qu'après l'exécution : la valeur mesurée est celle d'un teneur qui connaîtrait le client avant (demande de prix, gré à gré).
- Refuser un flux modifie le reste du flux et du carnet : la valeur calculée suppose que rien d'autre ne change.
- Puissance : nombre d'adresses éligibles, de blocs et de jours indépendants publiés, avec l'effet minimal détectable.
