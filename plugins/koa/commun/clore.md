# Clore une session — le socle commun

Ce texte vaut pour toute clôture : `/koa:clore` dans un cluster, `/cloture` dans un projet seul. **La skill qui t'envoie
ici est ton entrée** : elle dit le périmètre, les commandes et ce qui change à chaque étape. Là où elle est plus
précise ou plus stricte, c'est elle qui l'emporte ; là où elle se tait, ce socle s'applique en entier.

Il vit dans `koa-skills` (`plugins/koa/commun/clore.md`). Ailleurs, c'est une copie : **elle ne se modifie pas sur
place**, le prochain passage de `koa:poser-la-memoire` la remplacerait.

Une session close, c'est trois choses vraies en même temps : **rien d'appris qui soit perdu, rien d'écrit
qui reste non poussé, rien qui tourne encore dans le vide.** Tant que l'une est fausse, la session n'est
pas close — et tu le dis au lieu de conclure.

## Variantes

| Mot | Action |
|---|---|
| *(aucun)* | le rituel complet |
| `check` | ce qui *serait* fait, dépôt par dépôt, sans rien écrire ni arrêter |
| `sans-capi` | la capitalisation est déjà faite dans cette session, **depuis le dernier travail** : celle de midi ne couvre pas l'après-midi |
| `sans-push` | committe et arrête, mais ne pousse pas — ni les dépôts, ni les données |

## Ordre — non négociable

```
1. recenser → 2. capitaliser → 3. committer → 4. pousser → 5. synchroniser les données → 6. arrêter → 7. vérifier
→ 8. rendre compte
```

Ce qui tourne tombe **en dernier** : un hook de pre-commit, une suite de tests ou une synchro peut encore en avoir
besoin. Une base arrêtée trop tôt transforme une clôture en séance de débogage.

**La clôture se proportionne à la session.** Rien de modifié ni de non poussé, rien appris, rien refait, rien qui
tourne : le recensement suffit, et le rapport tient en une ligne. Une étape sans objet se dit en un mot et se saute —
ce sont les gestes à vide qui rendent une clôture longue.

## Arrêts — et seulement ceux-là

Tu enchaînes sans demander de validation. Tu t'arrêtes, exposes et attends si :

- un **secret** (`.env`, clé, jeton, dump, identifiants) est sur le point d'être committé ;
- un fichier modifié **n'a aucun rapport** avec la session : tu ne sais pas s'il doit partir ;
- un acquis **contredit** une page existante — jamais d'écrasement silencieux ;
- un **push est rejeté**, ou la branche est protégée ;
- une **synchro de données** échoue ou signale un conflit : tu ne forces rien côté distant ;
- ce qui tourne **n'appartient pas au périmètre** : tu ne l'arrêtes pas ;
- un dépôt **reste sale** après commit, ou est en rebase, merge ou cherry-pick ;
- les **tests du dépôt échouent** sur ce que tu t'apprêtes à committer : un rouge ne part pas sous le nom d'une clôture.

## Interdits absolus

Aucun de ces gestes ne se justifie par « pour que ce soit propre » :

- `git push --force` / `--force-with-lease` ;
- `git add -A` / `git add .` sans avoir lu ce que ça ajoute ;
- `git reset --hard`, `git checkout .`, `git clean -fd`, `git stash` silencieux — nettoyer n'est pas détruire le
  travail de quelqu'un ;
- `docker compose down -v` (les volumes emportent les données), `docker system prune`, `docker stop $(docker ps -q)` ;
- committer sur une branche que les règles réservent aux fusions.

## 1. Recenser

Lance `cloture.sh recenser` comme ton entrée l'écrit. Il rend, en un appel : les dépôts modifiés, non poussés ou restés
en plan, **les branches absentes du distant**, les composes, les conteneurs et les skills de synchro de données.

- **Une branche absente du distant est du travail qui n'existe qu'ici** (ou une vieille branche fusionnée en un seul commit :
  vérifie). La tienne se pousse ; une autre, que tu ne
  reconnais pas, va dans « Non refermé », par son nom.
