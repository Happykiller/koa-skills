# Grille — sécurité

> `◆` : à faire même en revue rapide. Repères : OWASP Top 10:2025 (A01 à A10) pour ne rien oublier, ASVS 5.0 pour l'exigence précise —
> à citer en ouvrant son texte. Lecture et tests en local ou en recette ; **rien d'intrusif sur une production**.
> SecOps va plus loin avec son catalogue (`library://equipe/secops`, chapitre `revues-de-sec`).

## D'abord, la carte

Ce qu'il y a à prendre, qui voudrait le prendre, et **par où l'on entre** : lister toutes les routes, tâches, webhooks, sockets et outils MCP, avec pour
chacun qui y a droit et où c'est vérifié. Une ligne sans réponse est le premier endroit à lire.

Un point sans objet ici (pas de webhook, pas de modèle de langage) se dit en un mot, sans commentaire.

## Le code

- ◆ **A01 Accès** : le droit est vérifié **côté serveur**, à chaque requête, sur le **rôle et sur l'objet**. Test : le compte B demande l'objet de A en changeant
  l'identifiant ; un anonyme appelle chaque route réservée. Une vérification conditionnée à une donnée optionnelle ne s'exécute pas quand elle manque.
  Une adresse fournie par l'utilisateur et appelée par le serveur (SSRF) se borne à une liste.
- ◆ **A05 Injection** : requêtes paramétrées, aucune commande système bâtie par concaténation, sorties échappées. Chercher ce qui contourne l'échappement :
  `innerHTML`, `dangerouslySetInnerHTML`, `v-html`, `raw`, `eval`, `exec`, chemins de fichiers venus d'une entrée.
- ◆ **A07 Identité** : mots de passe hachés lentement (Argon2id, bcrypt, scrypt) ; essais limités ; même réponse et même durée pour un compte inconnu ; session renouvelée à la
  connexion, tuée côté serveur à la déconnexion ; cookies `HttpOnly`, `Secure`, `SameSite`. Jetons signés à l'algorithme imposé, qui expirent.
- ◆ **A04 Chiffrement** : TLS partout, aucun secret ni donnée personnelle en clair ; pas de MD5 ni SHA-1 pour protéger ; hasard cryptographique pour tout jeton.
- **A06 Conception** : une protection retournée contre l'utilisateur — le verrou d'un compte ferme-t-il la porte à son titulaire ? — ; l'abus d'une règle métier — rejouer, annuler, montant négatif, deux requêtes en même temps, volume sans limite.
- **A08 Intégrité** : désérialisation d'entrées, webhook ou mise à jour acceptés sans signature.
- ◆ **A10 Exceptions** : une erreur **ferme** l'accès au lieu de l'ouvrir ; aucune pile d'appels ni requête SQL dans une réponse.
- **Requêtes d'un autre site** (CSRF) : toute écriture portée par un cookie est protégée ; CORS ne renvoie pas n'importe quelle origine avec les identifiants.

## Autour du code

- ◆ **A02 Configuration** : en-têtes (`mesures.py http` les relève : CSP, HSTS, `nosniff`, encadrement), mode débogage éteint, comptes par défaut absents, port de base non
  exposé, stockage non public. Vérifier la configuration **résolue**, pas le fichier.
- ◆ **Secrets** : dans le dépôt **et son historique**, les images, le code livré au navigateur, les journaux. Trouvé : dire où, jamais la valeur ; un secret exposé se
  **remplace**, l'effacer ne suffit pas. Arrêt immédiat de la revue s'il ouvre une production.
- ◆ **A03 Chaîne** : l'audit de l'écosystème (`npm audit --omit=dev`, `pip-audit`, `dotnet list package --vulnerable`), puis **pour chaque alerte haute : le code vulnérable est-il
  atteint ?** Verrou de versions présent, scripts d'installation, actions de CI et images épinglées, dépendances abandonnées.
- ◆ **Moindre privilège** : pour **chaque** jeton, clé et compte donné au service, ce qu'il permet **réellement**, et ce que prendrait qui le vole. Lire ses portées
  chez le fournisseur ou les faire lire par son propriétaire : la documentation dit souvent ce qu'il devrait être. Un jeton par usage, avec une expiration ;
  conteneur sans `root`, mémoire et processus bornés ; compte de base limité à la sienne.
- ◆ **Le jour d'après** : un mot de passe, une session ou un jeton est volé. Quel geste, déjà écrit, change l'un, ferme toutes les autres et révoque le dernier ?
- **A09 Traces** : connexions, refus et changements de droits sont journalisés, sans secret ni donnée personnelle, et **quelqu'un en est prévenu**.
- **Abus et déni de service** : taille des corps, durée, débit par client ; une expression régulière ou une requête coûteuse atteignable par un anonyme.
- **Un modèle de langage dans le service** : ce qu'il lit est hostile ; ses outils ont les droits de l'utilisateur, pas ceux du service.

## Prouver

Un contrôle se prouve **deux fois** : l'usage permis passe, puis l'abus est refusé. Un constat confirmé porte le chemin complet, de l'entrée à l'effet, et de préférence
un test qui échoue. Sans chemin, c'est « à vérifier ». Une alerte d'outil est une hypothèse.
