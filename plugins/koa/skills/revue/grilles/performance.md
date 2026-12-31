# Grille — performance

> `◆` : à faire même en revue rapide. **Pas de chiffre, pas de constat.** Une moyenne cache les lents : lire les percentiles.
> Seuils par défaut, à remplacer par ceux du projet quand il en a.

## Mesurer sans se tromper

- **Un build de production**, jamais le mode développement ; dire la machine, le réseau, le nombre de mesures, cache froid ou chaud.
- **Cinq passages**, la médiane **et l'étendue** ; deux relevés dont les étendues se recouvrent, ou à moins de 10 % l'un de l'autre, sont égaux. Une étendue du
  simple au double ne permet aucun verdict : le dire.
- Des données **au volume réel** : une liste de trois lignes est toujours rapide.
- Local et production ne se comparent pas entre eux.
- **Suspecter d'abord la mesure** : décomposer une attente — nom, connexion, serveur, page — avant de l'attribuer au service. Le poste qui mesure a ses propres lenteurs.
- Un contenu qui arrive en fondu fausse FCP et LCP : lire alors « titre dans la page ».

## Côté navigateur (`page.mjs`)

| Mesure | Bon | Mauvais au-delà de |
|---|---|---|
| ◆ FCP, le premier contenu affiché | 1,8 s | 3 s |
| ◆ LCP, le contenu principal affiché | 2,5 s | 4 s |
| ◆ CLS, ce qui saute | 0,1 | 0,25 |
| INP, la réponse à un geste | 200 ms | 500 ms |
| ◆ Blocage du fil principal au chargement (TBT) | 200 ms | 600 ms |

LCP, CLS et INP se jugent au **75e percentile des vraies visites**. `page.mjs` donne une valeur de laboratoire : elle repère un défaut, elle
ne prouve pas un vécu. INP ne se mesure pas au chargement : sans mesure de terrain, il est « pas mesuré ».

- ◆ **L'attente qu'on s'inflige** : un premier affichage bien plus tardif que la réponse du serveur, sans frein réseau, vient de la page — écran de
  chargement à durée fixe, fondu, rendu entièrement en JavaScript, appels en chaîne.
- ◆ Ce qui pèse : scripts, images, polices. Qu'est-ce qui est chargé et ne sert pas au premier écran ?
- ◆ Images (`page.mjs` nomme la plus lourde) : dimensions servies contre affichées, format, largeur et hauteur déclarées, chargement différé **sauf** celle du LCP.
- Compression, cache long sur les fichiers au nom haché, polices qui ne bloquent pas le texte, scripts tiers justifiés.
- Rendu : listes longues sans virtualisation, rendus répétés, calculs à chaque frappe.

## Côté serveur (`mesures.py http`, puis les journaux)

- ◆ Les routes les plus appelées et les plus lentes : p50 et p95. À défaut d'objectif : une lecture sous 200 ms, une écriture sous 500 ms au p95, côté serveur.
- ◆ **Requêtes répétées par élément** (N+1) : compter les requêtes de **une** route de liste, avec 10 puis 50 éléments. Si le nombre suit, c'est un constat.
- ◆ Les requêtes lentes et leur **plan d'exécution** (`EXPLAIN`) : balayage complet, tri sans index. Un index inutile coûte aussi.
- Listes sans pagination ni limite ; champs lourds renvoyés et jamais lus.
- Travail long dans la requête (envoi de message, image, appel tiers) au lieu d'une tâche de fond.
- Appels indépendants faits en série. Cache : ce qu'il épargne, et quand il ment.

## La charge — hors production seulement

Dire d'abord la charge attendue : combien de personnes à la fois, au pire moment. Monter par paliers jusqu'à deux fois cette charge ;
relever où le p95 décroche et **quelle ressource** sature en premier : processeur, mémoire, connexions à la base, descripteurs.
Sans environnement pour le faire : « pas mesuré ».

## Rendre

Chaque constat porte la mesure d'avant et le gain **estimé**, marqué comme tel. L'optimisation d'une route que personne n'appelle est `INFO`.
