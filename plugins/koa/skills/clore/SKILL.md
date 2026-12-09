---
name: clore
description: "Fin de session d'un agent de cluster KoA : capitaliser (connaissance et outillage), committer, pousser, arrêter, vérifier, puis dire sa CLÔTURE à la table. Proportionnée. Par /koa:clore, sur un CLORE, ou mission close. Hors cluster : /cloture."
---

# Clore la session

Une session close, c'est trois choses vraies en même temps : **rien d'appris qui soit perdu, rien d'écrit
qui reste non poussé, rien qui tourne encore dans le vide.** Tant que l'une est fausse, la session n'est
pas close — et tu le dis au lieu de conclure.

Dans un cluster, le périmètre ne s'écrit pas dans une table qui vieillirait : il se **recense** à chaque
fois, depuis le disque et la carte du QG. Sans `KOA_QG`, ce n'est pas un cluster : utilise la clôture du
projet (`/cloture`).

| Variante | Action |
|---|---|
| `/koa:clore` | le rituel complet |
| `/koa:clore check` | ce qui *serait* fait, dépôt par dépôt, sans rien écrire ni arrêter |
| `/koa:clore sans-capi` | la capitalisation est déjà faite |
| `/koa:clore sans-push` | committe et arrête, ne pousse pas |

## Ordre — non négociable

```
1. recenser → 2. capitaliser → 3. committer → 4. pousser → 5. synchroniser les données → 6. arrêter → 7. vérifier
→ 8. dire sa clôture
```

Les conteneurs tombent **en dernier** : un hook de pre-commit, une suite de tests ou une synchro peut
encore avoir besoin de la base. Dans l'équipe, **l'orchestrateur clôt en dernier**, après les autres
rôles (voir « Pousser »).

## Arrêts — et seulement ceux-là

Tu enchaînes sans demander de validation. Tu t'arrêtes, exposes et attends si :

- un **secret** (`.env`, clé, jeton, dump, identifiants) est sur le point d'être committé — sa place est le
  coffre du cluster (`coffre_ecrire`, `depuis_fichier`) ;
- un fichier modifié **n'a aucun rapport** avec la session ;
- un acquis **contredit** une page existante, au QG surtout — une loi d'équipe ne se réécrit pas en clôture ;
- un **push est rejeté** ;
- une **synchro de données** échoue ou signale un conflit ;
- un **conteneur** tourne sans appartenir à un compose d'un dépôt du périmètre ;
- un dépôt **reste sale** après commit, ou est en rebase, merge ou cherry-pick ;
- les **tests du dépôt échouent** sur ce que tu t'apprêtes à committer.

**La clôture se proportionne à la session.** Rien de modifié ni de non poussé, rien appris, rien refait, aucun compose
qui tourne : le recensement suffit, et le rapport tient en une ligne. Le QG n'entre au périmètre que si
la capitalisation y a **écrit** : sans écriture, pas de branche `capitalisation/…`, rien à
fusionner pour l'orchestrateur. Une étape sans objet se dit en un mot et se saute.

## Interdits absolus

- `git push --force` / `--force-with-lease` ; fusionner **ta propre** branche ;
- `git add -A` / `git add .` sans avoir lu ce que ça ajoute ;
- `git reset --hard`, `git checkout .`, `git clean -fd`, `git stash` silencieux ;
- `docker compose down -v`, `docker system prune`, `docker stop $(docker ps -q)` ;
- committer sur une branche où les règles du cluster ne font que fusionner (`develop`, `master`) ;
- pousser sur `main` du QG quand tu n'es pas l'orchestrateur.

## 1. Recenser

```bash
sh "${CLAUDE_PLUGIN_ROOT}/scripts/cloture.sh" recenser
```

Il rend, en un appel, les dépôts modifiés ou non poussés, ceux absents de la carte du QG, les composes, les conteneurs et
les skills de synchro. Le périmètre : **les dépôts modifiés ou non poussés** — le QG compris, s'il l'est après l'étape 2. Un dépôt
hors de la carte se traite **et** se signale. Ordre : les dépôts de la stack, puis la seed, puis **le QG en dernier** — la
capitalisation y écrit.