- **Un dépôt que la session a touché hors des dossiers recensés** ne se voit pas : relève-le toi-même.
- Un dépôt présent sur le disque mais absent de la carte du projet se traite **et** se signale.
- **Ordre : les dépôts imbriqués et les dépendances avant leur parent.** Un parent poussé avant son sous-module pointe
  vers un commit que personne d'autre ne trouve.

**« Périmètre : vide », et la capitalisation n'écrit rien : va droit à l'étape 8.** Le script vient de vérifier ce que
les étapes 3 à 7 établiraient. **Sauf ce qu'il ne compte pas** : un `conteneur :` du projet lancé hors compose, ou ce que
ton entrée arrête d'autre (des processus). L'étape 6 se fait alors quand même.

## 2. Capitaliser

**Charge la skill de capitalisation que nomme ton entrée (outil `Skill`) et déroule-la en entier**, ses deux volets :
la connaissance et l'outillage. Ne la refais pas de mémoire, ni d'après ce paragraphe : ce qu'un résumé laisse tomber,
c'est justement ce qui coûte le plus à oublier — les corrections reçues, les sources qui ont trompé, le geste refait.

Une contradiction est un arrêt. Si la skill manque, ne l'improvise pas : dis-le et poursuis sans ce volet.
**Garde son compte rendu tel quel** : il entre entier dans celui de l'étape 8.

## 3. Committer, dépôt par dépôt

1. `git status --porcelain` et `git diff` — **lis** avant de stager. Ce que tu n'as pas lu, tu ne le committes pas.
2. Du **code** a changé : lance les tests du dépôt (la commande de son `CLAUDE.md` ou de son README), et garde la
   dernière ligne de leur sortie pour le rapport. Pas de commande connue : dis-le, ne l'invente pas.
3. Les fichiers non suivis **un par un** : un artefact de build, un journal, un dossier de dépendances rejoint `.gitignore`.
4. **Un commit par sujet**, pas par session, avec la convention réelle du dépôt (`git log --oneline -20`) et ses
   règles de process. Décris l'effet, pas la liste des fichiers.
5. Pas de commit vide pour « marquer la fin ».

## 4. Pousser

Sur la branche courante de chaque dépôt, dans l'ordre du recensement, jamais de force. Une branche neuve :
`git push -u origin HEAD`. Si les règles réservent la cible à une demande de fusion, pousse la branche de travail et
donne de quoi la relire.

Un push rejeté : rapporte l'écart (`git rev-list --left-right --count @{upstream}...HEAD`), ne rebase pas d'office.

## 5. Synchroniser les données

Chaque skill de synchro du périmètre, **avant** l'arrêt de ce qui tourne. Aucune : dis-le et passe, n'improvise rien.

## 6. Arrêter ce qui tourne

Rien au recensement, et rien que ton entrée nomme : l'étape se saute. Sinon, seulement ce qui appartient au périmètre, stack par stack, depuis le
dossier du compose : `docker compose -f <fichier> down`, sans `-v`. Ce qui n'est pas identifié reste en vie et part
dans le rapport.

## 7. Vérifier

Lance `cloture.sh verifier` comme ton entrée l'écrit. La clôture n'est pas ce que tu as fait, c'est ce qui est vrai à la
fin. Il sort en erreur si un dépôt reste sale, décalé de son amont, resté en plan, ou si ta
branche n'est pas au distant : c'est un arrêt (avec `sans-push`, c'est attendu, et ça se dit). Un dépôt sans distant n'a nulle
part où pousser : dis-le. Une synchro non confirmée n'est pas une session close non plus.

## 8. Rendre compte

```
## Clôture — <projet, ou rôle et cluster>

### Capitalisation
<le compte rendu de la skill, entier : écrit, corrigé, outillé, proposé, écarté — chaque volet, même vide ;
une ligne si rien nulle part>

Tests : <dépôt> « <dernière ligne de la sortie> », par dépôt dont le code a changé.
| Dépôt | Commits | Push | État final |
Synchro de données : …
Arrêté : …
Non refermé : … (ou « rien »)
```

**Ne résume pas la capitalisation en chiffres** : « 2 pages, 0 outil » cache ce qui a été écarté, et c'est le seul
endroit où l'on peut te contredire. Avec `sans-capi`, dis quand elle a tourné.

**« La session est close »** est une affirmation vérifiée, pas une formule de politesse.
