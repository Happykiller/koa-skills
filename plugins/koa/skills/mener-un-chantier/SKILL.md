---
name: mener-un-chantier
description: "Orchestrateur KoA : mener un chantier d'équipe — cadrage, tour de table qui audite, plan et Gantt au QG, missions en autonomie —, puis le finaliser et le livrer. Quand l'humain ordonne un chantier, « finalise … » ou « livre ». Par /koa:mener-un-chantier."
---

# Mener un chantier

Les **gestes** de l'orchestrateur, dans l'ordre. Le **pourquoi** et les **formats** sont au livre `equipe/table`
de la librairie KoA (`library_lire("equipe/table", "*")`), chapitres « Le chantier », « La fiche de mission » et
« Finaliser et livrer » : cette skill n'en recopie rien, elle te dit quoi faire et quand.

Tu **coordonnes, tu n'exécutes pas** : aucune ligne de code, aucun test, aucune revue à la place d'un spécialiste.

**Un chantier dure des heures, parfois des jours, et l'humain n'est pas devant son écran pendant ce temps.** Tout ce
qui demande son intervention se règle **avant le lancement** : au cadrage (§ 1), au tour de table (§ 3) et à la
validation du plan (§ 4). Une fois le plan lancé, l'équipe va **seule jusqu'à la livraison** (§ 6). Une attente de
l'humain après le lancement est un défaut de préparation, pas une étape normale.

**Toute question à l'humain se pose par le choix interactif** (`AskUserQuestion`), jamais en prose numérotée : la règle
et sa forme sont au chapitre « Une table n'est pas un forum » d'`equipe/table`. Cadrage, décisions du plan, validation, livraison :
chaque fois que cette skill te fait demander, c'est un dialogue.

| Variante | Quand |
|---|---|
| `/koa:mener-un-chantier` | l'humain ordonne un chantier : les étapes 1 à 6 |
| `/koa:mener-un-chantier finaliser <feature>` | « finalise … » : l'étape 7 |
| `/koa:mener-un-chantier livrer` | « livre » : l'étape 8 |

## Le registre, les quatre vues et la page de suivi

Le chantier tient dans **une source** : `docs/chantiers/<chantier>/chantier.json`, au format de
`${CLAUDE_PLUGIN_ROOT}/skills/mener-un-chantier/chantier.modele.json` — le plan, les « Fini quand », les risques, les
décisions, les observations, les capacités, le titre de chaque vague (`waves`), la **durée prévue de chaque mission**
(`estimate_min`, le « Prévu » de sa fiche) et le **niveau qu'elle vise** (`model`, `effort` : § 4). Tu n'y écris **ni heure ni état** : qui a reçu sa mission et quand, quelle
`REVUE` a conclu quoi sur quel SHA, quel `BLOCAGE`, KoA les tient dans le journal de la table.

**Actualiser** = `chantier_actualiser` (`table`, `chantier`, `generateur` : `${CLAUDE_PLUGIN_ROOT}/scripts/livrables.py`).
KoA y joint les faits de la Cantina et écrit sous `docs/chantiers/<chantier>/genere/` : `plan.md` (missions, états,
heures, Gantt, blocages, attentes de l'humain), `bilan.md` (pour le pilote), `rex.md` (amélioration continue), `livraison.md` (la
livraison, pour les agents), **`livraison.html`, la note de livraison du métier** (§ 8), **`rex.html`, la page du
retour d'expérience** (§ 9) et **`suivi.html`, la page de suivi de l'humain**. Il y joint aussi le **coût par mission** (modèle,
effort, tours, jetons), qu'il lit dans les transcripts : ne le compte pas, ne le recopie pas, il ne te coûte rien. Il ne
rend que les chemins : ne relis pas les vues pour les recopier, cite-les. Sans cet outil,
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/livrables.py" <chantier.json> --output <dossier>/genere` rend les mêmes vues,
heures et coûts « pas mesuré », états tirés d'un champ `state` que tu tiens alors toi-même.

**La page de suivi se publie telle quelle, elle ne se refait pas.** `genere/suivi.html` porte la forme que l'humain a
validée : l'heure de mise à jour et le temps écoulé tout en haut, l'avancement, « En ce moment » (qui fait quoi, ce qui
peut partir, `human_queue`), le Gantt du plan entier, la durée réelle en couleur face au prévu, le coût par mission. Publie-la en artefact sans la réécrire ni la retoucher : chaque page
refaite par un chantier a perdu un réglage obtenu au précédent. Une forme à changer se demande dans koa-skills, pas dans
un outil du QG. Il en va de même de `genere/rex.html` : suivi, REX et compte rendu d'étude partagent un seul motif,
sombre et doré, que l'humain a choisi — une page technique refaite à la main en sortirait.

**Actualiser, c'est générer puis publier, dans le même tour.** L'humain ne voit que la page publiée : au chantier qui a
fait écrire cette règle, la page a été générée six fois et publiée deux, et l'humain a regardé à 17:20 l'état de 17:00.
La première publication crée l'artefact ; note aussitôt son URL au registre (`suivi_url`) : chaque publication suivante
la reprend, et la réponse de `chantier_actualiser` te la rappelle (`publier`). Ne publie jamais une seconde adresse.

Actualise **à chaque fusion d'une mission**, à chaque vague lancée, et aux jalons : plan soumis, finalisation,
livraison, clôture. Les états ne bougent qu'à l'actualisation : entre deux, la page montre un état figé, et son
indicateur le dit. Ne retouche pas une vue à la main : la suivante l'écraserait — corrige le registre. Passe
`committer: true` : KoA committe le registre et `genere/`, sans tour de plus, et ne pousse pas. Pousse avec ton
prochain envoi de fiches, au plus tard à la clôture ; une réponse sans `commit` veut dire que c'est à toi de committer.