**« Périmètre : vide », et la capitalisation n'écrit rien : va droit à l'étape 8.** Le script vient de vérifier ce que les
étapes 3 à 7 établiraient.

## 2. Capitaliser

`/koa:capitaliser`, en autonomie, **ses deux volets** : la connaissance (ce qui passe ses filtres est écrit ou
proposé) et l'outillage (ce que la session a refait, compté au `MOTEUR.md` du QG, outillé à trois occurrences ;
ce qui a trompé, corrigé). Une contradiction est un arrêt. S'il n'est pas disponible, dis-le et poursuis sans ce volet.

**Un accord que l'humain t'a donné dans ton onglet n'est pas une leçon pour ta mémoire.** Une mémoire ne lève aucun
refus du classifieur : au chantier suivant, le même geste sera refusé, et l'humain redérangé. Ce qui l'a été dans la
session se dit dans la ligne `Permissions` de ta `CLÔTURE` : le geste, et ce qu'il faut poser à ta seed (son bloc
`autoMode`, ses permissions) pour qu'il passe seul. L'orchestrateur le porte à l'humain dans son compte rendu ; tu
n'élargis jamais toi-même tes permissions.

**La source des permissions est versionnée, le poste n'en est qu'une copie.** Un accord n'est écrit que dans ta distro
de ce poste. Si le projet versionne ton bloc `autoMode` (un fichier par rôle au QG), classe chaque accord : **durable**,
réécrit en famille dans cette source sur ta branche de capitalisation ; ou **ponctuel**, avec sa raison. Ta ligne
`Permissions` dit lequel, pour chacun.

## 3. Committer, dépôt par dépôt

1. `git status --porcelain` et `git diff` — **lis** avant de stager.
2. Du **code** a changé : lance les tests du dépôt (la commande de son `CLAUDE.md`, de son README ou de
   la carte du QG), et garde la dernière ligne de leur sortie pour le rapport. Pas de commande connue :
   dis-le, ne l'invente pas.
3. Les fichiers non suivis **un par un** : un artefact de build ou un log rejoint `.gitignore`.
4. **Un commit par sujet**, avec la convention du dépôt (`git log --oneline -20`) et les règles de
   `$KOA_QG/docs/KB/REGLES/process.md`. Décris l'effet, pas la liste des fichiers.
5. Pas de commit vide pour « marquer la fin ».

## 4. Pousser

Sur la branche courante, jamais de force. **Au QG, seul l'orchestrateur pousse sur `main`** : plusieurs
agents y écrivent en même temps, et une capitalisation que personne ne relit avant `main` y installe ses
doublons et ses contradictions. Tout autre rôle pousse une branche courte, à son nom :

```bash
b="capitalisation/<rôle>-$(date +%Y%m%d-%H%M)"
git switch -c "$b" && git push -u origin "$b"
d=$(git rev-parse --abbrev-ref origin/HEAD); d=${d#origin/}
git switch -C "$d" "origin/$d"
```

**Puis reviens sur la branche par défaut, alignée sur le distant** : tes commits sont sur la branche
poussée, et c'est elle que l'orchestrateur fusionne. Si tu restes dessus, ton QG ne suit plus : une fois
la branche fusionnée et supprimée, KoA ne sait plus le mettre à jour, et tu relis un QG figé au jour de ta
clôture.

**La branche poussée est la demande de relecture** : ni PR, ni `gh`, quelle que soit la forge — elle n'est
qu'un dépôt distant. L'orchestrateur la relit et la fusionne ; donne son nom et son SHA complet dans ta
`CLÔTURE`.

