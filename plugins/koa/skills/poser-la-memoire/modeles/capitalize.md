---
name: capitalize
description: Amélioration continue de fin de session. Analyse ce qui vient de se passer, identifie ce qui doit rejoindre la base de connaissance docs/KB/ (faire mieux) et ce qui est candidat à devenir un skill, un sous-agent ou un hook (faire plus efficacement). Écrit sans faire valider, puis rend compte. Projet seul uniquement, jamais dans un cluster KoA (là, /koa:capitaliser). Déclencher avec /capitalize.
---

# /capitalize — capitaliser sur la session

## Avant tout — projet seul, ou cluster ?

```bash
printenv KOA_QG
```

**Une valeur s'affiche : tu es dans un cluster KoA, et ce rituel n'est pas le bon.** Dis-le en une ligne,
lance `/koa:capitaliser` à la place et n'exécute rien de ce qui suit : elle seule sait ranger
un acquis entre le dépôt et le QG.
Si `koa:capitaliser` n'est pas disponible, arrête-toi et dis-le ; ne te rabats pas sur `/capitalize`.
Rien ne s'affiche : c'est un projet seul, continue.

**Puis lis [`commune/capitaliser.md`](commune/capitaliser.md) en entier et suis-le** : la relecture, les filtres, la
correction, l'outillage et le compte rendu y sont. S'il manque, arrête-toi, dis-le et propose `koa:poser-la-memoire`. Cette
page dit seulement où va chaque chose dans ce projet ; `commune/` est une copie de `koa-skills`, qui ne se modifie pas ici.

## Commandes

| Commande | Action |
| --- | --- |
| `/capitalize` | Les deux volets |
| `/capitalize kb` | La connaissance seulement (§ 3, 4 et 6 du socle) |
| `/capitalize moteur` | L'outillage seulement (§ 4 à 6) |
| `/capitalize check` | Audit de la KB : liens morts, index désynchronisés, pages trop grosses ou obsolètes, mémoires qui la doublonnent |

## Ranger (§ 3)

| Nature de l'acquis | Destination |
| --- | --- |
| Ce qu'une session doit savoir **avant d'ouvrir un fichier**, piège qui casse sans rien écrire | `CLAUDE.md` — court, avec un renvoi vers la page qui détaille |
| Invariant non négociable | `docs/KB/REGLES/lois.md` |
| Correction ou préférence de l'utilisateur sur ce projet | `docs/KB/REGLES/consignes.md` |
| Process, workflow, norme | `docs/KB/REGLES/process.md`, `workflows.md`, `normes.md` |
| Fait technique, décision d'architecture | `docs/KB/DAT/` |
| Règle métier, comportement attendu du produit, terme du métier | `docs/KB/DAF/`, ou le glossaire du projet s'il en a un |
| Ce qui concerne l'**utilisateur lui-même**, hors de ce dépôt | la mémoire automatique |

## Outiller (§ 5)

Le compte se tient dans `docs/KB/MOTEUR.md`. Un script va dans `tools/`, un hook dans `.claude/hooks/`, un skill dans
`.claude/skills/<nom>/SKILL.md`, un sous-agent dans `.claude/agents/<nom>.md`. Écrire ailleurs que dans `docs/KB/`,
`CLAUDE.md`, `.claude/`, `tools/` et la mémoire automatique s'expose d'abord.

## Proposer (§ 6)

Un défaut ou un progrès de méthode — dans le socle, ou une skill `koa:*` — vaut pour tous les projets : la proposition
s'écrit dans `docs/KB/propositions/`, pour `Happykiller/koa-skills`.