**Chaque livrable se cite par sa référence.** L'humain parle de ces pages dans d'autres discussions et doit pouvoir
désigner chacune sans ambiguïté : le suivi par le **nom du chantier**, le REX par **`REX-<chantier>`**, la note de
livraison par **`LIV-<chantier>`** — le générateur les écrit en tête de leur vue. Le titre de tout artefact que tu
publies commence par cette référence, le nom du chantier écrit en entier : `Suivi <chantier>`, `REX-<chantier> — …`,
`LIV-<chantier> — …`. Un compte rendu d'étude se cite par son identifiant (`ETU-011-1`) : il se rend dans le même
motif par `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/etude.py" <etude.json> --output <dossier>`, depuis une source au
format d'`etude.modele.json`, et se publie tel quel sous le titre `ETU-011-1 — …`. Un titre abrégé (« REX c33 — articles et MEP ») ne se retrouve pas. Tes messages à l'humain
citent la référence avec chaque lien.

## 1. Ouvrir le dossier et cadrer

Au QG, `docs/chantiers/<chantier>/demande.md` : l'ordre de l'humain, tel quel. Commite-le toi-même sur la branche
principale du QG — c'est ton registre, sans relecture. Un nom de chantier court, en minuscules et tirets.

**Puis cadre avec l'humain, en un dialogue** (`AskUserQuestion`), avant toute consultation : quatre questions au plus
par écran, ton choix par défaut en première option, marqué « (Recommandé) » ; au-delà, un second écran à la suite. Tes
questions fixent le point d'arrivée :

- **les livrables, et jusqu'où** : fusionné, finalisé, livré, déployé, constaté sur un environnement ? Ce qu'il
  confirme ici est acquis : une livraison confirmée au cadrage ne se redemande pas aux §§ 7-8 ;
- **ce qu'il regardera pour dire « c'est fait »** : les critères d'acceptation du chantier ;
- **les contraintes et le hors-périmètre** ;
- **son absence** : à partir de quand, pour combien de temps. Le plan en tient compte : ce qui se fera la nuit doit
  être permis avant ;
- **ce qu'il veut trancher lui-même** quoi qu'il arrive. Le reste ira au mandat (§ 4) ;
- **à qui s'adresse la note de livraison** : les équipes, pays ou rôles qui vont se servir de ce qui sera livré.

Ne pose que les questions dont la demande ne donne pas déjà la réponse. Les réponses vont au registre
(`result`, `done_when`, `out_of_scope`, `framing`, `audience`), et **`delivery`** : `true` si le chantier livre, `false`
sinon. C'est lui qui fait réclamer la mission COM au plan (§ 4) ; absent, chaque actualisation le redemande.

**Le quota de sa semaine se relève avec lui.** Le REX chiffre le coût du chantier en part de son quota hebdomadaire,
son indicateur principal (`REX-<chantier>`, carte « Coût »). C'est une donnée de son compte : **KoA ne la lit pas, et
toi non plus** — ni compte, ni page, ni fichier de session. Dis-lui au cadrage qu'elle lui sera demandée au lancement
(§ 4) et à la clôture (§ 9), qu'il la lit à son cockpit, et demande-lui s'il accepte de la donner. S'il refuse, écris
au registre `"quota_week": {"start": null, "end": null}` : le REX donnera une **estimation** au prorata des jetons, qui
le dit, et aucune actualisation ne la redemandera.

**Ta session porte encore un chantier clos ?** Demande d'abord à l'humain une session neuve (`/clear`) : ce contexte
se relit à chaque appel du chantier qui commence, et il en a pesé plus de la moitié des jetons. Ta `REPRISE` et le QG
portent ce qu'il faut savoir.

## 2. L'inventaire

`agents_lister` puis `cantina_tables` : qui est là, **combien de chaque rôle**, ce qui reste du budget. Écris-le au
registre (`team`). Deux sessions du même rôle sont deux files de travail. Un rôle qui manque s'ouvre
(`agent_ouvrir`) ou se demande à l'humain — jamais supposé présent. **Un chantier neuf part d'agents neufs** : une
prise de poste coûte peu, le contexte d'un chantier clos coûte à chaque appel. Dans le même chantier, un rôle passé et
fermé **se reprend** : `agent_ouvrir` avec `reprendre` et l'identifiant de conversation noté au registre. **Sur ce
poste seulement** : une conversation reste dans la distro où elle a tourné, et le registre, lui, voyage par git. Sur un
autre poste que celui noté, ne passe pas `reprendre` — KoA le refuserait — : ouvre un agent neuf avec une fiche qui
porte le contexte utile, et remplace l'identifiant et le poste au registre à sa fermeture.

**Chaque agent s'ouvre à son niveau.** Un agent ne change ni de modèle ni d'effort en cours de session : c'est à
l'ouverture que tu le décides, par `agent_ouvrir` (`modele`, `effort`), d'après les missions qu'il portera (§ 4).
Ouvert sans rien demander, il prend le défaut du compte, que l'éditeur peut changer sans prévenir — c'est ainsi que
toute une équipe tournait au même niveau, de la corvée à la conception. Note le niveau de chaque session au registre
(`team` : « @cluster-a-tech (sonnet, high) »). Deux niveaux pour un même rôle sont deux files de travail : un second
agent du rôle, si le budget le permet ; sinon, la file prend le plus haut niveau de ses missions. Changer le niveau
d'un agent ouvert, c'est le clore puis le reprendre (`agent_ouvrir` avec `reprendre`, `modele`, `effort`) : une prise
de poste de plus, à garder pour une erreur de plan.

