# Remettre la documentation en ordre

Le seul axe que la revue corrige elle-même, **après un seul accord** donné sur le plan de [la grille](grilles/documentation.md).

**Le plan** est montré avant tout. Chaque retrait dit où vit désormais son
contenu, ou pourquoi il ne vaut plus rien. Une question `AskUserQuestion` : tout · sauf les retraits · rien. Les `À COMPLÉTER` que seul l'humain peut lever partent avec elle.
Sans humain pour répondre, le plan attend au rapport ; il ne s'applique pas.

**Puis, sur une branche à part** (`docs/remise-en-ordre-AAAA-MM-JJ`), un commit par sorte de geste, pour qu'un seul se défasse :

1. **Corriger le faux** d'abord, preuve dans le dépôt. Une contradiction entre deux règles ne se tranche pas : elle se demande.
2. **Déplacer et couper** sans réécrire (`git mv`), et réparer les liens entrants. **Aucune consigne, loi ni décision de l'humain ne se perd ni ne s'adoucit** : compte-les avant et après.
3. **Dédoublonner** : la version la plus juste reste à son étage, les autres deviennent un lien.
4. **Indexer** : chaque page atteinte depuis `CLAUDE.md`, avec son « quand l'ouvrir ».
5. **Compléter** ce que le code prouve ; le reste est `À COMPLÉTER`, jamais inventé. Le socle manquant se pose par `koa:poser-la-memoire`.
6. **Soigner le README** en dernier : il renvoie à des pages qui sont alors en place.

`HISTORY.md` se complète et se résume ; il ne se réécrit pas. Les pages **générées**, les licences et les journaux de version ne se touchent pas. En cluster, chaque dépôt a sa
branche, celle du QG est relue par l'orchestrateur, et un livre de KoA ou une skill se **propose** (`koa:capitaliser`). Un dépôt public ne reçoit aucun nom de client ni d'environnement.

**La fin** : `mesures.py docs`, puis les **mêmes questions** à un agent neuf du même modèle. Si une réponse juste ne l'est plus, ou demande plus de lectures, la remise en ordre a
abîmé quelque chose : corrige avant de rendre. Le compte rendu donne avant et après, les retraits un par un, et la branche à relire. Il ne fusionne pas lui-même.
