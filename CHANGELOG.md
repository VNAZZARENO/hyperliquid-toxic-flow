# Changelog

- 23/12/2026, 11 h : plan initial, critères figés avant la collecte.
- 23/12/2026, 11 h 05 : vérifications de format, avant tout calcul de résultat. (a) `users` = [acheteur, vendeur] et `side` = agresseur, confirmé par
  `crossed` sur 13 transactions, 0 désaccord (`output/side_check.json`). (b) Le hachage nul identifie les tranches TWAP : elles n'apparaissent que dans
  `userTwapSliceFillsByTime` ; l'historique interroge donc les deux points d'accès. (c) Les liquidations portent un hachage ordinaire : invisibles
  dans le flux direct, repérables seulement par l'historique d'une adresse. (d) L'échantillon de l'historique est tiré parmi les adresses éligibles de la
  première heure de collecte (10 h 56 à 11 h 56), avant tout calcul de markout.
- Détail d'estimation fixé avant résultat : la variance de l'erreur d'une adresse mélange sa variance propre et la variance moyenne de ses contrats (poids de
  10 grappes d'une minute), car 5 grappes ne suffisent pas à estimer une variance.
- 23/12/2026, 11 h 15, avant tout calcul de markout ou de classement : l'historique échantillonné par adresse est remplacé par une archive publique complète.
  « Hyperliquid Market Data » (Hydromancer Reservoir, Hugging Face, licence CC BY 4.0, accès libre) contient toutes les exécutions de tous les comptes jusqu'au
  20/12/2026 (adresse, `crossed`, liquidation, TWAP) et un carnet par minute. Le biais de sélection de l'échantillon disparaît et les jours indépendants se
  multiplient. Décisions prises avant de voir un résultat :
  1. Fenêtre : 15 jours consécutifs, du 6 au 20/12/2026 (les plus récents disponibles), donc 14 couples jour J vers J+1. Mêmes huit contrats. Ils ont été
     choisis par leur volume du 23/12 : léger regard vers l'avant sur l'univers, sans lien direct avec les adresses.
  2. Critères K1 à K5 inchangés (seuils, horizon 10 s, éligibilité, quintiles). K1 à K4 se lisent sur l'ensemble des 14 couples, K5 sur chacun. Le bootstrap
     tire des blocs de 10 minutes dans chaque jour, et un second intervalle tire des jours entiers ; le plus large des deux fait foi.
  3. L'archive n'a pas le mid à la milliseconde. Il est reconstruit depuis les transactions ; l'erreur de cette reconstruction est mesurée sur le flux direct,
     où le vrai mid est enregistré, et la version la plus précise est retenue avant de regarder un classement.
  4. Le flux direct devient l'échantillon de confirmation. GO reste impossible avant 5 couples de jours collectés en direct. Jour utilisable : 8 h de collecte au moins.
  5. Ajout descriptif : le classement du jour J mesuré à J+2, J+3, J+5, J+7 et J+10.
  Le programme d'historique par adresse est retiré ; `userFillsByTime` sert seulement à recouper l'archive.
- 23/12/2026, 11 h 20, toujours avant tout résultat : la lecture par colonnes coûte environ 50 Mo par jour au lieu de 300. La fenêtre de l'archive passe à 29 jours,
  du 22/11 au 20/12/2026, soit 28 couples J vers J+1 (quatre semaines). Confirmation ajoutée : classement des trois derniers jours de l'archive (18 au 20/12),
  mesuré sur le flux direct à partir du 23/12, avec le mid enregistré.
- 23/12/2026, 11 h 25 : reconstruction du mid choisie avant tout classement, sur 29 minutes de flux direct (6 232 ordres) : dernier prix traité (`output/mid_reconstruction.json`).
  Corrélation à 10 s avec le markout au vrai mid : 0,96 à 0,99 sur BTC, ETH, HYPE et ZEC, 0,89 sur INIT, 0,37 à 0,74 sur AAVE, ALGO et AVAX (peu d'ordres).
- 23/12/2026, 12 h, après lecture de quelques couples de jours : contrôle descriptif ajouté, hors critères. Le classement est refait sur les seuls ordres qui ouvrent une
  séquence (aucun ordre de la même adresse sur le même contrat dans les 10 s précédentes), pour isoler l'effet des ordres découpés.
- 23/12/2026, 12 h 08 : arrêt brutal de la machine. Dernière donnée écrite à 12 h 08 min 27 s ; collecte relancée à 13 h 01, trou enregistré dans `data/live/gaps.csv` (les ordres dont
  l'intervalle touche ce trou sont exclus). Date de fin inchangée : 28/12/2026 à 10 h 40. Quatre fichiers de résultats vides (couples du 12, 13 et 14/12) effacés et recalculés ;
  les autres ont été relus un par un. Le collecteur force désormais l'écriture sur disque toutes les 30 s et n'enregistre son repère qu'après les données. Critères inchangés.
- 23/12/2026, 13 h 10, après lecture du résultat groupé (28 couples) : deux contrôles descriptifs ajoutés, hors critères. (a) Classement par le seul volume de la veille ;
  (b) quintiles de coût formés à volume comparable. But : savoir si le classement ne fait que repérer les comptes les plus actifs.
- 23/12/2026, 13 h 12, après lecture du résultat groupé : contrôle descriptif ajouté, hors critères. Bootstrap par adresse et résultat sans les 10 puis les 100 plus grosses adresses.
- 23/12/2026, 13 h 20 : page et clip. Le premier rendu des courbes par quintile portait un signe inversé (coût affiché comme gain) ; corrigé avant livraison, les calculs n'étaient pas touchés.
  `analysis.recheck` (recalcul indépendant) ajouté à l'étape `analyze`.
- 23/12/2026, 13 h 25 : la durée du direct affichée comptait le trou de 12 h 08 à 13 h 01 ; elle est désormais nette des trous (`analysis/live.py`). Aucun résultat ne dépend de ce chiffre.
- 23/12/2026, 13 h 30 : pour le direct, la page donne l'intervalle qui inclut l'incertitude du classement (le plus large) et ajoute la mesure à 5 minutes, non concluante.
- 23/12/2026, 13 h 31 : `output/brief.md` précise que le cinquième coûteux représente 42 % du flux (déjà écrit sur la page). Recalcul externe depuis les transactions, avec un autre prix milieu et un classement plus simple : 1,43 à 2,46 pb de surcoût sur six jours, placebo autour de 0.