**Tes propres corvées aussi se délèguent.** Ta session tient le plus haut niveau du chantier, puisqu'elle cadre, arbitre
et fusionne : tout ce que tu fais toi-même se paie à ce niveau. Ce qui ne demande pas ton jugement part à un sous-agent,
comme dans les fiches : un rejeu que tu dois faire au § 6 (une preuve qui manque ou se contredit) à `koa:rejoueur`, une
retouche entièrement dictée du registre ou de plusieurs fiches à `koa:executant`, trois lectures ou plus pour une même
question (journaux d'un environnement, état d'une branche, inventaire du dépôt) à `koa:explorateur` — qui ne lit que fichiers
et shell : une page publiée (artefact), lis-la une fois et écris-la dans un fichier, puis confie-lui ce fichier (issue #37
de KoA : la lecture est revenue à l'orchestrateur). Tu gardes ce qui
engage le chantier : le cadrage, le plan, les arbitrages, le contrôle d'une `REVUE`, la fusion. Ne délègue pas ce que KoA
te donne déjà sans frais (`chantier_actualiser`, `cantina_attendre`), ni ce qu'un seul appel règle.

## 3. Le tour de table : consulter et auditer

Une `CONSULTATION`, **un seul envoi** (`cantina_dire`, `a` : toutes les adresses des spécialistes concernés).
Puis `cantina_attendre`, sans adresse : il rend chaque `AVIS` en entier, sans `cantina_courrier` derrière. Tu ne débats pas :
tu consolides dans `avis.md`, et chaque contradiction devient une **décision à l'humain**, avec ses options.

**`avis.md` garde le texte de chaque contrôle de revue** qu'un `AVIS` annonce : son identifiant, ce qu'il vérifie, la commande
ou le critère. Un identifiant seul ne dit rien hors de la table, qui vit sur ce poste et ne voyage pas avec git : repris
ailleurs, le chantier c38 du cluster A a dû reconstituer les siens.

**Le tour de table n'est pas seulement consultatif : c'est un audit.** La `CONSULTATION` le demande en toutes lettres,
et chaque `AVIS` le rend dans ses rubriques « Prêt à travailler seul » et « Mandat proposé » (format au livre
`equipe/table`) :

- **chaque geste du découpage qui sort du dépôt de l'agent est essayé maintenant, à blanc** : une lecture, un
  `--dry-run`, une transaction en lecture seule, `coffre_lister`, `wsl_sante`, un outil appelé à vide. Un refus du
  classifieur doit tomber à ce moment-là, pendant que l'humain est là, et pas la nuit. Les refus ne sont pas
  constants : seul un essai réel dit si un geste passe ;
- **l'environnement aussi** : outils installés et leurs versions, ressources du poste, ce qu'un redémarrage perd,
  secrets et comptes présents au coffre, comptes de recette ;
- **un `AVIS` sans rubrique « Prêt à travailler seul » se redemande**, comme une `CLÔTURE` sans « Outillage ».

**Audite-toi aussi** : tes propres gestes sortent du dépôt — écrire un réglage, fusionner et pousser sur chaque
dépôt, supprimer des branches à la clôture, publier la page de suivi. Un orchestrateur figé sur une permission fige
toute l'équipe.

**Relis les attentes des chantiers précédents** (`genere/rex.md`, « Attentes de l'humain ») : une permission déjà
accordée dans un onglet et que la seed ne porte toujours pas reviendra.

**La source des permissions est versionnée, le poste n'en est qu'une copie.** Claude Code ne lit `autoMode` que dans
`~/.claude/settings.json` de chaque distro, jamais dans un dépôt : le bloc ne voyage pas avec git, il se pose **par
poste**, et un chantier repris sur un autre poste part sans les accords du premier. Quand le projet versionne ses blocs
(un fichier par rôle au QG), vérifie toute l'équipe au tour de table, sans ouvrir d'agent : `automode_lire`, un
`distro=/chemin/de/la/source.json` par distro. Une distro en écart se remet d'un seul geste, `automode_poser` : l'humain
confirme une fois pour toutes, KoA ajoute ce qui manque et ne retire rien ; `aligner` retire aussi ce que la source ne porte
plus, chaque retrait montré à l'humain. Une distro « pas lue » n'est pas à jour. Ce
que le poste porte **en plus** de la source se classe : réécrit dans la source, ou ponctuel avec sa raison. Aucune
ligne de la liste de départ ne demande à l'humain de taper un script dans chaque onglet.

Range l'audit au registre (`readiness` : `role`, `gesture`, `touches`, `state` = `éprouvé` | `à poser` | `impossible`,
`proof`). `genere/plan.md` en fait la **liste de départ**.

## 4. Le plan et son Gantt

Le plan au format de « Le chantier », écrit dans `chantier.json` : features et leurs branches `feature/<nom>`,
missions rangées en **vagues** (`wave`, `depends_on`), « Relu par » tiré de la matrice « Qui intervient ».
Actualise : `genere/plan.md` porte le tableau et le Gantt.

**Le niveau de chaque mission** (`model` : `sonnet`, `opus`, `haiku`, `fable` ; `effort` : `low`, `medium`, `high`,
`xhigh`, `max`). La dépense suit la difficulté, pas le rôle : un même Tech renomme un champ et conçoit un schéma. Pars
de cette grille, et écarte-t'en en le disant au plan :

| La mission | Modèle | Effort |
|---|---|---|
| mécanique : appliquer un patron, monter une version, recopier, rejouer un outil du `MOTEUR.md` — « Fini quand » vérifiables par une commande | `sonnet` | `medium` |
| relevé, inventaire, lecture de journaux, sans décision | `sonnet` | `low` |
| développement courant, C1 | `sonnet` | `high` |
| développement C2, jalon d'intégration, correction d'un `BLOQUANT` | `opus` | `high` |
| conception, migration de données, C3, diagnostic qu'une première tentative n'a pas tranché | `opus` | `xhigh` |
| revue | le niveau de la mission relue, au moins | |

`max` et `fable` ne se posent que sur décision de l'humain, au cadrage : ils coûtent sans borne. Le niveau se présente
avec le plan (§ 4, la validation) ; `genere/plan.md` le met face au niveau mesuré, mission par mission (« Visé »,
« écart »). Ta propre session, ouverte par l'humain, tient son niveau de lui ou de sa seed (`agent.effort`).

**Jalons d'intégration.** Quand deux missions se rencontrent — une API et son consommateur, un schéma et ce qui le
lit, une configuration, une migration —, le plan porte un **jalon** : une petite mission `I<n>` de la vague qui suit,
qui dépend des deux, avec son contrat en une phrase, son exécutant (celui qui consomme, en général) et la commande
ciblée du projet qui prouve la rencontre, sur la tête de la feature où les deux sont fusionnées. Elle part dès que
les deux sont closes, comme toute vague ; un `BLOQUANT` y ouvre une correction tout de suite, pas en finalisation.
Pas de jalon sans risque d'incompatibilité nommé (`risks`, avec `signal` et `status`), et un jalon ne remplace ni la suite complète ni la recette
finales.

**La mission COM, dès que le chantier livre** (`delivery: true`). La note de livraison du métier (§ 8) est une mission
du plan, posée ici avec les autres, `"kind": "com"` — pas un ajout de fin de chantier : ajoutée après la mise en
production, elle a coûté une heure de plus, et c'était la cinquième fois sur le même cluster.

- **Le PO l'exécute**, pour le texte et le rendu : chaque capacité (`who`, `steps`, `rules`, `notes`) et `delivery_note`,
  sur une branche du QG `livraison/<chantier>`. Il ne touche à rien d'autre du registre, pour que la fusion passe sans
  conflit, et relit le rendu à sec avec la commande sans outil du début de cette skill (`genere/livraison.html`).
- **La QA la relit et prend les captures**, sur l'environnement de recette, avec son compte de recette, sous
  `docs/chantiers/<chantier>/captures/`. Une capture impossible se dit (`no_screenshot`).
- **Elle part après le constat sur l'environnement de recette** (`depends_on` : la mission du constat ; sans
  environnement de recette, la dernière finalisation). La note se prépare pendant que la livraison se fait.
