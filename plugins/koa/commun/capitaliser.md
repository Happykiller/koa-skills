# Capitaliser une session — le socle commun

Ce texte vaut pour toute capitalisation : `/koa:capitaliser` dans un cluster, `/capitalize` dans un projet seul. **La
skill qui t'envoie ici est ton entrée** : elle dit **où** ranger chaque acquis et où vit chaque outil. Là où elle est
plus précise, c'est elle qui l'emporte ; là où elle se tait, ce socle s'applique en entier.

Il vit dans `koa-skills` (`plugins/koa/commun/capitaliser.md`). Ailleurs, c'est une copie : **elle ne se modifie pas sur
place**, le prochain passage de `koa:poser-la-memoire` la remplacerait.

Une session qui s'achève sans capitalisation, c'est un apprentissage perdu qu'on repaiera. Deux volets, et le second
n'est pas facultatif :

- **Faire mieux** → une connaissance rejoint la page que le prochain lira (§ 3).
- **Faire plus efficacement** → un outil qui a trompé se corrige (§ 4), un geste refait devient un outil (§ 5).
  « Efficacement » compte aussi en dépense : un geste mécanique fait au niveau de la session coûte ce qu'un sous-agent
  moins cher ferait aussi bien.

Une capitalisation qui ne range que des documents laisse refaire à la main, la fois suivante, ce qui l'a déjà été.

## 1. Relire la session

Depuis le début, et sans filtrer encore :

- ce qui a été **découvert** (un comportement, une contrainte, une dépendance cachée) ;
- ce qui a été **décidé**, et **pourquoi** — l'alternative écartée compte autant ;
- ce que l'humain ou un autre agent a **corrigé** chez toi : le signal le plus fort, une correction non capitalisée
  se reproduira ;
- ce qui t'a **induit en erreur** : une page, une consigne, un `CLAUDE.md`, un script, un hook, une skill, une mémoire.
  La source trompera la prochaine session exactement comme elle t'a trompé ;
- les gestes **répétés** ou laborieux, **chiffrés** : combien de fois, où, et ce que cela a coûté — tours, minutes, une
  reprise. Une séquence de commandes refaite, une vérification rejouée, un contrôle qu'un incident a rappelé ;
- les gestes **trop chers pour ce qu'ils demandaient** : une longue lecture, un relevé, une transformation sans
  jugement faits dans ta propre session au lieu d'un sous-agent plus léger.

## 2. Filtrer

Ne garde que ce qui passe les trois filtres :

1. **Durable** — vrai encore dans trois mois.
2. **Non déductible** — pas déjà dans le code, un README ou l'historique git : le redire fabrique une source qui divergera.
3. **Réutilisable** — servira à une autre session.

Le reste est **écarté**, et dit comme tel : une base qui grossit de tout est une base qu'on ne lit plus.

**Rien ne passe : n'écris aucune page**, pas même une ligne d'`HISTORY.md` ni un `maj:`. C'est l'issue normale d'une
session courte, pas un manque. Les § 4 et 5 se font quand même : on peut n'avoir rien appris et avoir tout refait. S'ils
ne donnent rien non plus, le compte rendu tient en une ligne : « rien à capitaliser, rien de répété ».

## 3. Ranger la connaissance

La table de ton entrée donne la destination ; la première ligne qui convient décide. Puis :

- **Enrichir avant de créer** : cherche d'abord la page qui couvre le sujet.
- **Index d'abord** : toute page nouvelle rejoint le `README.md` de son dossier dans le même geste, avec **quand
  l'ouvrir**. Une page non indexée est une page perdue.
- **Découper** : au-delà de ~200 lignes ou ~15 Ko, une page devient un dossier et son index.
- Le **pourquoi**, jamais le seul quoi ; le champ `maj:` des pages touchées, et d'elles seules.
- `HISTORY.md` dit ce qui a été **livré ou appris**, pas qu'une session a eu lieu : l'historique git le sait déjà.

**La mémoire automatique de Claude Code** (`~/.claude/projects/…/memory/`, index `MEMORY.md`) est relue à chaque session,
mais elle n'est pas versionnée et **seul ce poste, ou cette distro, la lit** :

- ce qui vaut pour le projet ou l'équipe va dans la base de connaissance, même si c'est une préférence de l'humain :
  rangée en mémoire, la moitié des sessions l'ignore ;
- la mémoire garde ce qui concerne l'**humain** lui-même et qu'aucun fichier versionné ne doit porter ;
- une mémoire qui **doublonne** la base se supprime, une mémoire **contredite** par la session se corrige ou se
  supprime, index compris : périmée, elle est relue comme vraie à chaque démarrage.

## 4. Corriger ce qui a trompé — sans compteur

Une source qui a menti une fois mentira encore. Reprends la liste « induit en erreur » du § 1, et
toute source lue pendant la session et trouvée fausse, incomplète ou périmée :

