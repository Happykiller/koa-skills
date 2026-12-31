# Grille — fiabilité : ne pas tomber, et se relever

> `◆` : à faire même en revue rapide. Les pannes se provoquent **hors production** ; ailleurs, on lit et on raisonne, et on le dit.
> Un garde-fou n'est cru que **vu échouer** (`equipe-devops:realiser-une-revue-de-fiabilite`).

## Ce qui le fait tomber

Dessiner la chaîne d'une requête, du nom de domaine à la base. Pour **chaque maillon** : s'il s'arrête, s'il ralentit, s'il répond faux — que voit l'utilisateur ?

- ◆ **Délais** : tout appel sortant (base, API, message) a un délai maximal, plus court que celui de l'appelant. Sans lui, une dépendance lente fige tout.
- ◆ **Reprises** : bornées, espacées avec une part de hasard, et seulement sur un geste qu'on peut rejouer sans doublon.
- ◆ **Dépendance facultative** : sa panne dégrade une fonction, pas le service. La **couper vraiment**, en local, et ouvrir la page principale ; puis la faire accepter la
  connexion **sans jamais répondre**.
- **Une donnée périmée le dit-elle ?** Servir l'ancien relevé est bien ; sans date ni avertissement, la panne devient invisible.
- ◆ **Saturation** : disque (journaux sans rotation, fichiers temporaires), mémoire sans limite, connexions à la base, files qui grossissent, quotas de tiers.
- **Ce qui expire** : certificats, domaines, jetons, clés d'API. Qui est prévenu, combien de jours avant ?
- **Point unique** : un seul exemplaire de quoi ? Acceptable sur un petit service, s'il est **nommé et accepté**.
- **Démarrage** : dépendance absente, migration ratée, configuration manquante : échec clair, ou boucle de redémarrage ?
- **Arrêt** : les requêtes en cours finissent, les tâches de fond reprennent sans doublon ni perte.
- **Simultanéité** : deux écritures sur le même objet, une tâche planifiée lancée deux fois.
- **Erreur non rattrapée** : une seule requête mal formée peut-elle arrêter le processus ?

## Comment il se relève

- ◆ **Sauvegardes** : la dernière date de quand, **ailleurs** que sur la machine, et **restaurée quand pour la dernière fois ?** Jamais restaurée : non prouvée, `MAJEUR` si les données comptent.
- ◆ **Perte et durée acceptables** : combien d'heures de données, combien de temps d'arrêt ? Personne ne l'a dit : la question va à l'utilisateur.
- ◆ **Retour arrière** : le geste est-il écrit, déjà joué, et que devient une migration de base ?
- **Santé** : la sonde interroge-t-elle ce qui compte, ou répond-elle « oui » tant que le processus vit ? Et ne tue-t-elle pas le service quand c'est la base qui est en panne ?
- **Redémarrage automatique** après une panne et après un redémarrage de la machine.
- ◆ **Alerte** : si le service tombe cette nuit, **qui le sait, par quoi, en combien de temps ?** « Un utilisateur nous écrit » est un constat, sauf choix écrit et accepté.
- **Procédure** : un autre que l'auteur peut-il le relever avec ce qui est écrit ?

## Juger

Le verdict suit l'usage : un service personnel n'a pas besoin de trois zones. Il a besoin d'une sauvegarde restaurée et d'une alerte. Proposer une redondance là où une
restauration en dix minutes suffit est une sur-ingénierie : à mettre dans « à ne pas faire ».