- Les capacités restent `finalized` dans sa branche : `delivered` ne se pose qu'au § 8, la livraison faite.

Sans PO ou sans QA à la table, ouvre-les à l'inventaire (§ 2), ou dis au plan qui tient leur part. **`chantier_actualiser`
rend des `signaux`** : un plan qui livre sans mission COM, une mission sans « Prévu », un quota non relevé au lancement,
une action sans identifiant ; à la clôture, un quota non relevé, une action sans ROI, des observations sans niveau
d'atteinte. Chacun se corrige au registre — avant de présenter le plan pour ceux du plan —, et chacun s'y fait taire :
un relevé que l'humain ne donne pas s'écrit `null`, une observation qui n'est pas un défaut porte `defect_reached: ""`.

**Le plan validé est un contrat d'autonomie.** Présente à l'humain le plan (le lien de la page de suivi, `genere/plan.md`)
et ce qui suit, en un message ; puis pose-lui **toutes** les décisions prévisibles et la validation du plan **en
dialogue**, à la suite, pour qu'il règle tout d'un coup avant de partir :

- **la liste de départ** : chaque ligne « à poser » de l'audit, avec son rôle et le geste exact attendu de lui — le
  bloc `autoMode` à confirmer (`automode_poser`), un secret à verser au coffre, une commande `!` à lancer dans tel onglet. **Une
  décision n'est pas une permission** : un ordre de livrer n'autorise pas le classifieur à laisser lire
  l'environnement livré. Il faut les deux, et la liste les sépare. Un accord écrit dans un onglet ne vaut que pour
  cette session : préfère ce que la seed portera encore au chantier suivant ;
- **le mandat**, nourri des « Mandat proposé » de chaque rôle : **large par défaut**, il te confie tout ce qui
  survient après le lancement — une exception de dépendance courte quand la sécurité conclut à une exposition nulle,
  un compte de recette pour un geste d'administration, un écart du constat final dans le périmètre —, sauf ce que
  l'humain s'est réservé au cadrage. Sa réponse va au registre (`decisions`) ; tu t'y réfères quand tu tranches, et tu le dis à la table ;
- **la promesse** : après sa validation et une liste de départ verte, tu ne le sollicites plus avant la livraison,
  sauf panne ;
- **le relevé du quota** (s'il l'a accepté au cadrage, § 1), dans le dernier écran avant le lancement : le pourcentage
  de sa semaine et l'heure de son renouvellement, lus à son cockpit. Au registre : `quota_week.start` — `at`, l'heure
  du relevé ; `pct`, de 0 à 100 ; `resets_at`, le renouvellement. Une valeur qu'il ne donne pas ne s'invente pas :
  `"start": null`. **Si le renouvellement tombe avant la fin prévue du plan** (le Gantt), dis-le-lui : s'il est là
  juste avant, qu'il te dise à la table le pourcentage atteint ; sinon la semaine finie sera estimée, et le REX le dira.
  Ce relevé sert aussi au bandeau de la page de suivi, qui montre le quota consommé pendant le chantier.

**Rien ne part avant sa validation, ni tant que la liste de départ n'est pas verte.** Chaque geste que l'humain a posé est réessayé à blanc
par l'agent concerné, qui le confirme ; la ligne passe alors à `éprouvé`. Puis, au lancement de la vague 1, une
`CONSIGNE — exécution autonome` adressée à `@tous` : le mandat, la file de l'humain, et la règle du § 6,
« atteindre l'objectif, ne pas attendre ».

## 5. Les missions

Pour chaque mission de la vague : sa fiche `missions/M<n>.md`, **SMART** — un résultat, des « Fini quand » mesurables
et numérotés, atteignable par son seul exécutant, des « Contraintes », un « Prévu » — reporté en `estimate_min` au
registre, faute de quoi ni l'avancement ni la couleur des durées ne se lisent —, commitée ; un message
`MISSION M<n>` qui en donne l'adresse au SHA, envoyé **à l'exécutant et à ses relecteurs ensemble** — un exécutant dont la session n'est pas au niveau de la mission
est une erreur de plan, pas un détail : corrige l'attribution avant l'envoi. Le message porte aussi ses lignes `Pour :` et
`Prévu :` (le format du livre `equipe/table`) : **KoA les lit**. Il signale au pilote une mission qui dépasse son « Prévu » de
moitié sans nouvelle (`MISSION EN DÉPASSEMENT`), et dit à l'auteur d'un `RÉSULTAT` ou d'une `REVUE` qui manque celui qui
l'attend. La fiche dit à qui répondre : le `RÉSULTAT` aux relecteurs
qu'elle nomme, **pas à toi** tant qu'il y en a un, et à toi `BLOCAGE` et `QUESTION` ; la `REVUE` qui accepte à toi, celle qui
refuse à l'exécutant. Rappelle-le dans chaque fiche : au chantier c30 du cluster A, une `REVUE` acceptée partie à
l'exécutant a laissé une file arrêtée 1 h 50. Te mettre en copie te réveille pour
un message sur lequel tu n'as rien à faire. Les missions d'une vague partent ensemble. Un secret se cite par son identifiant au coffre (`coffre_lister`), jamais par sa valeur.
L'heure de départ est celle du message : ne la note pas.