| Source | Geste |
|---|---|
| Une page de la base, un `CLAUDE.md`, un glossaire | corrigée ; si elle décrit une version livrée, **annotée** (« plus vrai depuis … ») |
| Une skill, un hook, un script ou un sous-agent **à ta portée** (le projet ; en cluster : ta seed, un dépôt de la stack, le QG), ces rituels compris | corrigé, et éprouvé : un hook se déclenche sans que personne le relise |
| Une mémoire automatique | corrigée ou supprimée, index compris |
| Une page ou une consigne qui fait faire **autrement qu'une skill** de `koa-skills` | ne tranche pas : dis l'écart dans le compte rendu, les deux textes cités. Une consigne périmée qui l'emporte fait refaire à la main ce que la skill fait déjà |
| Une skill de `koa-skills`, un livre de KoA, ou **ce socle** | **proposé** (§ 6), jamais corrigé sur place |

## 5. Outiller ce qui se refait — à trois

Une fois, c'est un geste ; deux fois, on le note ; **trois fois, on l'outille**. Le compte se tient dans le `MOTEUR.md`
que nomme ton entrée, section « Candidats », une ligne par geste : ce qu'il fait, chaque occurrence, son coût, la forme
pressentie. **Une seule ligne par geste** : cherche-le d'abord sous d'autres mots, et ajoute ton occurrence à sa ligne.
Deux lignes pour un même geste ne s'additionnent jamais ; un doublon que tu croises se fusionne, occurrences additionnées.

| Forme | Quand c'est le bon choix |
|---|---|
| **Script** | un enchaînement mécanique, sans jugement, qu'on relance tel quel |
| **Hook** | ça doit se déclencher tout seul, de façon déterministe, sans que personne y pense |
| **Skill** | une procédure qu'on redemande et qui demande du jugement |
| **Sous-agent** | un travail volumineux ou une expertise à part, qui encombrerait la session ; **ou un geste qui demande peu de jugement**, fait pour moins cher à un modèle plus léger |
| **Règle** | ça ne s'automatise pas, ça se rappelle : une page (§ 3) |

- **Vérifie que ça n'existe pas déjà** : `.claude/` et `tools/` du projet, `~/.claude/`, les plugins installés.
- **Un outil dont tu ne sais pas dire quand il se déclenchera la prochaine fois est une règle**, pas un outil.
- **Tout outil créé rejoint `MOTEUR.md`**, avec sa colonne « quand s'en servir » ; sa ligne de candidat en sort.
- **Le gain se chiffre** : occurrences, coût évité par fois, coût de fabrication. Un outil qui coûte plus qu'il ne
  rendra reste un candidat.
- **Un sous-agent déclare toujours son `model` et son `effort`** : sans le premier, il hérite du modèle de la session et
  n'économise rien ; sans le second, son niveau dépend de la session qui l'appelle. Sa `description` dit quand s'en servir
  et quand ne pas s'en servir : c'est elle qui le fait appeler.

## 6. Proposer en amont

Ce qui vaut au-delà du projet se **propose**, rédigé ; **tu ne l'ouvres jamais toi-même** : ces dépôts sont publics.

1. Lis d'abord ce que tu veux faire évoluer, dans la version installée.
2. Écris `docs/KB/propositions/AAAA-MM-JJ-sujet.md` (index dans le `README.md` du dossier), là où ton entrée le dit : la
   **cible** et sa version, le **constat**, la **preuve**, le **changement proposé** en texte reprenable tel quel, et
   `statut: à ouvrir`. Anonymisé : ni client, ni projet, ni dépôt, ni cluster.
3. Donne dans le compte rendu le lien prérempli, titre et corps encodés (`python` là où `python3` n'existe pas) :

```bash
python3 -c 'import sys, urllib.parse as u; print(f"https://github.com/{sys.argv[1]}/issues/new?" + u.urlencode({"title": sys.argv[2], "body": open(sys.argv[3], encoding="utf-8").read()}))' Happykiller/koa-skills "koa:clore — …" docs/KB/propositions/AAAA-MM-JJ-sujet.md
```

## 7. Écrire, puis rendre compte

**Écris sans faire valider**, appelé seul comme par une clôture : le tri **est** le travail, et le faire approuver le
fait refaire à quelqu'un d'autre. Ce que cela ne couvre pas, et qui s'expose :

- ce qui **contredit** une page existante — une loi surtout : corriger une erreur constatée, oui ; trancher entre deux
  règles, non ;
- le **code de production** : un acquis qui appelle un correctif se signale, il ne se code pas ici ;
- **publier**, ou ouvrir quoi que ce soit de public.

Chaque volet est nommé, **même vide**, dès qu'un seul ne l'est pas : « rien » est une réponse, son absence dit qu'on n'a pas cherché.

```
## Écrit              - [DAT/cache.md] … → pourquoi
## Corrigé            - [.claude/hooks/suivi.sh] … → ce qu'il faisait faire de faux
## Outillé            - [tools/fusionner.sh] script, 3 occurrences (…, …, …), ~4 tours évités par fois
## Candidat (n/3)     - « … » : 2/3 (…, …), noté à MOTEUR.md
## Délégué            - relevé des journaux confié à un sous-agent plus léger : ~30 lectures hors de ma session
## Proposé en amont   - <cible> : … → <lien prérempli>
## Écart à une skill  - la consigne « … » fait faire autrement que koa:<skill> : … → à trancher par l'humain
## Signalé            - … : appelle un correctif du produit
## Écarté             - … : temporaire
```

« Écarté » ne disparaît pas parce qu'on n'attend plus de validation : c'est le seul endroit où l'on peut te contredire.
Ne committe pas : la clôture le fait.
