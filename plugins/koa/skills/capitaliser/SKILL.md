---
name: capitaliser
description: "Ranger ce qu'une session de cluster KoA a appris au bon étage (dépôt, QG, proposition) et outiller ce qu'elle a refait : script, hook, skill, sous-agent, comptés au QG. Écrit sans faire valider. Par /koa:capitaliser ou /koa:clore. Hors cluster : /capitalize."
---

# Capitaliser au bon étage

**Lis d'abord `${CLAUDE_PLUGIN_ROOT}/commun/capitaliser.md` en entier et suis-le** : la relecture, les filtres, la
correction, l'outillage et le compte rendu y sont. S'il ne se lit pas, arrête-toi et dis-le. Cette page ne dit que **où
va chaque chose dans un cluster** : un acquis s'y perd aussi quand il finit au mauvais endroit — une décision d'équipe
enfermée dans le dépôt d'un rôle, une méthode générale dans un seul projet. Le pourquoi : `library://koa/ghost`.

Le cluster et son QG : `$KOA_CLUSTER`, `$KOA_QG`. Sans `KOA_QG`, ce n'est pas un cluster : utilise la
capitalisation du projet (`/capitalize`), ou `koa:poser-la-memoire` s'il n'en a pas.

## Ranger — le tamis, dans cet ordre (§ 3 du socle)

La première réponse oui décide. **Une chose monte aussi haut que sa généralité prouvée, jamais plus haut.**

| Question | Étage | Geste |
|---|---|---|
| Vrai seulement pour **ce code** ? | N4 — le dépôt de la stack | **écrit** dans sa `docs/KB/` (`DAT/`, `DAF/`, `HISTORY.md`) |
| Vrai pour **tout le cluster** — un environnement, une décision, un terme métier, une règle d'équipe ? | N3 — le QG | **écrit** dans `$KOA_QG/docs/KB/`, ou son `CLAUDE.md` |
| Un **geste** refait trois fois **par tous les clusters**, ou une skill de `koa-skills` à corriger ? | N2 — la marketplace | **proposé** : une issue rédigée pour `Happykiller/koa-skills` — un geste propre à ce cluster s'outille ici |
| Vrai pour **tout agent de ce rôle**, quel que soit le projet ? | N1 — la librairie | **proposé** : une issue rédigée pour `Happykiller/koa-releases` quand le livre est de KoA (`koa/…`, `equipe/…`) ; `library_ecrire` pour un livre de l'opérateur |

Au QG, la destination dépend de la nature :

| Nature | Destination |
|---|---|
| Invariant non négociable de l'équipe | `REGLES/lois.md` |
| Correction ou préférence de l'humain envers l'équipe | `REGLES/consignes.md` |
| Process, workflow, norme | `REGLES/process.md`, `workflows.md`, `normes.md` |
| Décision transverse | `decisions/AAAA-MM-JJ-sujet.md` |
| Terme métier | `glossaire.md` |
| Fait d'environnement commun : la distro, un outil présent ou absent, la forge | la section « Les environnements » de `$KOA_QG/CLAUDE.md`, une fois pour l'équipe |
| Ce que **ton rôle** a appris de sa façon de travailler ici | `equipe/<rôle>.md` |
| Une mission **livrée** (sa fiche close) — pas la session | une ligne de `HISTORY.md`, écrite par l'orchestrateur qui la clôt : un seul rédacteur, pas de conflit |

Un fait d'environnement **n'est pas un acquis de rôle**, même découvert en jouant le tien : « `python`
n'existe pas, seulement `python3` » vaut pour chaque agent de la distro. Rangé dans `equipe/<rôle>.md`,
chaque rôle le redécouvre et l'écrit dans sa page. Le `CLAUDE.md` du QG, lui, est lu par tous à la prise de poste.

**Ta mémoire automatique disparaît avec ta distro**, et aucun autre rôle ne la lit : rien de l'équipe n'y reste.

**Des clôtures parallèles ne se voient pas.** Cherche la page existante sur le QG à jour
(`git -C "$KOA_QG" pull --ff-only`), pas sur la copie de ta prise de poste. Le doublon avec un autre rôle ne se rattrape
qu'après fusion : l'orchestrateur, qui clôt en dernier, le ramène à un seul endroit (`koa:clore`, « Pousser »).

## Outiller — le compte est au QG (§ 5 du socle)

**Trois occurrences, tous rôles confondus** : le compte se tient dans `$KOA_QG/docs/KB/MOTEUR.md`, chaque occurrence avec
son rôle et son chantier. C'est là que trois rôles qui ont fait la même chose une fois chacun se voient : chacun seul n'en
aurait compté qu'une. Relevé sur une équipe de cinq rôles : toutes les clôtures avaient rangé des leçons, aucune n'avait
cherché le geste répété — l'orchestrateur avait enchaîné une quinzaine de fois la même séquence de fusion à la main.

**Avant de créer, cherche aussi au QG** (`MOTEUR.md`, `tools/`) et dans ta seed : un autre rôle l'a peut-être déjà posé. Avant
un sous-agent, vérifie que `koa:explorateur` (lire) ou `koa:executant` (appliquer) ne le couvrent pas.

| Il sert à… | Il vit… |
|---|---|
| ce code seulement | dans ce dépôt de la stack : `tools/`, ou son `.claude/` — **écrit** |
| ton rôle, dans ce cluster | dans ta seed : `tools/`, `.claude/hooks/`, `.claude/skills/`, `.claude/agents/` — **écrit** |
| toute l'équipe | un script au QG, `tools/` — **écrit** ; un hook, une skill ou un sous-agent pour tous les rôles se **propose** en N2 : seul un plugin le porte à chaque seed |
| tous les clusters | **proposé** : une issue rédigée pour `Happykiller/koa-skills` |

Un outil pour l'équipe rejoint le `MOTEUR.md` du QG, les autres celui de leur dépôt.

## Proposer au-dessus du cluster (§ 6 du socle)

La proposition s'écrit au QG, `$KOA_QG/docs/KB/propositions/`. **Ce qui monte en N1 passe trois gardes** — sinon, il
reste au QG :

- **anonymisé** : la librairie sert tous les clusters, et ses livres livrés sont publics ;
- **prouvé** : une mesure, un incident, un avant/après — pas une impression ;
- **vu deux fois**, les deux occurrences citées : une fois, c'est une anecdote du projet.

**Les livres de KoA et les skills de la marketplace sont verrouillés** : ils évoluent dans leur dépôt, pour tous les
clusters — `library_ecrire` les refuse. L'humain relit l'issue et l'ouvre : `Happykiller/koa-releases` pour un livre (cible :
`equipe/tech`, chapitre « … », v… ; il se lit par `library_lire`), `Happykiller/koa-skills` pour une skill.

Pour un livre **de l'opérateur** (une armoire à lui), lis le chapitre puis propose-le **entier réécrit** par
`library_ecrire` : il l'accepte ou le refuse dans la Librairie de KoA.

## Rendre compte

Le compte rendu du socle, « Écrit » séparé en **au dépôt `<nom>`** et **au QG**. Un agent de cluster qui attend une
validation attend souvent un humain absent : jusqu'au QG, écris ; ce qui vise N2 ou N1 se propose, toujours.
