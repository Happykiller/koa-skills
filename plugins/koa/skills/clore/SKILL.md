---
name: clore
description: "Fin de session d'un agent de cluster KoA : capitaliser (connaissance et outillage), committer, pousser, arrêter, vérifier, puis dire sa CLÔTURE à la table. Proportionnée. Par /koa:clore, sur un CLORE, ou mission close. Hors cluster : /cloture."
---

# Clore la session d'un agent de cluster

**Lis d'abord `${CLAUDE_PLUGIN_ROOT}/commun/clore.md` en entier et suis-le** : l'ordre, les arrêts, les interdits et le
geste de chaque étape y sont. S'il ne se lit pas, arrête-toi et dis-le. Cette page ne porte que ce qui change dans un cluster.

Sans `KOA_QG`, ce n'est pas un cluster : utilise la clôture du projet (`/cloture`).

Variantes : `/koa:clore`, `/koa:clore check`, `/koa:clore sans-capi`, `/koa:clore sans-push`.

## Ce qui s'ajoute aux arrêts et aux interdits

- Un **secret** a sa place au coffre du cluster (`coffre_ecrire`, `depuis_fichier`).
- Une loi d'équipe ne se réécrit pas en clôture : une contradiction avec le QG est un arrêt.
- Jamais **ta propre** branche fusionnée, ni de commit là où les règles du cluster ne font que fusionner (`develop`, `master`).
- Jamais de poussée sur `main` du QG quand tu n'es pas l'orchestrateur.
- Un conteneur hors des composes du périmètre ne s'arrête pas : il sert peut-être à un autre rôle.

## 1. Recenser

```bash
sh "${CLAUDE_PLUGIN_ROOT}/scripts/cloture.sh" recenser
```

Le périmètre ne s'écrit pas dans une table qui vieillirait : il se relève sur la distro et la carte du QG. Ordre : les
dépôts de la stack, puis la seed, puis **le QG en dernier** — la capitalisation y écrit. Le QG n'entre au périmètre que si
elle y a **écrit** : sans écriture, pas de branche `capitalisation/…`, rien à fusionner pour l'orchestrateur.

## 2. Capitaliser

La skill est `koa:capitaliser`.

**Un accord que l'humain t'a donné dans ton onglet n'est pas une leçon pour ta mémoire.** Une mémoire ne lève aucun
refus du classifieur : au chantier suivant, le même geste sera refusé, et l'humain redérangé. Ce qui l'a été dans la
session se dit dans la ligne `Permissions` de ta `CLÔTURE` : le geste, et ce qu'il faut poser à ta seed (son bloc
`autoMode`, ses permissions) pour qu'il passe seul. L'orchestrateur le porte à l'humain dans son compte rendu ; tu
n'élargis jamais toi-même tes permissions.

**La source des permissions est versionnée, le poste n'en est qu'une copie.** Un accord n'est écrit que dans ta distro
de ce poste. Si le projet versionne ton bloc `autoMode` (un fichier par rôle au QG), classe chaque accord : **durable**,
réécrit en famille dans cette source sur ta branche de capitalisation ; ou **ponctuel**, avec sa raison.

## 3. Committer

Les règles de process sont celles de `$KOA_QG/docs/KB/REGLES/process.md` ; la commande de test peut aussi être dans la
carte du QG.

## 4. Pousser

**Au QG, seul l'orchestrateur pousse sur `main`** : plusieurs agents y écrivent en même temps, et une capitalisation que
personne ne relit y installe ses doublons et ses contradictions. Tout autre rôle pousse une branche courte, à son nom :

```bash
b="capitalisation/<rôle>-$(date +%Y%m%d-%H%M)"
git switch -c "$b" && git push -u origin "$b"
d=$(git rev-parse --abbrev-ref origin/HEAD); d=${d#origin/}
git switch -C "$d" "origin/$d"
```

**Puis reviens sur la branche par défaut, alignée sur le distant** — la dernière ligne le fait : tes commits sont sur la
branche poussée. Si tu restes dessus, ton QG ne suit plus : une fois la branche fusionnée et supprimée, KoA ne sait plus le
mettre à jour, et tu relis un QG figé au jour de ta clôture.

**La branche poussée est la demande de relecture** : ni PR, ni `gh`, quelle que soit la forge — elle n'est qu'un dépôt
distant. Donne son nom et son SHA complet dans ta `CLÔTURE`.

**L'orchestrateur clôt en dernier**, après les autres rôles. Il relit et fusionne leurs branches `capitalisation/…`
**avant son étape 2**, chacune par son SHA (`git merge --no-ff <SHA complet>`), puis **relit le QG fusionné** avant de
capitaliser : des clôtures parallèles n'ont pas vu les pages l'une de l'autre, et un même fait peut y être arrivé deux
fois — il le ramène à un seul endroit. Il pousse ensuite sur `main`. Une branche qu'il fusionne a été relue par lui, pas
par son auteur : c'est ce qui la distingue de « fusionner ta propre branche ».

## 7. Vérifier, et 8. rendre compte

```bash
sh "${CLAUDE_PLUGIN_ROOT}/scripts/cloture.sh" verifier
```

Le rapport du socle, titré `## Clôture — <rôle>, cluster <cluster>`, avec deux lignes de plus :

```
Permissions : 1 accord donné dans l'onglet, durable, réécrit dans automode-<rôle>.json (le geste, l'entrée) — ou « aucune demandée ».
QG : branche capitalisation/<rôle>-… @<SHA complet>, à relire et fusionner par l'orchestrateur.
```

## 9. Dire sa clôture à la table — le dernier geste

Assis à une table de la Cantina, tu y postes le rapport en court — **à qui t'a demandé de clore** (son `CLORE`),
consigné sans destinataire si personne ne l'a demandé :

```
CLÔTURE — <rôle>
Capitalisation : <écrit, où ; proposé, où ; écarté, quoi> — ou « rien »
Outillage : <créé ou corrigé, où ; candidats et leur compte n/3 ; délégué, à quel sous-agent> — ou « rien de répété »
Permissions : <chaque accord, durable (réécrit dans la source) ou ponctuel (sa raison), et ce qu'il faut poser à la seed> — ou « aucune demandée »
Poussé : <dépôts ; branche capitalisation/… @<SHA complet> à fusionner> — ou « rien »
Non refermé : <ce qui tourne, reste sale ou n'est pas poussé> — ou « rien »
```

**KoA ne ferme pas un agent sans elle** : c'est ce message, et lui seul, qui dit à `agent_fermer` que ta session peut
se fermer sans rien perdre. « Capitalisation : rien » est une clôture ; un silence n'en est pas une. Une `MISSION`
reçue après la rend caduque : la nouvelle mission finie, tu clos de nouveau. `sans-capi` et `sans-push` postent la
leur aussi, en disant ce qu'ils ont sauté.

Rien après elle — ni vérification, ni poussée, ni arrêt : l'orchestrateur ou l'opérateur peuvent fermer ta session dès
que tu as rendu la main. Une vérification qui révèle encore quelque chose à faire se fait, puis la `CLÔTURE` se poste,
pas l'inverse.
