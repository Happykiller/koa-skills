---
name: cloture
description: Rituel de fin de session de travail. Capitalise les acquis dans docs/KB/, committe et pousse chaque dépôt du projet, exécute les skills de synchronisation de données du projet s'il y en a, arrête les conteneurs du projet, puis vérifie que tout est clean. Fonctionne en autonomie et ne s'arrête que sur anomalie. Projet seul uniquement, jamais dans un cluster KoA (là, /koa:clore). Déclencher avec /cloture.
---

# /cloture — clore la session de travail

## Avant tout — projet seul, ou cluster ?

```bash
printenv KOA_QG
```

**Une valeur s'affiche : tu es dans un cluster KoA, et ce rituel n'est pas le bon.** Dis-le en une ligne,
lance `/koa:clore` à la place et n'exécute rien de ce qui suit : elle seule poste la `CLÔTURE`
sans laquelle KoA ne laisse pas fermer l'agent, et elle seule sait qui pousse au QG.
Si `koa:clore` n'est pas disponible, arrête-toi et dis-le ; ne te rabats pas sur `/cloture`.
Rien ne s'affiche : c'est un projet seul, continue.

**Puis lis [`commune/clore.md`](commune/clore.md) en entier et suis-le** : l'ordre, les arrêts, les interdits et le geste
de chaque étape y sont. S'il manque, arrête-toi, dis-le et propose `koa:poser-la-memoire`. Cette page ne porte que ce qui
est propre à ce projet ; `commune/` est une copie de `koa-skills`, qui ne se modifie pas ici.

## Périmètre de ce projet

> À renseigner à l'installation, et à corriger dès que le projet change de forme : un périmètre faux fait oublier un
> dépôt, et un oubli de ce genre est une session non close qui se croit close.

| Dépôt | Chemin | Branche de travail | Remarque |
| --- | --- | --- | --- |
| … | … | … | … |

| Stack | Fichier compose | Services |
| --- | --- | --- |
| … | … | … |

| Skill de sync data | Ce qu'il pousse en amont | Doit tourner avant l'arrêt de |
| --- | --- | --- |
| … | … | … |

Cette dernière table reste **vide si le projet n'a aucun skill de ce type** — ne pas en inventer un.

## Ce que ce projet ajoute ou interdit

> Une ligne par règle propre au projet : ce que la clôture ne fait jamais ici, ce qui s'arrête autrement que par un
> compose. Rien à dire : « rien ».

- rien

## Commandes

`/cloture`, `/cloture check`, `/cloture sans-capi`, `/cloture sans-push` : les variantes du socle.

**1. Recenser**, depuis la racine du projet, en ajoutant les dépôts du tableau qui sont hors d'elle :

```bash
sh "${CLAUDE_SKILL_DIR}/commune/cloture.sh" recenser .
```

Confronte le résultat au tableau et à `docs/KB/DAT/arborescence.md` ; ce qui manque au tableau y est ajouté, et signalé.

**2. Capitaliser** : la skill est `capitalize`. Absente, propose `koa:poser-la-memoire`.

**3. Committer** : les règles de process sont dans `docs/KB/REGLES/process.md`.

**6. Arrêter** : un conteneur du projet lancé hors compose s'arrête nommément (`docker stop <nom>`).

**7. Vérifier**, avec les mêmes dossiers :

```bash
sh "${CLAUDE_SKILL_DIR}/commune/cloture.sh" verifier .
```