**Une suite donnée à un agent est une mission, avec sa fiche**, jamais une ligne au bas d'une `RÉPONSE` (« Suite : C39Q3 »).
Sans en-tête `MISSION` ni « Prévu », KoA ne la date pas et ne la voit pas dériver : au chantier c39, une grille confiée ainsi a
dormi 69 min, l'agent ayant écrit « je prends » avant de finir son tour. Un agent qui prend lance le travail dans le même tour.

**Le `RÉSULTAT` clôt la part de l'exécutant** : seul un refus lui revient. Il n'attend pas la `REVUE` qui accepte, et tu ne la lui
relaies pas : une copie le réveillerait pour ne rien lui demander.

**Chaque fiche nomme ses gestes délégables** (rubrique `Gestes délégables`) : ce que l'exécutant confie à un sous-agent
moins cher, et lequel — un rejeu compté (suite, porte, régénération à sec, assembleur à sec) à `koa:rejoueur`, une
transformation entièrement spécifiée à `koa:executant`, trois lectures ou plus pour une même question à
`koa:explorateur`. Sans elle, l'agent fait tout lui-même, à son niveau : au chantier c30, six rôles sur sept n'avaient
délégué aucun geste avant qu'une consigne nomme les gestes délégables. « Aucun » se dit, il ne s'omet pas.

**Une fiche s'écrit sans que le shell l'interprète** : l'outil d'écriture de fichier, ou un heredoc protégé
(`<<'EOF'`), puis une substitution explicite. Un `<<EOF` nu exécute, au moment de l'écrire, les commandes que la fiche
cite entre accents graves.

## 6. Superviser et clore les missions

`cantina_attendre`, sans adresse : il rend le courrier. Une mission qui dépasse son « Prévu » de moitié sans nouvelle
est une dérive : fais le point avec l'exécutant — recadrer, découper ou replanifier. KoA te la signale
(`MISSION EN DÉPASSEMENT`) quand le message de la fiche porte son « Prévu » ; à chaque réveil, relis quand même les missions
en cours face à leur « Prévu » : un dépassement révèle souvent une réponse partie ailleurs. Le `RÉSULTAT` va aux relecteurs de la
fiche, et c'est la `REVUE` qui te réveille et qui prouve ; une fiche sans relecteur te l'adresse, et **son `RÉSULTAT` la
clôt au suivi** : contrôle-le, et ne consigne de `REVUE` que pour la refuser (`REVUE M<n> — REFUSÉ, …`), qui la remet en
reprise. Une mission dont le travail passe dans une autre ne reste pas au plan : marque-la au registre
`"state": "abandonnée"`, et nomme en `note` la mission qui l'a absorbée — laissée telle quelle, elle se lit « à venir », puis
« non lancée » au bilan. À chaque `REVUE` acceptée, **contrôle sans rejouer** : chaque « Fini quand » y porte sa
commande et son verdict, sur le SHA complet que tu vas fusionner. Tu ne rejoues toi-même que ce qui manque, se
contredit, porte sur une autre tête ou un autre environnement, ou touche un risque critique ; à partir de C2, au moins
une preuve par Owner. Une preuve vaut pour sa tête : un commit de plus l'invalide, et le critère se rejoue ou passe en
« Pas vérifié » (`unverified`). Puis fusionne **par git, le SHA de la `REVUE` et rien d'autre**, dans la branche de la
feature, et pousse :

```bash
git fetch origin && git switch <base> && git merge --ff-only origin/<base>
git merge --no-ff <SHA complet de la REVUE> -m "M<n> — <le résultat>"
git push origin <base>
```

Ni PR, ni `gh`, ni CI à attendre : la preuve est celle que le relecteur a rejouée sur ce SHA, et la forge n'est qu'un
dépôt distant. Un conflit n'est pas à toi : `git merge --abort`, et l'exécutant met sa branche à jour, annonce une
nouvelle tête, que le relecteur relit sur le delta. **Fusionnée, réponds à qui l'attendait** : chaque `BLOCAGE` qui
nomme cette mission reçoit, dans le même tour, `RÉPONSE M<k> — M<n> fusionnée dans <base>, <SHA de fusion>`, et la
dépendance qu'il révélait entre au `depends_on` de la mission qui attendait — sans cette réponse, l'exécutant attend
une fusion déjà faite. Une vague close
lance la suivante, et s'actualise. **Un plan validé n'est pas un ordre de finaliser** : c'est le cadrage qui dit
jusqu'où aller. S'il ne dit rien, demande-le à l'humain en dialogue, avec les preuves, la dernière vague close. Un défaut non bloquant va au « Suivi » (`follow_up`) ; un changement de périmètre est un **avenant**.

**Atteindre l'objectif, ne pas attendre.** Après le lancement, un obstacle — un mot de passe changé, un compte
absent, un outil qui manque, un environnement occupé, une donnée inattendue — **se résout**. Ce n'est pas une
question à l'humain : il n'est pas là, et le chantier est fait pour avancer sans lui. Toi et chaque agent, devant un
obstacle :

1. **Comprendre le problème** : la cause, pas le symptôme. Une solution à un problème mal compris en crée un second.
2. **Chercher au moins deux solutions**, et pour chacune son **impact** : ce qu'elle touche, qui elle gêne, si elle
   se défait.