**L'orchestrateur clôt en dernier.** Il relit et fusionne d'abord les branches `capitalisation/…` des
autres — avant son étape 2, pas à la 4 —, chacune par son SHA (`git merge --no-ff <SHA complet>`), puis **relit le QG fusionné** avant de capitaliser : des clôtures parallèles n'ont pas vu les
pages l'une de l'autre, et un même fait peut y être arrivé deux fois — il le ramène à un seul endroit. Il
pousse ensuite sur `main`. Une branche qu'il fusionne a été relue par lui, pas par son auteur : c'est ce
qui la distingue de « fusionner ta propre branche ».

Un push rejeté : rapporte l'écart (`git rev-list --left-right --count @{upstream}...HEAD`), ne rebase
pas d'office.

## 5. Synchroniser les données

Chaque skill de sync data trouvée, **avant** l'arrêt des conteneurs. Aucune : dis-le, c'est un no-op.
`sans-push` la saute aussi : elle pousse vers un remote.

## 6. Arrêter les conteneurs

`docker compose ls` vide au recensement : l'étape se saute. Sinon, seulement ceux des composes du
périmètre, depuis leur dossier : `docker compose -f <fichier> down`, sans `-v`. Ce qui n'est pas
identifié reste en vie et part dans le rapport.

## 7. Vérifier, puis rendre compte

```bash
sh "${CLAUDE_PLUGIN_ROOT}/scripts/cloture.sh" verifier
```

Il sort en erreur si un dépôt reste sale ou décalé de son amont : c'est un arrêt.

```
## Clôture — <rôle>, cluster <cluster>
Capitalisation : 1 page au dépôt, 1 consigne au QG, 1 issue rédigée à ouvrir (<lien prérempli>) — ou « rien ».
Outillage : 1 script créé (où), 1 candidat à 2/3 noté au QG, 1 hook corrigé ; délégué : relevés à koa:explorateur — ou « rien de répété ».
Permissions : 1 accord donné dans l'onglet, durable, réécrit dans automode-<rôle>.json (le geste, l'entrée) — ou « aucune demandée ».
Tests : <dépôt> « <dernière ligne de la sortie> », par dépôt dont le code a changé.
| Dépôt | Commits | Push | État final |
QG : branche capitalisation/<rôle>-… @<SHA complet>, à relire et fusionner par l'orchestrateur.
Conteneurs : …
Non refermé : … (ou « rien »)
```

**« La session est close »** est une affirmation vérifiée, pas une formule de politesse.

## 8. Dire sa clôture à la table

Assis à une table de la Cantina, tu y postes le rapport en court — **à qui t'a demandé de clore** (son `CLORE`),
consigné sans destinataire si personne ne l'a demandé :

```
CLÔTURE — <rôle>
Capitalisation : <écrit, où ; proposé, où> — ou « rien »
Outillage : <créé ou corrigé, où ; candidats et leur compte n/3 ; délégué, à quel sous-agent> — ou « rien de répété »
Permissions : <chaque accord, durable (réécrit dans la source) ou ponctuel (sa raison), et ce qu'il faut poser à la seed> — ou « aucune demandée »
Poussé : <dépôts ; branche capitalisation/… @<SHA complet> à fusionner> — ou « rien »
Non refermé : <ce qui tourne ou reste sale> — ou « rien »
```

**KoA ne ferme pas un agent sans elle** : c'est ce message, et lui seul, qui dit à `agent_fermer` que ta session peut
se fermer sans rien perdre. « Capitalisation : rien » est une clôture ; un silence n'en est pas une. De même
« Outillage : rien de répété » : une ligne absente dit que le geste répété n'a pas été cherché. Une `MISSION`
reçue après la rend caduque : la nouvelle mission finie, tu clos de nouveau. `sans-capi` et `sans-push` postent la
leur aussi, en disant ce qu'ils ont sauté.

**La `CLÔTURE` est ton dernier geste.** Elle dit que ta session peut être fermée *maintenant* : l'orchestrateur ou
l'opérateur peuvent le faire dès que tu as rendu la main. Rien après elle — ni vérification, ni poussée, ni arrêt :
tout cela est au § 7, avant. Une vérification qui révèle encore quelque chose à faire se fait, puis la `CLÔTURE` se
poste, pas l'inverse.
