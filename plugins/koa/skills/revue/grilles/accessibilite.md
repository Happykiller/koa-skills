# Grille — accessibilité

> `◆` : à faire même en revue rapide. Repère : WCAG 2.2, niveau AA (le numéro du critère entre parenthèses).
> Un outil automatique n'en voit qu'une partie : **zéro alerte n'est pas « conforme »**, et une conformité ne se déclare pas ici.

## Mesurer

`page.mjs` relève : langue de page, titre, images sans alternative, champs et boutons sans nom, cibles de moins de
24 × 24 px, niveaux de titre. Avec `axe-core` à portée (projet ou `REVUE_OUTILS`), il ajoute ses violations, contrastes compris.

Une cible trop petite n'est un défaut que si une voisine est trop proche (exception d'espacement, 2.5.8) : regarder avant de conclure.

## Vérifier à la main

- ◆ **Clavier seul** (2.1.1, 2.1.2) : poser la souris, faire le parcours principal à la tabulation. Tout s'atteint, rien ne piège, Échap
  ferme, et l'ordre suit la lecture (2.4.3).
- ◆ **Focus visible** (2.4.7) et jamais caché sous un en-tête collant (2.4.11). Un `outline: none` sans remplaçant est un défaut.
- ◆ **Contraste** : 4,5:1 pour le texte, 3:1 pour le grand texte (1.4.3) et pour les contours de champs et icônes utiles (1.4.11).
  Dans **chaque thème**, et sur les états désactivé, survolé, en erreur.
- ◆ **Jamais la couleur seule** (1.4.1) : un état se lit aussi par sa forme ou son mot.
- ◆ **Noms** (4.1.2, 1.1.1) : un bouton d'icône dit ce qu'il fait ; une image décorative se tait (`alt=""`).
- **Formulaires** (3.3.1, 3.3.2) : étiquette liée au champ ; l'erreur est nommée, reliée au champ, et annoncée.
- **Changements annoncés** (4.1.3) : une notification, un résultat de recherche, une fin de chargement atteignent le lecteur d'écran.
- **Fenêtres modales** : le focus y entre, y reste, et revient d'où il venait.
- **Structure** (1.3.1) : un titre principal, des niveaux sans saut, de vrais `button`, `a`, `nav`, `main`, `table`.
- **Agrandir** (1.4.4, 1.4.10) : texte à 200 %, et largeur de 320 px, sans perte ni défilement dans les deux sens.
- **Mouvement** (2.2.2 ; 2.3.3 est de niveau AAA, mais ne coûte rien) : une animation longue s'arrête, et `prefers-reduced-motion` est respecté.
- **Connexion** (3.3.8) : le collage du mot de passe et le gestionnaire de mots de passe fonctionnent.
- **Glisser** (2.5.7) : tout glisser-déposer a une autre voie.

## Juger

Un parcours principal impossible au clavier est `BLOQUANT`. Un défaut partagé par un composant commun se rend **une fois**, à
l'endroit du composant, avec le nombre d'écrans touchés.
