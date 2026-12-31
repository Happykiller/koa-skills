# Grille — ergonomie, IHM et cohérence

> `◆` : à faire même en revue rapide. Un défaut d'écran se prouve par une **capture**, une étape ou un texte cité.
> Repères : les dix heuristiques de Nielsen (H1 à H10) ; « capacité d'interaction » et « adéquation fonctionnelle » d'ISO/IEC 25010:2023.

## Préparer

1. **Nommer trois à cinq parcours** que l'utilisateur vient faire — pas les écrans, les buts : « retrouver une facture ». Le
   README, la KB et les routes les plus appelées les donnent.
2. **Les jouer vraiment**, au navigateur pilotable, du premier écran au résultat, à 390 px puis à 1 366 px, sur un compte et
   des données de test. Compter les étapes, noter chaque hésitation. En lecture de code seule, l'axe est « pas mesuré ».
3. **Relire chaque capture une à une**. Un écran sans erreur de console peut être illisible.

## Le parcours

- ◆ **La promesse** : chaque parcours annoncé (README, page d'accueil) aboutit-il vraiment ? Le résultat est-il juste ?
- ◆ **Premier contact** : un inconnu comprend-il en cinq secondes à quoi sert la page, et quoi faire ?
- ◆ **Le nombre d'étapes** : que peut-on retirer, préremplir, retenir ? (H6, H7)
- **La sortie** : annuler, revenir, défaire. Le bouton « précédent » et une adresse partagée rouvrent-ils le même état ? (H3)

## Les états — là où les défauts se cachent

Pour chaque écran d'un parcours, provoquer les cinq : **vide, chargement, erreur, un seul élément, beaucoup d'éléments**.

- ◆ **Vide** : dit-il pourquoi, et quoi faire ? Un filtre actif cache-t-il des réponses que la recherche dit introuvables ? « Voir les autres » les montre-t-il ?
- ◆ **Le résultat d'un geste se voit-il là où l'on se trouve ?** Un résultat sous le bas de l'écran, ou un message en haut d'une page défilée, n'existe pas.
- ◆ **Attente** (H1) : retour visible en 0,1 s ; au-delà d'une seconde, un signe d'activité ; au-delà de dix, une progression.
  Un double clic envoie-t-il deux fois ?
- ◆ **Erreur** (H9) : dit-elle ce qui s'est passé et quoi faire, dans la langue de l'utilisateur ? La saisie est-elle gardée ?
  Couper le réseau, refuser un droit, laisser expirer la session, pour voir.
- **Débordements** : texte long, grand nombre, nom à rallonge, zoom à 200 %.

## La cohérence (H4)

- ◆ **Même chose, même mot, même place, même forme** d'un écran à l'autre : libellés de boutons, dates, montants, icônes,
  ordre des actions. Relever les variantes : `grep` des libellés, des couleurs et des tailles écrites en dur hors du thème.
- **Hiérarchie** : une seule action principale par écran ; ce qui détruit ne ressemble pas à ce qui valide (H5).
- **Alignements, espacements, tailles** : un petit nombre de valeurs, réutilisées. Comparer deux captures côte à côte.
- **Conventions de la plateforme** : un lien ressemble à un lien, une croix ferme, Échap annule.

## Les mots et les formulaires (H2, H5)

- ◆ Des mots de l'utilisateur, pas ceux du code : aucun identifiant technique, aucun message brut d'API à l'écran.
- ◆ Un champ a son étiquette visible, son bon clavier sur téléphone, son remplissage automatique ; l'erreur s'affiche **près du champ**.
- Un geste irréversible demande confirmation **en nommant ce qui sera perdu**, ou mieux, se défait.
- Langues : aucune clé non traduite, aucun mélange.

## Sur téléphone

- ◆ Aucun défilement horizontal de la page (`page.mjs` le mesure). Actions principales atteignables au pouce, rien sous le clavier.
- Rien n'est accessible au seul survol.

## Ce que cette grille ne dit pas

Elle trouve des défauts, elle ne mesure pas la satisfaction. S'il existe des retours, des recherches sans résultat, des
abandons dans les journaux, ils passent **avant** l'avis du relecteur. Sinon, proposer trois questions à poser à de vrais
utilisateurs, et dire que l'axe repose sur un jugement. Un goût personnel n'est pas un constat.