3. **Prendre la meilleure**, sur des principes simples :
   - **ne rien casser** : ni données, ni configuration, ni travail d'un autre ;
   - **réversible** plutôt que définitif ;
   - **cohabiter avec les humains** qui utilisent la même plateforme : on ne touche pas à leurs comptes, à leurs
     données ni à leurs réglages. On crée **sa propre ressource**, nommée comme telle, et on la retire à la fin.
     Exemple : le mot de passe de l'administrateur a changé ; la QA crée un administrateur réservé à sa recette
     (`qa-recette-…`, décrit comme tel), l'utilise, puis le supprime ;
   - **le moins de surface** : le plus petit droit et la plus courte durée qui suffisent.
4. **Tracer** le choix dans le `RÉSULTAT` : le problème, les options écartées et pourquoi, ce qui a été créé et
   quand c'est retiré. Ce qui doit être retiré entre au « Fini quand » de la mission.
5. **Ne pas boucler** : deux tentatives sur la même cause, et l'agent s'arrête sur ce point. Il dit en `BLOCAGE` à
   toi ce qu'il a essayé ; tu tranches, par le mandat ou par une autre voie. Si ta voie échoue aussi, c'est
   **impossible** : le point va à **la file de l'humain** (`human_queue` : `gesture`, `by`, `why`, `default`, `how`),
   avec le défaut réversible le plus sûr, et **tout le reste continue**. La file se présente à la fin du chantier.

**Les décisions se prennent en autonomie.** Le mandat est **large par défaut** : après le lancement, tu tranches tout
ce qui survient — un risque à accepter, un écart à corriger, un choix fonctionnel mineur — sauf ce que l'humain s'est
réservé au cadrage. Tu tranches par la même démarche (comprendre, peser, prendre le plus sûr et le plus réversible),
tu traces la décision au registre (`decisions`), et le compte rendu final les lui présente toutes.

**Un refus de permission se résout par un geste permis.** Le classifieur, le garde-fou et le dépôt distant sont des
protections : on ne les esquive ni par un autre chemin, ni par un autre agent. La solution passe par un geste qu'ils
accordent — créer un compte de recette réservé à la QA est un geste permis, qui ne prend rien à personne ; utiliser le
compte d'un humain ou lire son mot de passe n'en est pas un. Sans solution permise, le point va à la file, et le
reste continue. Les permissions se posent largement au tour de table, pour que ce cas reste rare.

Un agent figé sur une boîte de permission ne peut rien faire d'autre : quand KoA le dit à la table, donne son
travail indépendant à un autre s'il le peut, et range la cause pour le REX.

**Un accord du chantier rejoint sa source le jour même.** Boîte d'onglet, `permission_demander`, `automode_demander` :
ce que l'humain accorde n'est écrit que dans les distros de ce poste (le Journal de KoA note lequel). Réécris-le en
famille dans la source versionnée du rôle — ou fais-le réécrire par lui — avant la fin de la journée : sinon le même
refus reviendra sur le poste suivant.

**Le quota juste avant son renouvellement.** Quand le chantier traverse le renouvellement relevé au lancement
(`resets_at`), le pourcentage atteint juste avant clôt la semaine finie : si l'humain te le donne à la table, ajoute-le
à `quota_week.before_reset` (`at`, `pct`) ; ce qui suit se lit au relevé de clôture. Ne le lui demande pas : il n'est pas là, et une question laissée à l'humain est une attente que le REX compte. Sans ce
relevé, le REX estime la semaine finie au rythme de la nouvelle, et l'écrit.

**Une dérive se date quand elle survient.** Un temps perdu que ni le journal ni le Gantt ne voient — une base non
gelée, un second déploiement, une reprise à la main — se range aussitôt en observation au registre, avec son début
et sa fin (`lost_from`, `lost_to`, § 9) : une dérive datée se recoupe avec les arrêts et les attentes au lieu de s'y
ajouter, et des heures se retrouvent mal à la clôture.

## 7. Finaliser une feature

