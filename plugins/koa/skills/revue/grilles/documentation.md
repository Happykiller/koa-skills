# Grille — documentation : ce que le projet sait de lui-même

> `◆` : à faire même en revue rapide. Deux lecteurs, dans cet ordre : **l'agent**, qui doit trouver juste et vite sans tout parcourir, puis **l'humain**.
> Une page juste que personne n'atteint ne sert pas ; une page fausse coûte plus qu'une page absente.

Avant de juger, lis ce que la mémoire **doit** être : `library://koa/ghost`, et le mode du dépôt (seul, QG, dépôt de la stack, seed) dans `koa:poser-la-memoire`, § 0.
Une seed sans KB, un dépôt de la stack sans `REGLES/`, c'est la règle, pas un manque.

## Mesurer

```bash
python3 "$R/mesures.py" docs <dépôt> --vers mesures.json   # chargé à chaque session, liens morts, pages sans index, trop longues, recopiées
```

Il ne lit que ce que git suit, et ne compare que mot pour mot. Un chiffre y désigne où regarder ; il ne fait pas un constat à lui seul. Une page publiée
dans un autre dépôt a ses liens là-bas : `--ailleurs <motif>`.

## ◆ L'épreuve — un agent neuf trouve-t-il ?

C'est la mesure qui compte : le reste l'explique.

1. Écris **huit questions** qu'un agent se pose vraiment ici, et leur réponse vérifiée dans le code : lancer, tester, livrer ; où se règle telle règle métier ; pourquoi
   telle décision ; ce qu'il ne faut jamais faire ; qui fait quoi. Prends-en deux dans `HISTORY.md` ou `git log`, là où quelqu'un s'est déjà trompé.
2. Donne les questions, **sans les réponses**, à un sous-agent neuf, en lecture seule, parti du `CLAUDE.md`. Il rend pour chacune
   la réponse, sa certitude, les fichiers ouverts, et **les pages fausses ou contradictoires rencontrées**. Il reçoit d'office le `CLAUDE.md` du dossier courant, et parfois
   l'index de la mémoire automatique : lance-le depuis le dépôt relu, ou écris au rapport ce qu'il savait déjà.
3. Compte : réponses justes, **fausses mais affirmées** (les plus graves), « pas trouvé », fichiers ouverts par réponse, **réponses qu'il a
   fallu chercher dans le code**, et contradictions. Huit sur huit ne dit pas que les pages sont justes : au premier essai, un bon modèle a tout trouvé en contournant des
   pages fausses sur sept questions.
4. Garde questions et résultats au rapport, avec le modèle employé : les mêmes se rejouent après la remise en ordre. Prix au
   premier essai : environ 190 000 jetons et 90 secondes, sur 720 pages.

## Pour l'agent

- ◆ **Ce qui se charge d'office** (`CLAUDE.md` et ses imports) ne porte que ce qui sert à toute tâche : carte, interdits, commandes, liens. Le reste est à un lien.
- ◆ **Vrai** : prends dix affirmations qui font agir (commande, chemin, port, version, « on ne fait jamais »), et vérifie-les dans le dépôt. N'exécute que ce qui n'écrit
  rien et ne démarre rien.
- ◆ **Index d'abord** : chaque dossier a son `README.md`, et une ligne y dit **quand** ouvrir la page, pas seulement ce qu'elle couvre. Une date
  recopiée de la page dans l'index devient fausse : elle ne vit qu'à un endroit.
- ◆ **Contradictions** : deux pages qui règlent la même chose autrement, une consigne que l'usage a remplacée, un `CLAUDE.md` contre une loi.
- **Une information, un endroit** : cherche aussi les redites reformulées, que la mesure ne voit pas. En cluster, une règle d'équipe recopiée hors du QG.
- **Bon étage** : un fait de ce code au dépôt, un fait d'équipe au QG ; rien dans une seed.
- **Court** : une page au-delà de 200 lignes ou 15 Ko se coupe **par question posée**, pas en tranches.
- **Lois et consignes** : chacune dit son pourquoi ; celles qui n'ont plus d'objet sont datées, et proposées au retrait.
- **Outils** : `MOTEUR.md` dit quand se servir de chaque skill, script et hook ; ce qu'il nomme existe.

## La mémoire dans le temps

- ◆ **Les historiques servent-ils ?** `HISTORY.md` dit ce qui est **sorti** de chaque sujet, avec sa trace, et suit `git log` **sans trou** : une ligne
  récente n'en cache pas un de huit jours.
- **Les demandes et corrections de l'humain** se retrouvent en consignes ou en décisions, avec leur date. Reprends-en trois récentes : où sont-elles ?
- **Décisions** : le pourquoi et l'alternative écartée. Une décision remplacée renvoie à la nouvelle.
- **Mémoire automatique de Claude Code**, si elle est à portée : index à jour, rien qui contredise la KB. Ce qui vaut pour tous passe à la KB. Elle est **personnelle** :
  tu en cites l'existence, jamais le contenu dans un rapport partagé.
- **Ce qui attend** : les `À COMPLÉTER`, et depuis quand. Une question que seul l'humain peut lever se lui pose, groupée avec les autres.

## Pour l'humain

- ◆ **Le README est la vitrine.** Dis d'abord qui peut l'ouvrir : si la vitrine publique est une autre page, c'est elle qu'on juge ainsi. En un écran : ce que c'est, pour qui, à quoi ça ressemble (une capture **actuelle**), comment l'essayer. Puis installer, lancer, tester, et où lire
  la suite. Suis-le depuis un clone neuf, à la lettre ; sans droit d'exécuter, vérifie chaque commande contre le dépôt et
  écris « pas mesuré ». S'il a grossi, cherche la règle qui le fait grossir : sans elle, il regrossira.
- **Soigné** : titres réguliers, tableaux lisibles, images qui s'affichent avec leur texte alternatif, badges vrais, rien qui date d'une version d'avant.
- **Architecture fonctionnelle** (`DAF/`) : les parcours, les règles métier, le vocabulaire. Un nouveau venu comprend-il ce que fait l'application sans lire le code ?
- **Architecture technique** (`DAT/`) : composants, échanges, données, environnements, dépendances ; un schéma quand trois phrases ne suffisent pas.
- **Cahiers de recette** : chaque parcours principal a ses étapes, ses données et son résultat attendu, et dit quand il a été joué pour la dernière fois.
- **Guides** pour qui s'en sert et pour qui l'exploite, dans leurs mots. Sans utilisateur hors de l'équipe : sans objet.

## Juger

- `BLOQUANT` : une page qui fait casser ou perdre quelque chose si on la suit ; un secret écrit.
- `MAJEUR` : une réponse fausse et affirmée à l'épreuve ; une loi contredite ; un README qui ne permet pas de lancer le projet.
- `RISQUE` : une page fausse qui ferait agir de travers, même si l'épreuve l'a contournée ; une copie qui divergera ; une mémoire qui n'est plus tenue.
- `MINEUR` : forme, lien mort sans conséquence, README juste mais qui n'est pas une vitrine.
- Un style différent du tien n'est pas un défaut. Un document que personne ne demande ne manque pas : dis à quelle question il répondrait.

## Après les constats

Rends un **plan**, page par page : gardée · corrigée · fusionnée dans … · coupée en … · déplacée vers … · créée · **retirée**, et les questions que seul l'humain peut lever. Appelé par
`axe documentation`, arrête-toi là. Sinon, demande l'accord et applique-le : [../remise-en-ordre.md](../remise-en-ordre.md).
