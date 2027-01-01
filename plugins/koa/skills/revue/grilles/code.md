# Grille — code et évolutivité

> `◆` : à faire même en revue rapide. Un constat de code dit **ce qu'il coûtera** — un bug probable, un changement plus lent —, sinon c'est un goût.
> Repère : « maintenabilité » et « flexibilité » d'ISO/IEC 25010:2023.

## Où regarder d'abord

Les fichiers **souvent modifiés et gros** : c'est là que la dette se paie.

```bash
git log --since=6.months --name-only --format= | sort | uniq -c | sort -rn | head -20
```

Un fichier laid que personne ne touche est `INFO`.

## Vérifier

- ◆ **Il s'installe, compile et se teste** depuis un clone neuf, avec les seules commandes du README. Lancer, citer la sortie et la durée.
- ◆ **Les tests protègent-ils ?** Casser volontairement une règle métier importante, dans une copie jetable : un test tombe-t-il ? Viser aussi une protection — délai, reprise, limite. La couverture ne répond pas à cette question.
  Tests ignorés, instables, ou qui affirment le défaut.
- ◆ **Une règle, un endroit** : la même règle écrite à deux endroits aura un correctif sur deux. Chercher les règles de droits, de calcul et de format.
- ◆ **Erreurs** : avalées, transformées en valeur par défaut, ou confondues avec « rien trouvé ».
- **Frontières** : la règle métier se teste-t-elle sans base ni réseau ? Dépendances en cercle ? Contrats entre composants vérifiés, ou tenus de mémoire ?
- **Types et entrées** : contournements (`any`, conversions forcées), entrées validées à la frontière.
- **Code mort**, options jamais activées, `TODO` anciens, dépendances inutiles ou en double.
- **Complexité ajoutée sans besoin** : abstraction à un seul usage, réglage que personne ne change.
- **Versions** : ce qui n'est plus maintenu — langage, cadre, base —, et la date de fin de support.
- **Données** : migrations rejouables, contraintes tenues par la base et pas seulement par le code.
- ◆ **Documentation** : ce qu'elle affirme est-il encore vrai ? Vérifier trois affirmations au hasard. Un README faux est pire qu'absent. Si l'axe `documentation` est mené, le lui laisser.
- **Tenir à une seule personne** : ce qu'elle est seule à savoir faire, et qui n'est écrit nulle part.

## Rendre

Cinq constats au plus, les plus coûteux. Une réécriture n'est jamais une correction : proposer le premier pas utile, livrable seul.