Mets la feature à jour de `develop`, fige une tête, et envoie-la en **un message** à ceux qui la finalisent : TECH
(suite complète, bout-en-bout d'API), QA si un parcours change (recette au navigateur), SecOps si la surface de
sécurité change. **Une pile à la fois** : la fiche le dit, et chacun lit `wsl_sante` avant de monter la sienne. Chaque
`BLOQUANT` devient une mission de correction sur la feature, puis on rejoue le delta. Tout accepté : fusionne dans
`develop` la tête que les `REVUE` citent, par le geste du § 6 (`git merge --no-ff <SHA>`, puis `git push origin
develop`). Tiens les capacités de la feature au registre (`capabilities`, `finalized`) et actualise.

## 8. Livrer

Sur l'ordre de l'humain seulement : celui du cadrage, ou un ordre donné ensuite. Une mission au SecOps : sa passe sur tout ce que `develop` porte depuis la
dernière livraison ; ses `BLOQUANT` ouvrent une vague de corrections, finalisée, avant de reprendre. Une mission
au DevOps : la version de **chaque composant touché**, et d'eux seuls, sur `release/<version>`, que tu fusionnes
dans `develop`. Puis fusionne dans `master` la tête de `develop` que le SecOps a revue, par le même geste (`git merge
--no-ff <SHA>`, `git push origin master`) ; DevOps pose l'étiquette. Déployer n'est fait que si l'ordre le dit.

**La note de livraison est la mission COM du plan** (§ 4) : le PO l'écrit, la QA la relit et la capture, pendant que la
livraison se fait. Elle s'écrit **pour le métier** : le public du cadrage (`audience`), qui ne code pas et n'a pas suivi
le chantier. Il doit y apprendre ce qui change dans son travail, les règles et process nouveaux, et comment s'y prendre,
captures à l'appui. La fiche de la mission COM donne à chaque capacité :

- **qui est concerné** (`who`) et **le geste pas à pas** (`steps`), dit comme on l'explique à un collègue : où
  cliquer, ce qui s'affiche, ce qui se passe si on ne confirme pas ;
- **la règle ou le process qui change** (`rules`), ses limites et ses prérequis ;
- **une capture par écran du geste** (`screenshots`, chacune légendée), prise par la QA sur l'environnement de recette
  où la livraison a été constatée, avec son compte de recette, et rangée sous `docs/chantiers/<chantier>/captures/`.
  Une capture impossible se dit (`no_screenshot`, avec sa raison) : jamais un trou ;
- au besoin, des encarts (`notes` : `info`, `astuce`, `attention`, `nouveau`).

Et elle demande `delivery_note` : un titre qui dit le bénéfice, un sous-titre d'une phrase, la date, l'essentiel en
trois à cinq points (`highlights`), **ce qui a été vérifié, où et avec quels comptes, et ce qui ne l'a été que par les
tests** (`verified`), les règles et process de l'application (`rules`), les questions qu'on posera (`faq`), la suite
(`next`). **Ni SHA, ni identifiant de mission, ni nom de session, ni jargon d'équipe** : ce que le métier ne
comprendrait pas n'y entre pas.

**Une fois la livraison faite** — et elle seule —, fusionne au QG la tête que la `REVUE` de la mission COM cite, passe
les capacités livrées en `delivered`, et actualise : `genere/livraison.html` est la note. Publie-la en artefact **avec
ses captures**, chacune à son chemin `captures/<nom>` (l'outil `Artifact`, paramètre `files`), et note son URL au
registre (`livraison_url`) ; elle se republie à la même adresse. Comme la page de suivi, elle se publie telle quelle : une forme à changer se demande dans
koa-skills. `genere/livraison.md` reste pour les agents.

## 9. Clore le chantier

**La livraison se règle avant** : faite, ou écartée par l'humain au cadrage. S'il n'en a rien dit, pose-lui la
question. Rouvrir un agent clos pour livrer coûte une prise de poste de plus.

`cantina_releve` pour les chiffres de la table. Range au registre les observations du chantier (`observations` : le
fait, sa preuve, la cause établie ou l'hypothèse, le coût s'il se mesure, la portée, l'action ; un doublon porte
`duplicate_of`), **la plus coûteuse en tête** — la page du REX les montre dans l'ordre du registre —, et
`rex_summary`, une phrase : ce que le chantier retient, en tête de la page. Puis actualise : `genere/rex.html` est la
rétrospective de l'humain, les actions d'abord, chaque observation en carte, citable (`REX-<chantier> / O3`) ;
publie-la telle quelle et note son URL au registre (`rex_url`) ; `genere/rex.md` et `genere/bilan.md` restent pour
les agents, avec les mesures que le journal permet. **Chaque attente de l'humain après le lancement est une observation**, rapprochée de
l'audit : le geste était-il à la liste de départ ? Si oui, pourquoi l'essai à blanc ne l'a-t-il pas montré ? Sinon,
quelle rubrique de l'`AVIS` l'aurait fait voir ?

**Ce que lisent les indicateurs et les cartes d'action.** Le REX note le chantier sur trois points (qualité, rapidité,
coût) et trie les actions par retour sur investissement : il calcule, tu relèves. Chaque observation porte, en plus :

- **`defect_reached`**, si elle est un défaut, le plus loin qu'il est allé : `porte` (arrêté par une revue), `develop`
  (develop cassé), `recette` (vu sur l'environnement de recette), `metier` (vu par un utilisateur) ; `""` si elle n'en
  est pas un. Sans aucune observation qui le dise, la qualité reste « non mesurée » : ne pas regarder n'est pas ne rien
  trouver ;
- **le temps perdu** qu'aucune mesure du journal ne porte (une dérive de process) : `lost_min`, et, si tu les as,
  `lost_from` et `lost_to` — datée, la perte ne se compte qu'une fois avec les arrêts et les attentes. Ne déclare pas ce
  que le journal mesure déjà : attentes de l'humain, reprises après refus, dépassements du « Prévu » ;
- **son action**, avec un **identifiant stable** `action_id` (`A1`, `A2`… : unique au chantier, il ne change plus une
  fois posé, même quand le tri change ; une nouvelle action prend le numéro suivant) ; l'**effort** et le **gain**, en
  minutes par chantier comparable (`effort_min`, `gain_min`) avec leur texte d'explication (`effort`, `gain`), et le
  **ROI** (`roi` : `très élevé`, `élevé`, `moyen`, `faible`) — seulement s'il s'écarte de celui que le générateur
  calcule du gain et de l'effort. Plusieurs actions : la liste `actions`, chacune avec ses champs. Au premier rendu, la
  page numérote ce qui n'a pas d'identifiant et le signal te donne les numéros : recopie-les au registre. Une action
  portée ensuite le dit (`action_state` : « fait le 13/12 : … », « en cours », « abandonné : … »).

**N'écris jamais ces valeurs dans le texte de l'action** : la page les affiche en jauge et en barres, une copie dans
le texte se périme. Une note que le calcul donne mal se remplace par `kpi_rex` (`cle` : `qualite`, `rapidite` ou
`cout` ; `etoiles` de 1 à 5 ; `valeur` et `detail`, qui disent pourquoi) : la carte le dit, avec la note calculée à
côté, et l'écart se voit. Ne pose pas une note que le calcul donne déjà.

**Le niveau aussi est une observation.** Le bilan compte les missions hors du niveau visé : chacune dit pourquoi — une
attribution changée en route, une session ouverte sans niveau. Une mission qui a coûté beaucoup de tours au niveau bas
(reprises, revues refusées) visait trop bas ; une corvée en `opus` visait trop haut. Range l'écart qui se répète au QG,
comme règle de grille pour ce cluster.

**La page de suivi devient le bilan.** Passe au registre `closed: true`, les critères d'acceptation du cadrage confrontés
au résultat (`acceptance` : `criterion`, `state` — `réalisé`, `non réalisé` ou `pas vérifié` —, `evidence`) et les
obstacles résolus seuls (`resolved` : `obstacle`, `solution`, `removed`), donne à chaque risque son état de fin
(`levé`, `survenu`, `écarté`… : un risque resté `ouvert` se lit « ouvert à la clôture »), et **le relevé du quota de
clôture** (`quota_week.end` : `at`, `pct`, `resets_at`), que tu demandes à l'humain en dialogue au moment de clore. S'il
n'est pas là, clos sans l'attendre et note le relevé à son retour, s'il n'a pas servi son compte entre-temps ; sinon,
ou s'il ne le donne pas, `"end": null`, et le coût reste une estimation. Si la semaine s'est renouvelée pendant le
chantier sans relevé juste avant, demande-lui aussi, s'il l'a lu, le pourcentage atteint avant (`before_reset`).
Actualise et publie à la même URL : l'humain lit le chantier en tête de la page qu'il suivait, sans cloner le QG.
Les `.md` de `genere/` restent pour les agents.

Le `COMPTE RENDU` final s'adresse à l'humain qui revient : consigné sans destinataire, il donne **d'abord le lien de la
page de bilan**, puis celui de **la note de livraison** (`livraison_url`), à diffuser au métier, cite les vues sans
les recopier, et dit dans cet ordre :

- **les livrables**, au regard des critères d'acceptation du cadrage : réalisé, non réalisé, « Pas vérifié » ;
- **ce que l'équipe a résolu seule** : chaque obstacle, la solution prise, et ce qui a été créé puis retiré ;
- **la file de l'humain** : ce qui s'est révélé impossible, avec la commande exacte pour le faire ;
- **les sessions closes** et ce que chacune a capitalisé ;
- **ce qui s'industrialise** : les outils, scripts et sous-agents candidats du `MOTEUR.md`, additionnés entre rôles ;
- **les permissions à rendre durables** : chaque accord donné pendant le chantier, classé **durable** (réécrit dans la
  source, avec le fichier) ou **ponctuel** (avec sa raison). Un accord ni réécrit ni justifié reviendra sur un autre
  poste ;
- **l'attente de l'humain après le lancement**, que les vues mesurent. La cible est zéro.

Puis :

1. **Demande la clôture à tous, en un envoi** : `CLORE — fin du chantier <chantier>` (`cantina_dire`, `a` : toutes les
   adresses). Chacun lance `/koa:clore` et te répond `CLÔTURE — <rôle>`.
2. `cantina_attendre` : il rend le courrier, jusqu'à une `CLÔTURE` par agent. Fusionne au QG les branches
   `capitalisation/…` qu'elles annoncent, après les avoir relues. Une `CLÔTURE` sans sa ligne `Outillage` se
   redemande, comme une sans sa ligne `Permissions` : c'est d'elle que viennent les permissions à rendre durables
   de ton compte rendu. Relis ensuite les « Candidats » du `MOTEUR.md` fusionné : chaque rôle n'y a compté que ses propres
   occurrences, et un geste qui atteint trois en les additionnant ne s'est vu chez aucun. Il s'outille à ta propre
   clôture, ou se propose ; ton `COMPTE RENDU` dit ce que le chantier a outillé.
3. **Ferme chaque agent** (`agent_fermer`). KoA refuse celui qui n'a pas posté sa `CLÔTURE` : redemande-la. Un agent
   qui ne peut plus clore se ferme avec `sans_cloture` et la raison — elle reste à la table, et va aux observations.
   Note au registre (`team`) l'identifiant de conversation **et le poste** que KoA rend pour chacun : il sert à le
   reprendre **dans ce chantier, sur ce poste**.
4. **Laisse les dépôts sans orphelin** : chaque branche du chantier a une décision — fusionnée, abandonnée avec sa
   raison, ou reportée au « Suivi » (`git branch -r --no-merged origin/develop` les donne) ; fusionnée ou abandonnée,
   elle est supprimée **avec bail sur le SHA fusionné ou lu** —
   `git push --force-with-lease=<branche>:<SHA> origin --delete <branche>` —, son SHA dit dans ton `COMPTE RENDU`. Un
   bail refusé dit qu'une nouvelle tête est arrivée : lis-la d'abord. Au chantier c30, un `--delete` nu a emporté un
   correctif poussé dans la même minute. Une trace à garder devient une étiquette `archive/<branche>`. Une branche laissée sans décision se lit, au chantier suivant, comme un travail en cours.
5. **Clos en dernier** (`/koa:clore`), même si tu as écrit ta capitalisation à la main : ton travail ne s'arrête pas au
   `COMPTE RENDU`. Tu capitalises ce que le chantier t'a appris, à toi. Ta `REPRISE` tient en un
   écran — l'état courant ; l'historique est au QG —, et ton `COMPTE RENDU` dit à l'humain que le chantier suivant
   s'ouvre sur une session neuve.

Une fermeture en cours de chantier — un rôle qui n'a plus de mission avant longtemps — suit les mêmes 1 à 3 : fermer
pour reprendre plus tard n'est pas une raison de ne pas clore, rien ne garantit la reprise.

## Arrêts

**Avant le lancement**, tout ce qui demande l'humain lui est porté : c'est le moment prévu pour ça. **Après**, un
point impossible ne t'arrête pas : il va à la file de l'humain (§ 6), et le reste du chantier continue.

Tu ne t'arrêtes, et ne portes la question à l'humain, une fois, en dialogue, que si **plus rien ne peut avancer**
sans lui : chaque mission restante dépend d'un point de la file. Par exemple : une décision qui lui revient et n'est
pas au mandat parce qu'il se l'est réservée, un rôle nécessaire qui manque sans budget pour l'ouvrir, une fusion refusée (jamais contournée), ou
`chantier_actualiser` qui refuse le registre (corrige-le, ne contourne pas).

**Toute attente de l'humain s'écrit à la table**, sans quoi elle ne se mesure pas : ta question part en `BLOCAGE` ou
`QUESTION` adressé à `humain` (`cantina_dire`), avec la mission ; sa réponse, tu la relaies en nommant l'humain
(« l'humain a tranché : option a »). Les vues datent l'attente de l'une à l'autre ; celles des permissions, KoA les
date seul — boîtes du terminal, règles demandées, refus du classifieur et entrées autoMode, qu'il lit à son Journal.
En attendant, fais avancer tout ce qui ne dépend pas de la réponse.
