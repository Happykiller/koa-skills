#!/usr/bin/env python3
"""Les quatre vues d'un chantier — plan, bilan, REX, note de livraison — et sa page de suivi, depuis une seule source.

Le registre `chantier.json` porte ce que seul l'orchestrateur sait : le plan, les critères, les décisions, les
observations, les capacités. Les faits datés — qui a reçu sa mission et quand, quelle revue a conclu quoi sur quel
SHA, quel blocage — viennent du journal de la Cantina (`--evenements`, exporté par KoA) : personne ne les recopie.

Déterministe : mêmes entrées, mêmes octets — aucune heure de génération, aucun ordre de dictionnaire. Un fait de la
Cantina reste une déclaration attribuée, citée par son numéro de message : rien ici ne certifie une preuve, et une
capacité n'est « livrée » que si le registre le dit après la livraison effective.
"""
import argparse
import datetime
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

PAS_MESURE = "pas mesuré"

# Ce qu'une mission peut viser (le niveau de la session qui l'exécute) : les listes qu'agent_ouvrir accepte. Fermées, comme
# chez KoA : une valeur inconnue au registre se refuse plutôt que d'afficher un niveau que personne ne peut demander.
MODELES_VISES = ("sonnet", "opus", "haiku", "fable")
EFFORTS_VISES = ("low", "medium", "high", "xhigh", "max")
NON_RENSEIGNE = "Non renseigné"
# La nature d'une mission, quand elle n'est pas un développement : fermée, pour qu'un « COM » ou un « Com » ne passe pas
# pour une mission ordinaire et ne fasse taire le signal qui la réclame.
NATURES = ("com",)
SHA = re.compile(r"\b[0-9a-f]{40}\b")
# La référence d'un livrable : ce que l'humain cite en discussion pour le désigner sans ambiguïté, comme ETU-011-1 pour
# un compte rendu d'étude. Le suivi se cite par le nom du chantier ; le REX et la note n'avaient que leur titre,
# « Vos devis se font dans l'application… », qui ne se cite pas. Un chantier n'a qu'un REX et qu'une note, republiés à
# la même adresse : le préfixe et le nom du chantier suffisent à l'unicité.
REFERENCES = {"rex": "REX", "livraison": "LIV"}


def reference(livrable, nom):
    return f"{REFERENCES[livrable]}-{nom}"


def clean(value):
    """Une valeur sur une ligne de tableau Markdown : ni saut de ligne, ni barre qui ouvrirait une colonne."""
    if value is None or value == "" or value == []:
        return NON_RENSEIGNE
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value)
    return str(value).replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()


def sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFD", texte) if not unicodedata.combining(c)).upper()


def minute(quand):
    """`Quand` de KoA, avec ou sans décalage ni fractions : la minute locale où le message est parti."""
    return datetime.datetime.strptime(str(quand)[:16], "%Y-%m-%dT%H:%M")


def heure(instant):
    return instant.strftime("%d/%m %H:%M") if instant else PAS_MESURE


def duree(debut, fin):
    if not debut or not fin:
        return PAS_MESURE
    minutes = int((fin - debut).total_seconds() // 60)
    return f"{minutes // 60} h {minutes % 60:02d}"


def duree_minutes(minutes):
    """Une durée prévue ou mesurée, lisible d'un coup d'œil : « 45 min », « 1 h 20 »."""
    if minutes is None:
        return "—"
    return f"{minutes // 60} h {minutes % 60:02d}" if minutes >= 60 else f"{minutes} min"


def etat_au(borne, journal):
    """Une vue ne bouge qu'à l'actualisation : elle dit de quand date ce qu'elle montre, sans quoi un état figé se lit à jour."""
    if not journal:
        return "pas mesuré : la génération n'a pas reçu le journal de la Cantina"
    if borne is None:
        return "aucun fait de la Cantina reçu"
    return f"{heure(borne)}, dernier fait reçu de la Cantina — cette vue ne bouge qu'à l'actualisation"


# Le verdict se lit là où le contrat l'écrit : « REVUE <id> — <VERDICT>, sur <SHA> », un suffixe entre l'identifiant et
# le tiret toléré (« REVUE C26A1 (delta) — ACCEPTÉ »). Chercher un mot n'importe où dans la ligne prenait « … le refus
# du n°12 est levé » pour un REFUSÉ (issue #19 de KoA).
VERDICT_EN_TETE = re.compile(r"^\s*REVUE\s+\S+(?:\s*\([^)]*\))?\s*[—–:-]\s*(NON[_ ]CONCLUANT|REFUSE|ACCEPTE)")
MOTS_VERDICT = {"non concluant": re.compile(r"\bNON[_ ]CONCLUANT\b"), "refusé": re.compile(r"\bREFUSE\b"),
                "accepté": re.compile(r"\bACCEPTE(?:_AVEC_RESERVES)?\b")}
ILLISIBLE = "illisible"


def verdict(texte):
    """« accepté », « refusé », « non concluant », ou « illisible » : pas de verdict, ou plusieurs qui se contredisent."""
    t = sans_accents(texte)
    if m := VERDICT_EN_TETE.match(t):
        return "non concluant" if m.group(1).startswith("NON") else "refusé" if m.group(1) == "REFUSE" else "accepté"
    trouves = [nom for nom, motif in MOTS_VERDICT.items() if motif.search(t)]
    return trouves[0] if len(trouves) == 1 else ILLISIBLE


def est_en_tete(texte):
    """Le verdict est-il là où le contrat l'écrit ? Un mot trouvé plus loin dans la ligne est un verdict supposé."""
    return bool(VERDICT_EN_TETE.match(sans_accents(texte)))


def verdicts_du_fait(f, ids):
    """Les (mission, verdict) qu'une REVUE porte. Une finalisation sur plusieurs têtes en porte un par mission, séparés
    par « ; » (« REVUE D … ACCEPTÉ ; C7 … ACCEPTÉ ; C5 … ACCEPTÉ_AVEC_RÉSERVES », issue #20 de KoA) : chaque mission du
    registre nommée dans un segment prend le verdict de ce segment. Sinon, la mission que KoA a lue en tête."""
    texte = f.get("Texte") or ""
    paires = {}
    for segment in re.sub(r"^\s*REVUE\b", "", texte).split(";"):
        nommee = next((i for i in sorted(ids, key=len, reverse=True)
                       if re.search(r"(?<![\w.-])" + re.escape(i) + r"(?![\w.-])", segment)), None)
        trouves = [nom for nom, motif in MOTS_VERDICT.items() if motif.search(sans_accents(segment))]
        if nommee and len(trouves) == 1:
            paires.setdefault(nommee, trouves[0])
    if len(paires) > 1:
        return list(paires.items())
    return [(f.get("Mission") or "", verdict(texte))]


def lire_registre(data):
    if not isinstance(data, dict):
        raise ValueError("le registre doit être un objet JSON")
    if not isinstance(data.get("name"), str) or not data["name"].strip():
        raise ValueError("name : le nom du chantier est obligatoire")
    for cle in ("missions", "decisions", "risks", "observations", "capabilities", "features", "follow_up",
                "readiness", "human_queue", "acceptance", "resolved"):
        valeur = data.setdefault(cle, [])
        if not isinstance(valeur, list):
            raise ValueError(f"{cle} doit être une liste")
    for cle in ("missions", "decisions", "risks", "observations", "capabilities", "features", "readiness", "human_queue",
                "acceptance", "resolved"):
        if any(not isinstance(x, dict) for x in data[cle]):
            raise ValueError(f"{cle} : chaque élément est un objet")
    lire_note(data)
    lire_actions(data)
    lire_indicateurs(data)
    ids = [m.get("id") for m in data["missions"]]
    if any(not isinstance(i, str) or not re.fullmatch(r"[A-Za-z0-9][\w.-]{0,31}", i) for i in ids):
        raise ValueError("missions : chaque mission a un id court (M1, I1…), celui de son message MISSION")
    if len(set(ids)) != len(ids):
        raise ValueError("missions : identifiant en double")
    for m in data["missions"]:
        dependances = m.get("depends_on", [])
        if not isinstance(dependances, list):
            raise ValueError(f"{m['id']} : depends_on doit être une liste")
        inconnues = [d for d in dependances if d not in ids]
        if inconnues:
            raise ValueError(f"{m['id']} dépend de missions absentes du plan : {', '.join(map(str, inconnues))}")
        for cle, permis in (("model", MODELES_VISES), ("effort", EFFORTS_VISES)):
            valeur = m.get(cle, "")
            if valeur not in ("", *permis):
                raise ValueError(f"{m['id']} : {cle} « {valeur} » inconnu — {', '.join(permis)}, ou rien")
        if m.get("kind", "") not in ("", *NATURES):
            raise ValueError(f"{m['id']} : kind « {m['kind']} » inconnu — {', '.join(NATURES)}, ou rien")
    if data.get("delivery") is not None and not isinstance(data["delivery"], bool):
        raise ValueError("delivery : true si le chantier livre, false sinon — la réponse du cadrage")
    return data


# Les états qu'un registre tenu sans journal donne à une mission qui n'est pas partie.
NON_PARTIES = ("", "prévue", "à venir", "à faire", "abandonnée", "reportée")


def lance(data, faits):
    """Le chantier est lancé dès qu'une fiche est partie : un fait MISSION du plan au journal, ou, sans journal, une
    mission que le registre dit partie."""
    if faits is not None:
        ids = {m["id"] for m in data["missions"]}
        return any(f.get("Type") == "MISSION" and f.get("Mission") in ids for f in faits)
    return any(str(m.get("state") or "").strip().lower() not in NON_PARTIES for m in data["missions"])


def signaux(data, faits=None):
    """Ce que le registre doit corriger, dit à l'orchestrateur par la réponse de chantier_actualiser.

    Issue 34 de KoA : la note de livraison du métier n'était pas une mission du plan. L'orchestrateur l'ajoutait après la
    mise en production — cinq fois sur un même cluster, une heure de plus la dernière —, malgré une consigne de seed et
    une mémoire : une règle que seule la prose porte s'oublie au moment du plan. Le registre la vérifie donc, à chaque
    actualisation, comme il dit déjà une mission sans « Prévu ».

    Épic 266 de KoA, J3 (CDC-REX-1, EF9) : ce que lisent les indicateurs et les cartes d'action du REX se relève au bon
    moment — le quota de la semaine au lancement et à la clôture, l'identifiant de chaque action, son ROI, le niveau
    d'atteinte des défauts. Chaque signal se fait taire au registre : un relevé que l'humain n'a pas donné s'écrit
    `null` (« demandé, pas donné »), comme un `defect_reached` vide dit « pas un défaut »."""
    actives = [m for m in data["missions"] if m.get("state") != "abandonnée"]
    dits = []
    sans_texte = sum(1 for d in data["decisions"] if not str(d.get("decision") or "").strip())
    for a in attentes_humain(faits or []):
        if a["cause"] == "décision" and a["fin"] is None:
            dits.append(f"Attente de l'humain encore ouverte : n°{a['n']} de @{a['qui']}, depuis le {heure(a['debut'])}. S'il a "
                        "répondu en dialogue, relaie-le à la table : « RÉPONSE … — l'humain a tranché (reçue à HH:MM) : … ». "
                        "Sans ce message, le suivi affiche qu'il est attendu et le REX compte l'attente.")
    if sans_texte:
        dits.append(f"{sans_texte} décision(s) sans texte (clé « decision ») : elles ne s'affichent ni au suivi ni au bilan.")
    nus = sum(1 for r in data["risks"] if not str(r.get("signal") or "").strip() or not str(r.get("status") or "").strip())
    if nus:
        dits.append(f"{nus} risque(s) sans « signal » (ce qui le montrerait) ou sans « status » (ouvert, levé, survenu) : la page "
                    "ne peut pas dire où ils en sont.")
    retenues = [o for o in data["observations"] if not o.get("duplicate_of")]
    actions = actions_du_rex(retenues)
    # La J1 numérote à l'écran ce qui n'a pas d'identifiant, mais ce numéro bouge au rendu suivant : il se recopie.
    posees = [f"{a['obs'] or 'O?'} → {a['id']}" for a in actions if a["numerotee"]]
    if posees:
        dits.append(f"Action(s) sans identifiant (action_id) : {', '.join(posees)}. Recopie ces numéros au registre : le "
                    "rendu les pose dans l'ordre du ROI, et ils changeraient dès qu'une action plus rentable arrive.")
    quota = data.get("quota_week") or {}
    if data.get("closed"):
        if "end" not in quota:
            dits.append("Quota non relevé à la clôture (quota_week.end) : demande à l'humain le pourcentage de sa semaine, "
                        "lu à son cockpit, et l'heure du renouvellement ; sans lui, le coût du REX reste une estimation. "
                        "S'il ne le donne pas, écris « end »: null.")
        sans_roi = [f"{a['id']} ({a['obs'] or 'O?'})" for a in actions if not a["roi"]]
        if sans_roi:
            dits.append(f"Action(s) sans ROI : {', '.join(sans_roi)}. Pose roi, ou gain_min et effort_min (minutes par "
                        "chantier) : sans eux, la carte ne se trie pas.")
        poses = {k.get("cle") for k in data.get("kpi_rex") or []}
        if retenues and "qualite" not in poses and not any("defect_reached" in o for o in retenues):
            dits.append("Aucune observation ne dit son niveau d'atteinte (defect_reached) : la qualité du REX reste « non "
                        "mesurée ». Pose-le sur chaque défaut (porte, develop, recette, metier), et \"\" sur une "
                        "observation qui n'en est pas un.")
        return dits
    if "start" not in quota and lance(data, faits):
        dits.append("Quota non relevé au lancement (quota_week.start) : demande à l'humain le pourcentage de sa semaine, "
                    "lu à son cockpit, et l'heure du renouvellement — KoA ne lit pas le compte. Sans relevé, le coût du "
                    "REX sera une estimation. S'il ne le donne pas, écris « start »: null.")
    if data.get("delivery") is None:
        dits.append("Le registre ne dit pas si le chantier livre (delivery, au cadrage) : la mission COM ne se contrôle pas.")
    elif data["delivery"] and actives and not any(m.get("kind") == "com" for m in actives):
        dits.append("Le chantier livre (delivery) et le plan n'a pas de mission COM (kind « com ») : la note de livraison du "
                    "métier, PO pour le texte et le rendu, QA pour les captures et la relecture, après le constat en recette.")
    sans_prevu = [m["id"] for m in actives if not prevu(m)]
    if sans_prevu:
        dits.append(f"Sans « Prévu » (estimate_min) : {', '.join(sans_prevu)}. Le Gantt leur prête {PREVU_PAR_DEFAUT} min, "
                    "et ni l'avancement ni la couleur des durées ne se lisent.")
    return dits


# --- Les actions du REX ---------------------------------------------------------------------------------------------
# Épic 266 de KoA (issue #39, CDC-REX-1) : le tableau des actions ne disait ni ce qu'elles coûtent ni ce qu'elles
# rapportent, et l'orchestrateur du c35 a dû recopier effort, gain et ROI à la fin du texte de chaque action pour qu'ils
# se voient. Tous les champs sont facultatifs : un registre ancien se rend comme avant.

# Du plus fort au plus faible : le rang dans ce tuple donne le nombre de crans de la jauge (4 → 1).
ROIS = ("très élevé", "élevé", "moyen", "faible")
ACTION_ID = re.compile(r"A[1-9]\d{0,3}")


def entrees_action(o):
    """Les actions d'une observation : la liste `actions`, ou l'action posée à plat sur l'observation."""
    if o.get("actions"):
        return [a for a in o["actions"] if a.get("action")]
    return [o] if o.get("action") else []


def lire_actions(data):
    """Ce qui est donné a la bonne forme : un ROI hors des quatre niveaux, ou un identifiant d'action en double, ferait
    trier ou citer de travers sans que personne ne le voie sur la page."""
    vus = set()
    for o in data["observations"]:
        if "actions" in o and (not isinstance(o["actions"], list) or any(not isinstance(a, dict) for a in o["actions"])):
            raise ValueError(f"observations : actions de {o.get('id')} — une liste d'objets")
        if o.get("actions") and o.get("action"):
            raise ValueError(f"observations : {o.get('id')} porte à la fois action et actions — l'un ou l'autre")
        for a in entrees_action(o):
            if a.get("roi", "") not in ("", *ROIS):
                raise ValueError(f"observations : roi « {a['roi']} » inconnu ({o.get('id')}) — {', '.join(ROIS)}, ou rien")
            for cle in ("effort_min", "gain_min"):
                v = a.get(cle)
                if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0):
                    raise ValueError(f"observations : {cle} de {o.get('id')} — un nombre de minutes, positif ou nul")
            ident = a.get("action_id")
            if ident in (None, ""):
                continue
            if not isinstance(ident, str) or not ACTION_ID.fullmatch(ident):
                raise ValueError(f"observations : action_id « {ident} » ({o.get('id')}) — A1, A2…")
            if ident in vus:
                raise ValueError(f"observations : action_id {ident} en double — un identifiant d'action ne sert qu'une fois")
            vus.add(ident)


def roi_calcule(gain_min, effort_min):
    """Le ROI d'après le gain et l'effort, quand le registre ne le pose pas (table de l'EF5)."""
    if gain_min is None or effort_min is None:
        return None
    if effort_min == 0:
        return ROIS[0] if gain_min > 0 else ROIS[3]
    ratio = gain_min / effort_min
    return ROIS[0] if ratio >= 5 else ROIS[1] if ratio >= 2 else ROIS[2] if ratio >= 1 else ROIS[3]


def crans(roi):
    return 4 - ROIS.index(roi) if roi in ROIS else 0


def etat_action(texte):
    """(ton, libellé) de l'état d'une action, ou None pour « à porter » : rien ne s'affiche pour ce qui reste à faire."""
    t = str(texte or "").strip()
    bas = t.lower()
    if not t or bas.startswith("à porter") or bas.startswith("a porter"):
        return None
    if bas.startswith("fait"):
        return "ok", f"✓ {t}"
    if bas.startswith("en cours"):
        return "run", t
    if bas.startswith("abandonn"):
        return "off barre", t
    return "todo", t


def actions_du_rex(retenues):
    """Les actions, triées par ROI, puis par gain, puis par effort ; l'ordre du registre départage le reste.

    Une action sans identifiant au registre en reçoit un, à la suite du plus grand déjà posé et dans l'ordre du tri :
    c'est la numérotation du premier rendu. Elle n'est stable que recopiée au registre — `numerotee` le dit."""
    actions = []
    for o in retenues:
        for a in entrees_action(o):
            gain, effort = a.get("gain_min"), a.get("effort_min")
            roi = a.get("roi") or roi_calcule(gain, effort)
            actions.append({
                "id": a.get("action_id") or None, "obs": o.get("id"), "action": a.get("action"),
                "scope": a.get("scope") or o.get("scope"), "cost": a.get("cost") or o.get("cost"),
                "gain_min": gain, "effort_min": effort, "gain": a.get("gain"), "effort": a.get("effort"),
                "roi": roi, "roi_pose": bool(a.get("roi")), "etat": etat_action(a.get("action_state")),
                "numerotee": False, "source": a})
    actions = [x for _, x in sorted(enumerate(actions), key=lambda p: (
        -crans(p[1]["roi"]), -(p[1]["gain_min"] or 0),
        p[1]["effort_min"] if p[1]["effort_min"] is not None else float("inf"), p[0]))]
    suivant = max((int(a["id"][1:]) for a in actions if a["id"]), default=0)
    for a in actions:
        if not a["id"]:
            suivant += 1
            a["id"], a["numerotee"] = f"A{suivant}", True
    return actions


def minutes_estimees(minutes):
    """« nul » se distingue de « — » : zéro est une estimation, l'absence n'en est pas une."""
    if minutes is None:
        return "—"
    return "nul" if minutes == 0 else duree_minutes(round(minutes))


def estimation(minutes, texte):
    if minutes is None and not texte:
        return "—"
    return " — ".join(v for v in (minutes_estimees(minutes) if minutes is not None else "", str(texte or "").strip()) if v)


def libelle_roi(a):
    """Le ROI en toutes lettres ; « calculé » quand il vient du gain et de l'effort plutôt que du registre."""
    if not a["roi"]:
        return "non estimé"
    return a["roi"] if a["roi_pose"] else f"{a['roi']} (calculé)"


def mot_numerotees(actions):
    """Un identifiant posé par le rendu change au rendu suivant si une action plus rentable arrive : on le dit."""
    posees = [a["id"] for a in actions if a["numerotee"]]
    if not posees:
        return ""
    return (f"\nIdentifiants {', '.join(posees)} posés par ce rendu : à recopier au registre (action_id) pour qu'ils ne "
            "changent plus.\n")


# --- Les indicateurs du REX -----------------------------------------------------------------------------------------
# Épic 266 de KoA, J2 (CDC-REX-1, EF1 à EF4) : trois notes sur cinq — qualité, rapidité, coût en part du quota de la
# semaine, l'indicateur principal de l'opérateur. Décisions du 16/12/2026 : barèmes du cahier, figés ici ; une revue
# refusée est du temps perdu, pas un défaut ; le quota se relève à la main (KoA ne lit pas le compte) ; un agent qui
# boucle se mesure au dépassement de 1,5 fois son « Prévu ». Rien de mesuré, aucune note : « non mesuré » (NF4).

CLES_KPI = ("qualite", "rapidite", "cout")
TITRES_KPI = {"qualite": "Qualité", "rapidite": "Rapidité", "cout": "Coût"}
# Du plus haut au plus bas : le seuil à atteindre pour 5, 4, 3, puis 2 étoiles ; en deçà, une.
BAREME_RAPIDITE = (90, 75, 60, 45)       # % de temps utile, au moins
BAREME_COUT = (5, 10, 20, 30)            # % du quota de la semaine, au plus
NIVEAUX_DEFAUT = ("porte", "develop", "recette", "metier")
RETRAITS_QUALITE = (("develop", 1, "develop cassé"), ("recette", 1, "défaut vu en recette"), ("metier", 2, "défaut vu par le métier"))
DEPASSEMENT = 1.5
# Le poids d'un jeton dans le quota, celui de son prix : l'entrée pour un.
POIDS_JETONS = {"Entree": 1, "CacheLu": 0.1, "CacheCree": 1.25, "Sortie": 5}
BAREMES = {
    "qualite": "On part de 5 étoiles. −1 si un défaut a cassé develop, −1 si un défaut a été vu en recette, −2 si un défaut a "
               "été vu par le métier, −1 si un critère d'acceptation est « non réalisé » ; jamais sous 1. Un défaut arrêté à "
               "la porte (revue) ne retire rien : la porte a fait son travail, et une revue refusée non plus.",
    "rapidite": "Temps utile = durée du chantier, du premier départ à la dernière acceptation, moins le temps perdu : arrêts "
                "lus au Journal de KoA, attentes de l'humain après le lancement, reprises après une revue refusée (de la "
                "REVUE au RÉSULTAT suivant), dépassements au-delà de 1,5 fois le « Prévu » (la part au-delà), dérives "
                "déclarées (lost_min). Une même minute ne compte qu'une fois. 5 étoiles à partir de 90 %, 4 de 75 %, "
                "3 de 60 %, 2 de 45 %, 1 en dessous.",
    "cout": "Part du quota hebdomadaire consommée : relevé de clôture moins relevé de lancement, renouvellement compris (le "
            "relevé juste avant le renouvellement, puis ce qui suit). Sans relevé, estimation au prorata des jetons pondérés "
            "(lecture en cache ×0,1, création en cache ×1,25, sortie ×5) parmi ceux de la semaine. 5 étoiles jusqu'à 5 %, "
            "4 jusqu'à 10 %, 3 jusqu'à 20 %, 2 jusqu'à 30 %, 1 au-delà.",
}


def nombre(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def lire_releve(r, ou, avec_renouvellement=True):
    if not isinstance(r, dict):
        raise ValueError(f"quota_week.{ou} : un objet {{\"at\": …, \"pct\": …}}")
    if not nombre(r.get("pct")) or not 0 <= r["pct"] <= 100:
        raise ValueError(f"quota_week.{ou} : pct, le pourcentage du quota de la semaine, de 0 à 100")
    for cle in ("at", "resets_at") if avec_renouvellement else ("at",):
        if cle == "at" or r.get(cle):
            try:
                minute(r.get(cle))
            except (TypeError, ValueError) as erreur:
                raise ValueError(f"quota_week.{ou} : {cle} illisible — une date ISO, 2026-12-13T09:00") from erreur


def lire_indicateurs(data):
    """Le quota, les notes posées à la main et les champs de l'observation que lisent les indicateurs : facultatifs, mais
    de la bonne forme — une note de 7 sur 5 ou un pourcentage de 140 se refusent ici plutôt que de s'afficher."""
    q = data.get("quota_week")
    if q is not None:
        if not isinstance(q, dict):
            raise ValueError("quota_week doit être un objet : start, before_reset, end")
        for cle in ("start", "end"):
            if q.get(cle) is not None:
                lire_releve(q[cle], cle)
        avant = q.get("before_reset") or []
        if not isinstance(avant, list):
            raise ValueError("quota_week.before_reset doit être une liste de relevés")
        for i, r in enumerate(avant):
            lire_releve(r, f"before_reset[{i}]")
    poses = data.get("kpi_rex") or []
    if not isinstance(poses, list) or any(not isinstance(k, dict) for k in poses):
        raise ValueError("kpi_rex doit être une liste d'objets")
    vues = set()
    for k in poses:
        if k.get("cle") not in CLES_KPI:
            raise ValueError(f"kpi_rex : cle « {k.get('cle')} » inconnue — {', '.join(CLES_KPI)}")
        if k["cle"] in vues:
            raise ValueError(f"kpi_rex : {k['cle']} posé deux fois")
        vues.add(k["cle"])
        if not isinstance(k.get("etoiles"), int) or isinstance(k["etoiles"], bool) or not 1 <= k["etoiles"] <= 5:
            raise ValueError(f"kpi_rex : etoiles de {k['cle']} — un entier de 1 à 5")
    for o in data["observations"]:
        if o.get("defect_reached", "") not in ("", *NIVEAUX_DEFAUT):
            raise ValueError(f"observations : defect_reached « {o['defect_reached']} » inconnu ({o.get('id')}) — "
                             f"{', '.join(NIVEAUX_DEFAUT)}, ou rien")
        if o.get("lost_min") is not None and (not nombre(o["lost_min"]) or o["lost_min"] < 0):
            raise ValueError(f"observations : lost_min de {o.get('id')} — un nombre de minutes, positif ou nul")
        if bool(o.get("lost_from")) != bool(o.get("lost_to")):
            raise ValueError(f"observations : {o.get('id')} — lost_from et lost_to vont ensemble")
        if o.get("lost_from"):
            try:
                debut, fin = minute(o["lost_from"]), minute(o["lost_to"])
            except (TypeError, ValueError) as erreur:
                raise ValueError(f"observations : lost_from ou lost_to illisible ({o.get('id')})") from erreur
            if fin <= debut:
                raise ValueError(f"observations : {o.get('id')} — lost_to vient après lost_from")


def etoiles_de(valeur, bareme, croissant):
    """La note d'une valeur sur son barème : au moins le seuil (rapidité) ou au plus (coût)."""
    for i, seuil in enumerate(bareme):
        if (valeur >= seuil) if croissant else (valeur <= seuil):
            return 5 - i
    return 1


def indicateur(cle, etoiles, valeur, detail, estimation=False):
    return {"cle": cle, "titre": TITRES_KPI[cle], "etoiles": etoiles, "valeur": valeur, "detail": detail,
            "estimation": estimation, "posee": False, "calculee": etoiles, "bareme": BAREMES[cle]}


def non_mesure(cle, pourquoi):
    return indicateur(cle, None, "non mesuré", pourquoi)


def singulier(n, mot, mots):
    """Le pluriel du français : « 0 défaut », « 1 défaut », « 2 défauts »."""
    return f"{n} {mot if n <= 1 else mots}"


def indicateur_qualite(data, retenues):
    """EF2. Un registre qui ne déclare aucun défaut (aucune observation ne porte `defect_reached`, même vide) n'est pas un
    chantier sans défaut : c'est un chantier où l'on n'a pas regardé."""
    criteres = data["acceptance"]
    declarees = [o for o in retenues if "defect_reached" in o]
    if not criteres or not declarees:
        manque = " et ".join(m for m in ("aucun critère d'acceptation au registre" if not criteres else "",
                                         "aucun défaut déclaré (defect_reached des observations)" if not declarees else "") if m)
        return non_mesure("qualite", manque[0].upper() + manque[1:] + ".")
    etats = [str(c.get("state") or "").strip().lower() for c in criteres]
    realises, non_realises = etats.count("réalisé"), etats.count("non réalisé")
    niveaux = {n: [o.get("id") or "O?" for o in declarees if o.get("defect_reached") == n] for n in NIVEAUX_DEFAUT}
    retraits = [(poids, f"{libelle} ({', '.join(niveaux[n])}) −{poids}") for n, poids, libelle in RETRAITS_QUALITE if niveaux[n]]
    if non_realises:
        retraits.append((1, f"{singulier(non_realises, 'critère non réalisé', 'critères non réalisés')} −1"))
    etoiles = max(1, 5 - sum(p for p, _ in retraits))
    valeur = f"{realises}/{len(criteres)} critères · {singulier(len(niveaux['metier']), 'défaut livré', 'défauts livrés')} au métier"
    vus = "; ".join(f"{libelle} : {len(niveaux[n])}" for n, libelle in (("porte", "arrêtés à la porte"), ("develop", "develop cassé"),
                                                                         ("recette", "vus en recette")))
    detail = (("Retraits : " + " ; ".join(t for _, t in retraits) + ". ") if retraits else "Aucun retrait. ") + f"Défauts {vus}."
    return indicateur("qualite", etoiles, valeur, detail)


def union_minutes(intervalles):
    """Les minutes couvertes par au moins un intervalle : un recouvrement ne compte qu'une fois."""
    total, courant = 0, None
    for debut, fin in sorted(intervalles):
        if courant and debut <= courant[1]:
            courant[1] = max(courant[1], fin)
            continue
        if courant:
            total += minutes_entre(*courant)
        courant = [debut, fin]
    return total + (minutes_entre(*courant) if courant else 0)


def postes_perdus(missions, suivi, faits, attentes, arrets, retenues, borne):
    """Chaque poste de temps perdu : (libellé, intervalles datés, minutes sans date). Une dérive déclarée sans date
    (`lost_min` seul) ne se recoupe avec rien : `lost_from` et `lost_to` la font entrer dans l'union."""
    postes = []
    for a in arrets or []:
        postes.append((f"arrêt : {a['nature']}" + (f" ({a['qui']})" if a["qui"] else ""), [(a["debut"], a["fin"] or borne or a["debut"])], 0))
    for a in attentes:
        postes.append((f"attente de l'humain : @{a['qui']}" + (f" ({a['mission']})" if a["mission"] else ""),
                       [(a["debut"], a["fin"] or borne or a["debut"])], 0))
    for m in missions:
        s, p = suivi[m["id"]], duree_attendue(m, suivi[m["id"]])
        if s["debut"] and s["fin"] and p:
            seuil = s["debut"] + datetime.timedelta(minutes=DEPASSEMENT * p)
            if s["fin"] > seuil:
                postes.append((f"dépassement du Prévu ({m['id']})", [(seuil, s["fin"])], 0))
    resultats = {}
    for f in faits:
        if f.get("Type") == "RÉSULTAT":
            resultats.setdefault(f.get("Mission") or "", []).append(f["quand"])
    for ident, s in suivi.items():
        for r in s["revues"]:
            if r["verdict"] in ("refusé", "non concluant"):
                suite = min((q for q in resultats.get(ident, []) if q > r["quand"]), default=None)
                if suite:
                    postes.append((f"reprise après refus ({ident}, REVUE n°{r['n']})", [(r["quand"], suite)], 0))
    for o in retenues:
        if o.get("lost_from"):
            postes.append((f"dérive {o.get('id') or 'O?'}", [(minute(o["lost_from"]), minute(o["lost_to"]))], 0))
        elif o.get("lost_min"):
            postes.append((f"dérive {o.get('id') or 'O?'}", [], o["lost_min"]))
    return postes


def indicateur_rapidite(missions, suivi, faits, attentes, arrets, retenues, borne):
    """EF3 : la part utile du chantier, du premier départ à la dernière acceptation."""
    if faits is None:
        return non_mesure("rapidite", "La génération n'a pas reçu le journal de la Cantina : ni départ, ni acceptation.")
    debuts = [s["debut"] for s in suivi.values() if s["debut"]]
    fins = [s["fin"] for s in suivi.values() if s["fin"]]
    if not debuts or not fins or max(fins) <= min(debuts):
        return non_mesure("rapidite", "Aucune mission partie puis acceptée : la durée du chantier ne se mesure pas.")
    debut, fin = min(debuts), max(fins)
    etendue = minutes_entre(debut, fin)

    def borne_(intervalles):
        return [(max(a, debut), min(b, fin)) for a, b in intervalles if min(b, fin) > max(a, debut)]

    postes = [(libelle, borne_(iv), sans_date) for libelle, iv, sans_date in
              postes_perdus(missions, suivi, faits, attentes, arrets, retenues, borne)]
    dates = union_minutes([i for _, iv, _ in postes for i in iv])
    perdu = dates + min(sum(s for _, _, s in postes), etendue - dates)
    utile = etendue - perdu
    pct = round(100 * utile / etendue)
    seuls = sorted(((union_minutes(iv) + sans_date, libelle) for libelle, iv, sans_date in postes if iv or sans_date),
                   key=lambda p: (-p[0], p[1]))
    gros = "; ".join(f"{libelle} {duree_minutes(round(m))}" for m, libelle in seuls[:3] if m)
    detail = (f"Perdus : {gros}." if gros else "Aucun temps perdu mesuré.") + (
        " Chacun mesuré seul ; le total ne compte qu'une fois les minutes communes." if len([m for m, _ in seuls if m]) > 1 else "")
    if arrets is None:
        detail += " Arrêts du Journal de KoA non reçus : seuls comptent les autres postes."
    return indicateur("rapidite", etoiles_de(pct, BAREME_RAPIDITE, True), f"{pct} % du temps utile "
                      f"({duree_minutes(utile)} / {duree_minutes(etendue)})", detail)


def releves_du_quota(q):
    """[(nature, relevé)] dans l'ordre du temps : le lancement, chaque relevé d'avant renouvellement, la clôture."""
    q = q or {}
    points = ([("start", q["start"])] if q.get("start") else []) + sorted(
        (("before_reset", r) for r in q.get("before_reset") or []), key=lambda p: minute(p[1]["at"]))
    return points + ([("end", q["end"])] if q.get("end") else [])


def conso_quota(q):
    """(pourcentage consommé, estimé ?) entre le relevé du lancement et le dernier, ou None s'il n'y en a pas deux.

    Sans renouvellement, la différence. Un relevé « juste avant le renouvellement » clôt une semaine : ce qui suit part de
    zéro. Un renouvellement sans ce relevé (le `resets_at` du relevé précédent atteint, ou un pourcentage qui baisse)
    s'estime : la semaine finie au même rythme que la nouvelle, sans dépasser 100 % — jamais un pourcentage négatif."""
    points = releves_du_quota(q)
    if len(points) < 2 or points[0][0] != "start":
        return None
    total, estime = 0.0, False
    for (nature_a, a), (_, b) in zip(points, points[1:]):
        ta, tb = minute(a["at"]), minute(b["at"])
        renouvellement = minute(a["resets_at"]) if a.get("resets_at") else None
        if nature_a == "before_reset":
            total += b["pct"]
        elif (renouvellement and tb >= renouvellement) or b["pct"] < a["pct"]:
            estime = True
            avant = 0.0
            if renouvellement and ta < renouvellement < tb:
                apres = minutes_entre(renouvellement, tb)
                rythme = b["pct"] / apres if apres else 0
                avant = min(100 - a["pct"], rythme * minutes_entre(ta, renouvellement)) if apres else 100 - a["pct"]
            total += avant + b["pct"]
        else:
            total += b["pct"] - a["pct"]
    return max(0.0, total), estime


def jetons_ponderes(cout):
    return sum(poids * ((cout or {}).get(cle) or 0) for cle, poids in POIDS_JETONS.items())


def pct_lisible(p):
    return f"{p:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " %"


def mot_releves(q):
    noms = {"start": "au lancement", "before_reset": "avant renouvellement", "end": "à la clôture"}
    return ", ".join(f"{pct_lisible(r['pct'])} {noms[n]} ({heure(minute(r['at']))})" for n, r in releves_du_quota(q))


def indicateur_cout(data, couts):
    """EF4 : la part du quota de la semaine. Le relevé est humain (décision du 16/12) ; à défaut, le prorata des jetons
    pondérés du chantier parmi ceux de la semaine (`Semaine`, dans les coûts de KoA), au dernier relevé — estimation."""
    q = data.get("quota_week") or {}
    total = (couts or {}).get("Total") or {}
    hors = ""
    if total.get("Tours"):
        hors = f" Tours hors mission : {round(100 * ((couts.get('HorsMission') or {}).get('Tours', 0)) / total['Tours'])} %."
    mesure = conso_quota(q)
    if mesure:
        pct, estime = mesure
        detail = f"Relevés : {mot_releves(q)}." + (" Renouvellement sans relevé juste avant : la semaine finie est estimée."
                                                   if estime else "") + hors
        return indicateur("cout", etoiles_de(pct, BAREME_COUT, False), f"{'≈ ' if estime else ''}{pct_lisible(pct)} du quota de la semaine",
                          detail, estime)
    semaine = (couts or {}).get("Semaine")
    dernier = next((r for n, r in reversed(releves_du_quota(q)) if n != "start"), None)
    if dernier and isinstance(semaine, dict) and jetons_ponderes(semaine) and total:
        part = jetons_ponderes(total) / jetons_ponderes(semaine)
        pct = part * dernier["pct"]
        detail = (f"Pas de relevé au lancement. {round(100 * part)} % des jetons pondérés de la semaine, "
                  f"× {pct_lisible(dernier['pct'])} relevé le {heure(minute(dernier['at']))}." + hors)
        return indicateur("cout", etoiles_de(pct, BAREME_COUT, False), f"≈ {pct_lisible(pct)} du quota de la semaine", detail, True)
    if q.get("start") and not data.get("closed"):
        return non_mesure("cout", f"Relevé au lancement : {pct_lisible(q['start']['pct'])}. La consommation se lit au relevé "
                                  "de clôture (quota_week.end)." + hors)
    return non_mesure("cout", "Aucun relevé du quota de la semaine (quota_week) au lancement et à la clôture, et pas de quoi "
                              "l'estimer." + hors)


def indicateurs_rex(data, retenues, missions, suivi, faits, borne, couts, attentes, arrets):
    """Les trois indicateurs, chacun remplacé par sa note posée à la main (`kpi_rex`) s'il y en a une : la carte le dit,
    avec la note calculée à côté, pour que l'écart se voie."""
    calcules = {"qualite": indicateur_qualite(data, retenues),
                "rapidite": indicateur_rapidite(missions, suivi, faits, attentes, arrets, retenues, borne),
                "cout": indicateur_cout(data, couts)}
    for k in data.get("kpi_rex") or []:
        c = calcules[k["cle"]]
        calcules[k["cle"]] = dict(c, etoiles=k["etoiles"], posee=True, estimation=c["estimation"] and not k.get("valeur"),
                                  valeur=str(k.get("valeur") or "").strip() or c["valeur"],
                                  detail=str(k.get("detail") or "").strip() or c["detail"],
                                  bareme=str(k.get("formule") or "").strip() or c["bareme"])
    return [calcules[c] for c in CLES_KPI]


def note_texte(k):
    """« ★★★☆☆ (3/5) », et ce qui la qualifie : jamais la couleur seule (NF2)."""
    if k["etoiles"] is None:
        return "non mesuré"
    mentions = ([f"note posée par l'orchestrateur, calculée : {k['calculee']}/5" if k["calculee"] else
                 "note posée par l'orchestrateur, non mesurée par le calcul"] if k["posee"] else []) + (
        ["estimation"] if k["estimation"] else [])
    return "★" * k["etoiles"] + "☆" * (5 - k["etoiles"]) + f" ({k['etoiles']}/5" + "".join(f", {m}" for m in mentions) + ")"


def quota_suivi(data):
    """Le quota au bandeau du suivi, dès le relevé du lancement (critère 7 du CDC-REX-1) : l'indicateur principal de
    l'opérateur se lit pendant le chantier, pas seulement au REX. Rien relevé, rien affiché."""
    q = data.get("quota_week") or {}
    if not q.get("start"):
        return ""
    mesure = conso_quota(q)
    dernier = releves_du_quota(q)[-1][1]
    if mesure is None:
        return kpi("Quota de la semaine", h(pct_lisible(q["start"]["pct"])), "relevé au lancement · consommé : au prochain relevé")
    pct, estime = mesure
    return kpi("Quota consommé", h(("≈ " if estime else "") + pct_lisible(pct)),
               h(f"de la semaine, depuis le lancement · {pct_lisible(dernier['pct'])} au {heure(minute(dernier['at']))}"
                 + (" · estimation" if estime else "")))


def section_indicateurs_md(indicateurs):
    return tableau(["Indicateur", "Note", "Valeur", "D'où vient la note"],
                   [[k["titre"], note_texte(k), k["valeur"], k["detail"]] for k in indicateurs])


# Une capture se publie avec la page, sous ce chemin relatif : rien hors de `captures/`, aucun lien qui sortirait du QG.
CAPTURE = re.compile(r"captures/[A-Za-z0-9][\w.-]{0,80}\.(png|jpe?g|webp|gif)")
ENCARTS = ("info", "astuce", "attention", "nouveau")


def lire_note(data):
    """La note métier (épic 233 de KoA) : tout y est facultatif, pour qu'un registre déjà écrit reste valide, mais ce
    qui est donné a la bonne forme — une capture mal nommée échoue ici plutôt que de laisser un trou dans la page."""
    note = data.setdefault("delivery_note", {})
    if not isinstance(note, dict):
        raise ValueError("delivery_note doit être un objet")
    for cle in ("highlights", "rules", "faq", "next"):
        if not isinstance(note.setdefault(cle, []), list):
            raise ValueError(f"delivery_note.{cle} doit être une liste")
    for cle in ("rules", "faq"):
        if any(not isinstance(x, dict) for x in note[cle]):
            raise ValueError(f"delivery_note.{cle} : chaque élément est un objet")
    for c in data["capabilities"]:
        for cle in ("steps", "screenshots", "notes"):
            if not isinstance(c.setdefault(cle, []), list):
                raise ValueError(f"capabilities : {cle} doit être une liste ({c.get('name')})")
        for capture in c["screenshots"]:
            if not isinstance(capture, dict) or not CAPTURE.fullmatch(str(capture.get("file", ""))):
                raise ValueError(f"capabilities : capture refusée pour {c.get('name')} — un objet "
                                 '{"file": "captures/<nom>.png", "caption": …}, publié avec la page')
        for e in c["notes"]:
            if not isinstance(e, dict) or e.get("kind") not in ENCARTS:
                raise ValueError(f"capabilities : notes de {c.get('name')} — kind parmi {', '.join(ENCARTS)}")


def lire_evenements(evenements):
    if not isinstance(evenements, list) or any(not isinstance(e, dict) for e in evenements):
        raise ValueError("les événements doivent être une liste d'objets, celle qu'exporte KoA")
    faits = []
    vus = set()
    for e in sorted(evenements, key=lambda e: (e.get("MessageId", 0), e.get("Version", 0))):
        try:
            quand = minute(e["Quand"])
        except (KeyError, ValueError) as erreur:
            raise ValueError(f"événement n°{e.get('MessageId')} : date illisible") from erreur
        # Une fiche part à l'exécutant et à ses relecteurs en un envoi, une revue à l'exécutant et à
        # l'orchestrateur : une copie par destinataire, un seul fait.
        cle = (e.get("Type"), e.get("Mission"), e.get("Auteur"), e.get("Texte"), e.get("PrevuMin"))
        if cle in vus:
            continue
        vus.add(cle)
        faits.append(dict(e, quand=quand))
    return faits


DEPART = "DÉPART"


def suivre(missions, faits):
    """Ce que le journal dit de chaque mission : départ, revues, blocages, fin. Rien n'est déduit d'autre chose."""
    suivi = {m["id"]: {"debut": None, "fin": None, "resultats": 0, "revues": [], "illisibles": [], "blocages": [],
                       "dernier_resultat": None, "activite": 0, "bloquee": False, "attendue": None}
             for m in missions}
    fiches = {f.get("Mission") for f in faits if f.get("Type") == "MISSION"}
    executants = {m["id"]: str(m.get("owner") or "").lstrip("@") for m in missions}
    for f in faits:
        if f.get("Type") == "REVUE":
            sha = SHA.search(f.get("Texte") or "")
            verdicts = verdicts_du_fait(f, suivi)
            # Un verdict par mission nommée est écrit pour elles : il vaut un verdict en tête.
            sur = len(verdicts) > 1 or est_en_tete(f.get("Texte") or "")
            for mission, lu in verdicts:
                if (s := suivi.get(mission)) is None:
                    continue
                revue = {"n": f.get("MessageId"), "par": f.get("Auteur"), "verdict": lu, "sur": sur,
                         "sha": sha.group(0) if sha else None, "quand": f["quand"]}
                # Une note titrée REVUE, écrite après le verdict du même relecteur (« REVUE M4 : le point refusé est clos »),
                # ne le remplace pas : un mot dans la phrase n'est pas un verdict (issue #51 de KoA). Un RÉSULTAT rendu
                # entre-temps rouvre la question, et là un verdict mal placé vaut mieux que rien.
                precedente = next((r for r in reversed(s["revues"]) if r["par"] == revue["par"]), None)
                rendu = (s["dernier_resultat"] or {}).get("n") or 0
                if lu != ILLISIBLE and not sur and precedente and precedente["sur"] and (precedente["n"] or 0) > rendu:
                    lu = ILLISIBLE
                # Une REVUE sans verdict (une note de contrôle titrée REVUE) ne devient pas la dernière : elle a fait
                # repasser 19 missions acceptées « en reprise » (issue #19 de KoA). Elle est gardée, pour être dite.
                (s["illisibles"] if lu == ILLISIBLE else s["revues"]).append(revue)
            continue
        s = suivi.get(f.get("Mission") or "")
        if s is None:
            continue
        if f.get("Type") == "MISSION":
            s["debut"] = s["debut"] or f["quand"]
            if (p := f.get("PrevuMin")) and isinstance(p, int):
                s["attendue"] = max(s["attendue"] or 0, minutes_entre(s["debut"], f["quand"]) + p)
            s["activite"] = max(s["activite"], f.get("MessageId") or 0)
        elif f.get("Type") == DEPART:
            # Partie sans fiche à la table (« DÉPART C44Q2 », « CONSIGNE C44D3 — … maintenant ») : au c44, le train de livraison
            # se lisait « À venir » pendant qu'il roulait. Une fiche, quand il y en a une, reste seule à dater le départ.
            if f["Mission"] not in fiches and not s["resultats"] and f.get("Destinataire") == executants[f["Mission"]]:
                s["debut"] = s["debut"] or f["quand"]
                s["activite"] = max(s["activite"], f.get("MessageId") or 0)
        elif f.get("Type") == "RÉSULTAT":
            s["resultats"] += 1
            sha = SHA.search(f.get("Texte") or "")
            s["dernier_resultat"] = {"n": f.get("MessageId"), "par": f.get("Auteur"), "verdict": "déclaré",
                                     "sha": sha.group(0) if sha else None, "quand": f["quand"], "source": "RÉSULTAT"}
            s["activite"] = max(s["activite"], f.get("MessageId") or 0)
        elif f.get("Type") == "BLOCAGE":
            s["blocages"].append(f)
    relecteurs = {m["id"]: {str(r).lstrip("@") for r in m.get("reviewers") or [] if str(r).strip()} for m in missions}
    for mission, s in suivi.items():
        s["acceptee"] = acceptation(s["revues"], relecteurs[mission], s["dernier_resultat"])
        # Une fiche sans relecteur n'attend aucune REVUE : son RÉSULTAT la clôt. Sans cela, C27G1, C27P0 et C27X1 du
        # chantier c27 sont restées « en revue », en rouge au Gantt, dix heures après avoir été faites.
        if s["acceptee"] is None and not relecteurs[mission] and not s["revues"] and s["dernier_resultat"]:
            s["acceptee"] = s["dernier_resultat"]
        s["fin"] = s["acceptee"]["quand"] if s["acceptee"] else None
        s["refus"] = sum(1 for r in s["revues"] if r["verdict"] in ("refusé", "non concluant"))
        # Un BLOCAGE est levé dès que la mission reprend : un RÉSULTAT, une REVUE ou une fiche postés après lui. Seul le
        # dernier compte — C27R1 et C27R2 restaient « bloquées » en rouge, la release redéployée et constatée.
        dernier = max((b.get("MessageId") or 0 for b in s["blocages"]), default=0)
        reprise = max([s["activite"]] + [r["n"] or 0 for r in s["revues"] + s["illisibles"]])
        s["bloquee"] = bool(s["blocages"]) and dernier > reprise
    return suivi


def acceptation(revues, attendus, dernier_resultat=None):
    """La REVUE qui clôt l'acceptation, ou None. Chaque relecteur compte pour son dernier verdict : un REFUSÉ, de qui que
    ce soit, remet la mission en reprise ; elle n'est acceptée que quand chaque relecteur de sa fiche a accepté, sur la
    même tête s'ils en citent une (issue #19 de KoA : acceptée à la première des trois REVUE, retombée à la suivante).
    Une fiche dont aucun relecteur n'a écrit — l'orchestrateur a relu seul — se juge sur ceux qui ont écrit.

    **Un delta relu vaut pour la nouvelle tête** (issue #32 de KoA) : A accepte S1, l'exécutant rend S2, B relit le delta
    et accepte S2. Les têtes diffèrent, mais la dernière acceptation porte sur celle du dernier RÉSULTAT, et elle vient
    après lui : c'est la tête qui sera fusionnée, relue, sans refus depuis. Sans RÉSULTAT qui la désigne, deux têtes
    restent deux avis sur deux choses différentes — la mission reste en reprise."""
    derniers = {}
    for r in revues:
        derniers[r["par"]] = r
    if not derniers or any(r["verdict"] != "accepté" for r in derniers.values()):
        return None
    if attendus & derniers.keys() and not attendus <= derniers.keys():
        return None
    derniere = max(derniers.values(), key=lambda r: (r["quand"], r["n"] or 0))
    if len({r["sha"] for r in derniers.values() if r["sha"]}) > 1:
        tete = (dernier_resultat or {}).get("sha")
        if not (tete and derniere["sha"] == tete and (derniere["n"] or 0) > (dernier_resultat.get("n") or 0)):
            return None
    return derniere


# --- Les attentes de l'humain -------------------------------------------------------------------------------------
# Le chantier c11 d'un cluster a duré 22 h 47 pour sept heures de travail : deux permissions restées sans réponse,
# l'une la nuit, l'autre une journée entière, ont arrêté l'équipe 14 h 30 — et le REX n'en disait rien, il comptait
# « du premier départ à la dernière acceptation » (épic 221 de KoA). Une attente qu'on ne mesure pas ne se réduit pas.
KOA = "koa"
HUMAIN = "humain"
PERMISSION = re.compile(r"@([\w.-]+) attend une (permission|réponse) depuis (\d+) s")
# Une question posée à l'opérateur par `operateur_alerter` (issue #52 de KoA) : c'est une décision qu'on attend, pas un accord. Elle a
# sa propre clé : la reprise de l'agent ferme une permission, pas une question.
ALERTE = "alerte"
LEVEE_D_UNE_QUESTION = "attente sur une question"
LEVEE = "ATTENTE LEVÉE"
LEVEE_QUI = re.compile(r"@([\w.-]+)")
# Une QUESTION écrite après le dialogue avec l'humain porte déjà sa réponse : elle ne fait attendre personne (issue #22
# de KoA, une attente fictive de 1 h 51 et 30 % au REX au lieu de 2 %).
# Une réponse reçue en dialogue et relayée plus tard : « l'humain a tranché (reçue à 21:04) » date la fermeture à la réponse,
# pas au relais (issue #49 de KoA).
RECUE_A = re.compile(r"re[çc]ue?s?\s+à\s+(\d{1,2})\s*[:h]\s*(\d{2})\b", re.IGNORECASE)
REPONSE_PORTEE = re.compile(r"R[ÉE]PONSE de l['’]humain", re.IGNORECASE)


# Nommer l'humain ferme l'attente, sauf quand le message dit que la demande part : « accord demandé à l'humain », « j'ai relancé
# l'humain », « le point va à la file de l'humain ». Au c40, une attente de 2 h 52 s'affichait 0 h 00 (épic 286 de KoA). Exiger
# l'inverse, une réponse en toutes lettres, cassait cinq attentes sur trente-quatre du même journal : « l'humain vient de poser… ».
DEMANDE_EN_COURS = re.compile(r"\b(?:demand|relanc|pos|soum|transm|remont|signal|adress)\w*\b[^.;:]{0,60}?\s@?(?:l['’])?humain\b"
                              r"|\bfile\s+de\s+l['’]humain|l['’]humain\s+n['’]a\s+pas", re.IGNORECASE)
A_REPONDU = re.compile(r"l['’]humain\s+(?:t['’]|m['’]|nous\s+|vous\s+)?(?:a|vient)\s|\bpar\s+l['’]humain", re.IGNORECASE)


def relaie_l_humain(texte):
    return HUMAIN in texte.lower() and (bool(A_REPONDU.search(texte)) or not DEMANDE_EN_COURS.search(texte))


def recue_a(texte, quand):
    """L'heure de la réponse quand le relais la dit, sinon celle du relais. Une heure plus tardive que lui est de la veille."""
    r = RECUE_A.search(texte)
    if not r or int(r.group(1)) > 23 or int(r.group(2)) > 59:
        return quand
    dite = quand.replace(hour=int(r.group(1)), minute=int(r.group(2)))
    return dite if dite <= quand else dite - datetime.timedelta(days=1)


def attentes_humain(faits):
    """Chaque attente de l'humain, datée : qui, sur quelle mission, pour quoi, de quand à quand.

    Deux causes, toutes deux écrites au journal :
    - **permission** : KoA dit l'agent figé sur une permission (« @x attend une permission depuis N s »), et la lève
      par « ATTENTE LEVÉE — @x … » à la réponse. Un journal d'avant cette ligne se ferme au message suivant de l'agent :
      figé sur sa permission, il ne pouvait rien écrire d'autre.
    - **décision** : un agent écrit sa QUESTION ou son BLOCAGE à @humain. L'attente court jusqu'à ce que l'humain lui
      écrive à la table, ou jusqu'à son premier message qui nomme l'humain sans dire que la demande part — celui qui relaie sa
      réponse (« l'humain a décidé… ») — ou sa clôture. Un pilote coordonne en attendant : son message suivant ne dit rien de la réponse.
      Celle qui porte déjà « RÉPONSE de l'humain » dans le même message est close à son propre horodatage : le dialogue
      a eu lieu avant qu'elle ne s'écrive.
    Une attente encore ouverte au dernier fait a `fin` à None : elle se mesure jusqu'au dernier fait, et se dit en cours."""
    attentes, ouvertes = [], {}

    def fermer(qui, quand, causes):
        for cause in causes:
            a = ouvertes.pop((qui, cause), None)
            if a:
                a["fin"] = max(quand, a["debut"])

    for f in faits:
        auteur, texte, type_ = f.get("Auteur"), f.get("Texte") or "", f.get("Type")
        if auteur == KOA:
            p = PERMISSION.search(texte)
            cle = (p.group(1), ALERTE if p.group(2) == "réponse" else "permission") if p else None
            if p and cle not in ouvertes:
                # À la seconde : retrancher 61 s d'une minute tronquée avancerait le début d'une minute.
                try:
                    envoi = datetime.datetime.strptime(str(f["Quand"])[:19], "%Y-%m-%dT%H:%M:%S")
                except ValueError:
                    envoi = f["quand"]
                debut = (envoi - datetime.timedelta(seconds=int(p.group(3)))).replace(second=0)
                a = {"qui": p.group(1), "cause": "décision" if cle[1] == ALERTE else "permission", "mission": f.get("Mission"), "debut": debut, "fin": None,
                     "n": f.get("MessageId")}
                ouvertes[cle] = a
                attentes.append(a)
            elif type_ == LEVEE and (q := LEVEE_QUI.search(texte)):
                fermer(q.group(1), f["quand"], [ALERTE if LEVEE_D_UNE_QUESTION in texte else "permission"])
            continue
        if auteur == HUMAIN:
            if f.get("Destinataire"):
                fermer(f["Destinataire"], f["quand"], ["décision"])
            continue
        fermer(auteur, f["quand"], ["permission"])
        if relaie_l_humain(texte) or type_ in ("CLÔTURE", "COMPTE RENDU"):
            fermer(auteur, recue_a(texte, f["quand"]), ["décision"])
        if f.get("Destinataire") == HUMAIN and type_ in ("QUESTION", "BLOCAGE"):
            a = {"qui": auteur, "cause": "décision", "mission": f.get("Mission"), "debut": f["quand"], "fin": None,
                 "n": f.get("MessageId")}
            if REPONSE_PORTEE.search(texte):
                a["fin"] = f["quand"]
            else:
                ouvertes[(auteur, "décision")] = a
            attentes.append(a)
    return sorted(attentes, key=lambda a: (a["debut"], a["qui"]))


# Les demandes que la table ne voit pas (issue #28 de KoA) : au chantier c30, le REX disait « 0 permission » pour quatre
# demandes traitées par l'humain — des règles demandées, un refus du classifieur accordé sept heures plus tard, une entrée
# autoMode. Elles passent par les notifications de KoA, qui les lit au Journal et les joint aux faits.
# La nature d'une boîte du terminal, telle que KoA l'écrit (AttentesPermission.Natures.Terminal) : la table en dit déjà
# certaines (« @x attend une permission »), et une attente ne se compte qu'une fois.
BOITE_DU_TERMINAL = "boîte du terminal"


def lire_permissions(permissions):
    """Les demandes de permission jointes par KoA, datées à la minute ; `None` quand il n'en a joint aucune liste : le REX
    le dit, plutôt que de compter zéro."""
    if permissions is None:
        return None
    if not isinstance(permissions, list) or any(not isinstance(p, dict) for p in permissions):
        raise ValueError("les demandes de permission doivent être la liste qu'exporte KoA")
    lues = []
    for p in permissions:
        try:
            debut = minute(p["Debut"])
            fin = minute(p["Fin"]) if p.get("Fin") else None
        except (KeyError, ValueError) as erreur:
            raise ValueError("demande de permission : date illisible") from erreur
        # Le poste où l'accord a été tranché (issue #35 de KoA) : il ne vaut que pour les distros de cette machine, et un
        # chantier repris ailleurs doit savoir lequel lui manque. Absent des faits écrits avant.
        lues.append({"qui": p.get("Qui") or "?", "nature": p.get("Nature") or "permission", "debut": debut, "fin": fin,
                     "poste": p.get("Poste") or ""})
    return lues


def lire_arrets(arrets):
    """Les arrêts que KoA a lus à son Journal — session tombée, arrêt ou redémarrage de WSL —, datés à la minute ; `None`
    quand il n'en a joint aucune liste : la rapidité le dit, plutôt que de compter zéro. Même forme que les permissions."""
    if arrets is None:
        return None
    if not isinstance(arrets, list) or any(not isinstance(a, dict) for a in arrets):
        raise ValueError("les arrêts doivent être la liste qu'exporte KoA")
    lus = []
    for a in arrets:
        try:
            debut = minute(a["Debut"])
            fin = minute(a["Fin"]) if a.get("Fin") else None
        except (KeyError, ValueError) as erreur:
            raise ValueError("arrêt : date illisible") from erreur
        lus.append({"qui": a.get("Qui") or "", "nature": a.get("Nature") or "arrêt", "debut": debut, "fin": fin})
    return lus


# Un refus du classifieur n'arrête pas l'agent : il continue, autrement ou ailleurs, pendant que la carte attend l'humain.
# Au c31, deux refus contournés — une commande simple, puis commande_demander — restaient « en cours » jusqu'à la clôture :
# 2 h 48 d'attente fictive au REX, dont la cible est zéro (issue #33 de KoA).
CLASSIFIEUR = "refus du classifieur"


def reprise_de_l_agent(qui, debut, faits):
    """Le premier message de l'agent à la table après `debut` : la preuve qu'il n'attendait pas, ou None."""
    return min((f["quand"] for f in faits or () if f.get("Auteur") == qui and f["quand"] > debut), default=None)


def joindre_permissions(attentes, permissions, borne, faits=None):
    """Les demandes du Journal rejoignent les attentes de la table, cause « permission », source « Journal ». Une boîte du
    terminal que la table a déjà dite pour le même agent, aux mêmes minutes, ne se compte pas deux fois. Un refus du
    classifieur se ferme au premier message de l'agent qui le suit : il n'a pas attendu au-delà."""
    if not permissions:
        return attentes
    jointes = list(attentes)
    for p in permissions:
        if p["nature"] == CLASSIFIEUR and (repris := reprise_de_l_agent(p["qui"], p["debut"], faits)) and (
                p["fin"] is None or repris < p["fin"]):
            p = dict(p, fin=repris)
        fin = p["fin"] or borne or p["debut"]
        if p["nature"] == BOITE_DU_TERMINAL and any(
                a["qui"] == p["qui"] and a["cause"] == "permission" and a.get("source") is None
                and a["debut"] <= fin and p["debut"] <= (a["fin"] or borne or a["debut"]) for a in jointes):
            continue
        jointes.append({"qui": p["qui"], "cause": "permission", "mission": None, "debut": p["debut"], "fin": p["fin"],
                        "n": None, "source": "Journal : " + p["nature"] + (f" · poste {p['poste']}" if p.get("poste") else "")})
    return sorted(jointes, key=lambda a: (a["debut"], a["qui"]))


# Le journal de la table porte aussi les chantiers d'avant : au c32, deux permissions du 27/11 et une du 04/12 comptaient
# dans « 39 min, 78 % du chantier » d'un chantier parti le 07/12, et étiraient son Gantt sur dix jours. Ce qui attend
# dans les deux heures avant le premier départ est le cadrage de celui-ci ; plus tôt, c'est un autre chantier. Sans
# départ, le dernier fait sert de repère.
CADRAGE = datetime.timedelta(hours=2)


def attentes_du_chantier(attentes, depart, borne):
    """(les attentes du chantier, celles d'avant son cadrage). Une attente encore ouverte est toujours du chantier."""
    repere = depart or borne
    if repere is None:
        return list(attentes), []
    du, avant = [], []
    for a in attentes:
        (du if a["fin"] is None or a["fin"] > repere - CADRAGE else avant).append(a)
    return du, avant


def mot_anciennes(anciennes):
    """Ce qui a été écarté se dit : une attente qui disparaît sans un mot se lirait comme une attente qui n'a pas eu lieu."""
    n = len(anciennes)
    pluriel = "s" if n > 1 else ""
    return (f"{n} attente{pluriel} de l'humain d'un chantier précédent écartée{pluriel} (dès le {heure(anciennes[0]['debut'])}) : "
            "plus de deux heures avant le premier départ, hors du cadrage.")


def debut_du_chantier(attentes, depart):
    """Le cadrage en fait partie : une attente avant le premier départ compte, et la durée qu'on lui oppose aussi."""
    return min([a["debut"] for a in attentes] + ([depart] if depart else []), default=None)


def fin_du_chantier(data, suivi, borne):
    """Clos, un chantier finit à sa dernière acceptation. Le journal, lui, continue : au c44, le ménage de la nuit faisait
    passer la même attente de 43 % à 34 % du chantier entre le REX et le suivi, publiés à une heure d'écart."""
    fins = [s["fin"] for s in suivi.values() if s["fin"]]
    return max(fins) if data.get("closed") and fins else borne


def attentes_avant(attentes, fin):
    """Celles qui comptent dans la durée du chantier : une permission demandée après sa fin n'a rien retardé."""
    return [a for a in attentes if fin is None or a["debut"] <= fin]


def temps_d_attente(attentes, borne):
    """Les minutes où au moins un agent attendait l'humain : deux attentes qui se recouvrent ne comptent qu'une fois."""
    total, courant = 0, None
    for debut, fin in sorted((a["debut"], a["fin"] or borne or a["debut"]) for a in attentes):
        if courant and debut <= courant[1]:
            courant[1] = max(courant[1], fin)
            continue
        if courant:
            total += minutes_entre(*courant)
        courant = [debut, fin]
    if courant:
        total += minutes_entre(*courant)
    return total


def source_attente(a):
    """Le numéro du message, ou la source du Journal : une attente lue au Journal n'a pas de numéro, et « (n°) » vide
    s'affichait à sa place au suivi du c33."""
    return a.get("source") or f"n°{a['n']}"


def ligne_attente(a, borne):
    fin = heure(a["fin"]) if a["fin"] else "en cours"
    return [a["qui"], a["mission"] or "—", a["cause"], heure(a["debut"]), fin, duree(a["debut"], a["fin"] or borne),
            source_attente(a)]


def section_attentes(attentes, borne, journal, permissions=True, anciennes=()):
    if not journal:
        return "Pas mesuré : la génération n'a pas reçu le journal de la Cantina.\n"
    # Sans la liste du Journal, seules les permissions que la table a dites comptent : un zéro ne se lirait pas comme tel.
    sans_journal = ("" if permissions is not None else
                    "\nLes demandes de permission du Journal de KoA n'ont pas été reçues : seules comptent celles que la table a "
                    "dites. Un KoA plus récent les joint.\n")
    if anciennes:
        sans_journal += "\n" + mot_anciennes(anciennes) + "\n"
    if not attentes:
        return "Aucune : personne n'a attendu l'humain.\n" + sans_journal
    return (sans_journal.strip() + "\n\n" if sans_journal else "") + (tableau(["Qui", "Mission", "Cause", "Début", "Fin", "Durée", "Source"], [ligne_attente(a, borne) for a in attentes]) +
            "\nUne permission se pose au tour de table, éprouvée à blanc ; une décision prévisible se met au mandat. "
            "Après le lancement, un obstacle se résout, et seul l'impossible va à la file de l'humain. Chaque attente "
            "après le lancement appelle une observation au REX.\n")


def motif(mission):
    """Le « Pourquoi » d'une mission non réalisée : `note`, le champ que nomme la skill et que lit déjà la page de suivi.
    `gap` reste lu à défaut, pour les registres écrits avant l'issue 23 de KoA, où le bilan seul le lisait."""
    return mission.get("note") or mission.get("gap")


def etat(mission, s, avec_journal):
    if not avec_journal:
        return clean(mission.get("state") or PAS_MESURE)
    if mission.get("state") in ("abandonnée", "reportée"):
        return mission["state"]
    if s["acceptee"]:
        return "acceptée"
    # Un RÉSULTAT sans départ connu n'est pas « à venir » : elle est partie sans que la table le dise.
    if not s["debut"] and not s["resultats"] and not s["revues"]:
        return "prévue"
    if s["revues"]:
        return "en reprise"
    return "en revue" if s["resultats"] else "en cours"


PREVU_PAR_DEFAUT = 30


def prevu(mission):
    """La durée prévue de la fiche (« Prévu »), en minutes, telle que le registre la porte : rien d'autre ne l'estime."""
    valeur = mission.get("estimate_min")
    return valeur if isinstance(valeur, int) and not isinstance(valeur, bool) and valeur > 0 else None


def duree_attendue(mission, s):
    """Ce qu'une mission peut durer sans déborder, depuis son départ : le « Prévu » de sa fiche, à défaut celui du registre.

    Une mission mise en file d'avance porte un « Prévu » cumulé (« 1 h 40, avec les deux précédentes ») : la mesurer aux 35 min
    du registre comptait l'attente de son tour comme un dépassement, et mettait « 0 % du temps utile » à un chantier fini
    avant l'heure (issue #48 de KoA). Une fiche renvoyée plus tard repart de son envoi. Le plan, lui, garde le registre."""
    return s["attendue"] or prevu(mission)


def ordre_vague(m):
    return (m["wave"] if isinstance(m.get("wave"), int) else 10 ** 6, m["id"])


def gantt(missions, suivi, borne, attentes=()):
    """Le plan entier : ce qui est parti à ses heures, ce qui reste derrière ses dépendances, à sa durée prévue.

    Ce qui n'est pas parti n'a pas d'heure : il se place après ses dépendances, ou au dernier fait du journal, jamais à
    l'heure de génération — mêmes entrées, mêmes octets."""
    lignes = ["gantt", "    dateFormat YYYY-MM-DDTHH:mm", "    axisFormat %d/%m %Hh"]
    vague = object()
    parties = 0
    for m in sorted(missions, key=ordre_vague):
        s = suivi[m["id"]]
        if m.get("wave") != vague:
            vague = m.get("wave")
            lignes.append(f"    section Vague {vague if vague is not None else '?'}")
        tache = re.sub(r"[^A-Za-z0-9_]", "_", m["id"])
        if s["debut"]:
            fin = s["fin"] or borne
            if fin <= s["debut"]:
                fin = s["debut"] + datetime.timedelta(minutes=1)
            statut = "done" if s["fin"] else "active"
            lignes.append(f"    {m['id']} :{statut}, {tache}, {s['debut']:%Y-%m-%dT%H:%M}, {fin:%Y-%m-%dT%H:%M}")
            parties += 1
            continue
        duree_prevue = f"{prevu(m) or PREVU_PAR_DEFAUT}m"
        apres = [re.sub(r"[^A-Za-z0-9_]", "_", d) for d in m.get("depends_on") or []]
        quand = f"after {' '.join(apres)}" if apres else f"{borne:%Y-%m-%dT%H:%M}"
        lignes.append(f"    {m['id']} :{tache}, {quand}, {duree_prevue}")
    if not parties:
        return "Aucune mission partie : pas de Gantt.\n"
    lignes += lignes_gantt_attentes(attentes, borne, "    ")
    note = ("" if all(prevu(m) or suivi[m["id"]]["debut"] for m in missions) else
            f"\nUne mission sans `estimate_min` au registre tient {PREVU_PAR_DEFAUT} min au Gantt : ce n'est pas une estimation.\n")
    return "```mermaid\n" + "\n".join(lignes) + "\n```\n" + note


def lignes_gantt_attentes(attentes, borne, retrait):
    """Les attentes de l'humain sous le plan, en rouge : un trou dans les barres se lit comme une équipe lente, pas
    comme une équipe arrêtée."""
    if not attentes:
        return []
    lignes = [f"{retrait}section Attente de l'humain"]
    for i, a in enumerate(attentes, 1):
        fin = max(a["fin"] or borne or a["debut"], a["debut"] + datetime.timedelta(minutes=1))
        nom = re.sub(r"[:#;]", " ", f"{a['qui']} {a['cause']}")
        lignes.append(f"{retrait}{nom} :crit, H{i}, {a['debut']:%Y-%m-%dT%H:%M}, {fin:%Y-%m-%dT%H:%M}")
    return lignes


def tableau(entetes, lignes):
    if not lignes:
        return "Aucun.\n"
    tete = "| " + " | ".join(entetes) + " |\n|" + "---|" * len(entetes) + "\n"
    return tete + "\n".join("| " + " | ".join(clean(v) for v in ligne) + " |" for ligne in lignes) + "\n"


def jetons(nombre):
    """Assez pour comparer deux missions d'un coup d'œil ; le détail reste dans le fichier des coûts."""
    if nombre >= 1_000_000:
        return f"{nombre / 1_000_000:.2f} M".replace(".", ",")
    return f"{nombre / 1_000:.1f} k".replace(".", ",")


def valeurs(cout, cle):
    return ", ".join(str(v) for v in cout.get(cle) or []) or PAS_MESURE


def ligne_cout(libelle, cout):
    return [libelle, valeurs(cout, "Modeles"), valeurs(cout, "Efforts"), str(cout.get("Tours", 0)), jetons(cout.get("CacheLu", 0)),
            jetons(cout.get("CacheCree", 0)), jetons(cout.get("Sortie", 0))]


def vise(mission):
    """Le niveau que le plan visait pour cette mission, ou un tiret : un plan qui n'en dit rien ne visait rien."""
    parts = [mission.get("model") or "", mission.get("effort") or ""]
    return " / ".join(p or "?" for p in parts) if any(parts) else "—"


def hors_vise(mission, cout):
    """Vrai si la mission a tourné à un autre niveau que celui visé. Un sous-agent moins cher ne fait pas un écart : le modèle
    visé doit seulement être parmi ceux mesurés. Rien de mesuré, rien à comparer."""
    if not cout or not cout.get("Modeles"):
        return False
    modele, effort = mission.get("model") or "", mission.get("effort") or ""
    if modele and not any(modele in str(m) for m in cout.get("Modeles") or []):
        return True
    return bool(effort and cout.get("Efforts") and effort not in cout.get("Efforts"))


def cellule_vise(mission, cout):
    return vise(mission) + (" (écart)" if hors_vise(mission, cout) else "")


def lire_couts(couts):
    if couts is None:
        return None
    if not isinstance(couts, dict) or not isinstance(couts.get("Missions"), dict):
        raise ValueError("les coûts doivent être l'objet qu'exporte KoA")
    return couts


def section_couts(missions, couts):
    """Lu par KoA dans les transcripts. Ce tableau n'existe que s'il est vrai : un agent illisible se nomme, sa part n'est pas un zéro."""
    if couts is None:
        return "Pas mesuré : la génération n'a pas reçu les coûts, relevés par KoA à chaque actualisation.\n"
    par_mission = couts["Missions"]
    connues = [m["id"] for m in missions]
    # Une mission lancée hors du registre a coûté quand même : elle se voit, et l'écart avec le plan aussi.
    ids = connues + sorted(i for i in par_mission if i not in connues)
    # Pas de tour attribué : un tiret, pas un zéro, car rien ne dit que la mission n'a rien coûté.
    par_id = {m["id"]: m for m in missions}
    # Le visé en dernière colonne : le niveau que le plan avait choisi, face à celui qu'on a mesuré (épic 247 de KoA).
    lignes = [(ligne_cout(i, par_mission[i]) if i in par_mission else [i, *["—"] * 6]) + [cellule_vise(par_id.get(i, {}), par_mission.get(i))]
              for i in ids]
    lignes.append(ligne_cout("hors mission", couts.get("HorsMission") or {}) + [""])
    lignes.append(ligne_cout("total", couts.get("Total") or {}) + [""])
    note = ("\nLes totaux sont exacts. L'attribution est approchée : un tour compte pour la mission du dernier message "
            "que son agent a envoyé ou reçu. « hors mission » : prise de poste, coordination, finalisation et clôture. "
            "« Visé » : le modèle et l'effort que le plan choisissait ; « écart » quand la mission a tourné à un autre niveau.\n")
    if couts.get("NonMesures"):
        note += f"\nTranscript non lu, ces chiffres sont donc des minimums : {clean(couts['NonMesures'])}.\n"
    return (tableau(["Mission", "Modèle", "Effort", "Tours", "Lus en cache", "Créés en cache", "Sortie", "Visé"], lignes) + note
            + section_couts_par_agent(couts) + section_couts_par_modele(ids, couts))


def relu_par_tour(part):
    """Le contexte relu à chaque tour, en moyenne : ce qui fait le coût d'un agent qui tourne longtemps (issue #30 de KoA)."""
    return jetons(part.get("CacheLu", 0) / part["Tours"]) if part.get("Tours") else "—"


def section_couts_par_agent(couts):
    """Ce que chaque agent a coûté, et sa part hors mission : la coordination de l'orchestrateur, le tour de table et les
    clôtures ne se distinguaient pas dans le « hors mission » (issue #30 de KoA). Absent d'un KoA qui ne le mesure pas."""
    agents = couts.get("Agents")
    if not isinstance(agents, dict) or not agents:
        return ""
    total = (couts.get("Total") or {}).get("Tours") or 0
    lignes = []
    for nom in sorted(agents):
        a = agents[nom] or {}
        t, h = a.get("Total") or {}, a.get("HorsMission") or {}
        part = f"{round(100 * t.get('Tours', 0) / total)} %" if total else "—"
        lignes.append([nom, valeurs(t, "Modeles"), str(t.get("Tours", 0)), part, jetons(t.get("CacheLu", 0)), jetons(t.get("Sortie", 0)),
                       relu_par_tour(t), str(h.get("Tours", 0))])
    return ("\n### Par agent\n\n"
            + tableau(["Agent", "Modèles", "Tours", "Part des tours", "Lus en cache", "Sortie", "Relu par tour", "Tours hors mission"], lignes)
            + "\nSous-agents compris : leurs tours sont ceux de l'agent qui les a lancés, sur leur propre modèle.\n")


def section_couts_par_modele(ids, couts):
    """La part de chaque modèle dans une mission : `Modèle` disait « haiku, opus » sans dire combien chacun, et ce que la
    délégation à des sous-agents fait gagner ne se mesurait pas (issue #30 de KoA). Seules les portées à plusieurs modèles,
    et le total : une mission à un seul modèle est déjà dite plus haut."""
    par_mission = couts["Missions"]
    portees = [(i, par_mission[i]) for i in ids if i in par_mission]
    portees += [("hors mission", couts.get("HorsMission") or {}), ("total", couts.get("Total") or {})]
    lignes = []
    for libelle, cout in portees:
        modeles = cout.get("ParModele")
        if not isinstance(modeles, dict) or not modeles or (len(modeles) < 2 and libelle != "total"):
            continue
        for modele in sorted(modeles):
            p = modeles[modele] or {}
            part = f"{round(100 * p.get('Tours', 0) / cout['Tours'])} %" if cout.get("Tours") else "—"
            lignes.append([libelle, modele, str(p.get("Tours", 0)), part, jetons(p.get("CacheLu", 0)), jetons(p.get("CacheCree", 0)),
                           jetons(p.get("Sortie", 0)), relu_par_tour(p)])
    if not lignes:
        return ""
    return ("\n### Par modèle\n\n"
            + tableau(["Portée", "Modèle", "Tours", "Part des tours", "Lus en cache", "Créés en cache", "Sortie", "Relu par tour"], lignes))


def lignes_cout_total(couts):
    if couts is None:
        return [["Coût (tours, jetons, modèle, effort)", PAS_MESURE]]
    total = couts.get("Total") or {}
    hors = couts.get("HorsMission") or {}
    part = round(100 * hors.get("Tours", 0) / total["Tours"]) if total.get("Tours") else 0
    non_mesures = couts.get("NonMesures") or []
    return [
        ["Tours" + (" (minimum : un agent non mesuré)" if non_mesures else ""), str(total.get("Tours", 0))],
        ["Lus en cache / créés en cache / sortie", f"{jetons(total.get('CacheLu', 0))} / {jetons(total.get('CacheCree', 0))} / {jetons(total.get('Sortie', 0))}"],
        ["Modèle / effort", f"{valeurs(total, 'Modeles')} / {valeurs(total, 'Efforts')}"],
        ["Part des tours hors mission", f"{part} %"],
    ]


def ligne_niveaux(missions, couts):
    """Combien de missions visaient un niveau, et combien ont tourné à un autre : ce que le REX relit pour régler la grille."""
    visees = [m for m in missions if m.get("model") or m.get("effort")]
    if couts is None:
        return [["Missions au niveau visé", PAS_MESURE]]
    if not visees:
        return [["Missions au niveau visé", "aucun niveau visé au plan"]]
    par_mission = couts["Missions"]
    ecarts = [m["id"] for m in visees if hors_vise(m, par_mission.get(m["id"]))]
    return [["Missions à un niveau visé / hors du niveau visé",
             f"{len(visees)} / {len(ecarts)}" + (f" ({', '.join(ecarts)})" if ecarts else "")]]


def lignes_attente(faits, attentes, depart=None, fin=None):
    """La part du chantier passée à attendre l'humain, de son début — cadrage compris — à sa fin, ou au dernier fait."""
    if not faits:
        return [["Attente de l'humain", "aucun fait"]]
    borne = fin or max(f["quand"] for f in faits)
    attentes = attentes_avant(attentes, borne)
    debut = debut_du_chantier(attentes, depart) or min(f["quand"] for f in faits)
    attendu, etendue = temps_d_attente(attentes, borne), minutes_entre(debut, borne)
    depuis = "depuis le premier départ" if depart and debut >= depart else "depuis le cadrage" if depart else "depuis le premier fait"
    part = f" ({round(100 * attendu / etendue)} % des {duree_minutes(etendue)} {depuis})" if etendue else ""
    permissions = sum(1 for a in attentes if a["cause"] == "permission")
    lignes = [
        ["Attente de l'humain (au moins un agent arrêté)", duree_minutes(attendu) + part],
        ["Attentes de l'humain : permissions / décisions", f"{permissions} / {len(attentes) - permissions}"],
    ]
    if depart:
        lignes.append(["Attente de l'humain après le lancement (cible : 0)", duree_minutes(attente_apres_lancement(attentes, depart, borne))])
    return lignes


def attente_apres_lancement(attentes, depart, borne):
    """Ce qui attend avant le premier départ appartient au cadrage et au tour de table, où l'humain est là exprès. Après,
    le chantier s'exécute sans lui : chaque minute est un geste que l'audit n'a pas posé. None sans départ."""
    if not depart:
        return None
    return temps_d_attente([dict(a, debut=max(a["debut"], depart)) for a in attentes if (a["fin"] or borne) > depart], borne)


def mesures(missions, suivi, faits, couts=None, attentes=(), fin=None):
    """Ce qui se compare d'un chantier à l'autre ; sans journal, rien n'est mesuré, et c'est dit."""
    if faits is None:
        return "Pas mesuré : la génération n'a pas reçu le journal de la Cantina.\n"
    return tableau(["Mesure", "Valeur"], lignes_mesures(missions, suivi, faits, couts, attentes, fin))


def lignes_mesures(missions, suivi, faits, couts=None, attentes=(), fin=None):
    jalons = [m for m in missions if m["id"].startswith("I")]
    debuts = [s["debut"] for s in suivi.values() if s["debut"]]
    fins = [s["fin"] for s in suivi.values() if s["fin"]]
    defauts = sum(1 for j in jalons if suivi[j["id"]]["refus"] or suivi[j["id"]]["blocages"])
    lignes = [
        ["Missions au plan / parties / acceptées", f"{len(missions)} / {len(debuts)} / {len(fins)}"],
        ["Revues refusées ou non concluantes (reprises)", str(sum(s["refus"] for s in suivi.values()))],
        ["Blocages remontés", str(sum(len(s["blocages"]) for s in suivi.values()))],
        ["Jalons d'intégration / ayant trouvé un défaut", f"{len(jalons)} / {defauts}"],
        ["Du premier départ à la dernière acceptation", duree(min(debuts), max(fins)) if debuts and fins else PAS_MESURE],
        *lignes_attente(faits, attentes, min(debuts) if debuts else None, fin),
        *lignes_cout_total(couts),
        *ligne_niveaux(missions, couts),
    ]
    return lignes


def section_illisibles(suivi):
    """Les REVUE dont le verdict ne s'est pas lu : écartées de l'état, elles se disent ici plutôt que de faire reculer une
    mission sans un mot (issue #20 de KoA)."""
    lignes = [[i, f"n°{r['n']}", r["par"]] for i, s in suivi.items() for r in s["illisibles"]]
    if not lignes:
        return ""
    return ("\n## REVUE au verdict illisible\n\n"
            "Ni ACCEPTÉ, ni REFUSÉ, ni NON_CONCLUANT après « REVUE <id> — » : elles ne comptent pas dans l'état de la mission. "
            "Une revue se reposte au format « REVUE <id> — <VERDICT>, sur <SHA> ».\n\n"
            + tableau(["Mission", "Message", "Par"], lignes))


def render(data, evenements=None, couts=None, permissions=None, arrets=None):
    data = lire_registre(data)
    faits = lire_evenements(evenements) if evenements is not None else None
    couts = lire_couts(couts)
    permissions = lire_permissions(permissions)
    arrets = lire_arrets(arrets)
    missions = data["missions"]
    suivi = suivre(missions, faits or [])
    borne = max((f["quand"] for f in faits), default=None) if faits else None
    journal = faits is not None
    depart = min((s["debut"] for s in suivi.values() if s["debut"]), default=None)
    attentes, anciennes = attentes_du_chantier(joindre_permissions(attentes_humain(faits), permissions, borne, faits) if faits else [],
                                               depart, borne)
    nom = clean(data["name"])

    def ligne_plan(m):
        s = suivi[m["id"]]
        return [m["id"], m.get("wave"), m.get("feature"), m.get("owner"), m.get("depends_on") or "—",
                m.get("reviewers"), m.get("criticality"), etat(m, s, journal), duree_minutes(prevu(m)),
                heure(s["debut"]) if journal else m.get("start"), heure(s["fin"]) if journal else m.get("end"),
                duree(s["debut"], s["fin"]) if journal else PAS_MESURE]

    def preuve(m):
        a = suivi[m["id"]]["acceptee"]
        if not a:
            return clean(m.get("evidence"))
        source = (f"{a.get('source', 'REVUE')} n°{a['n']} de {a['par']}" + (" (sans relecteur)" if a.get("source") else "")
                  + (f", sur {a['sha']}" if a["sha"] else ", SHA non cité"))
        return source + (f" ; {clean(m.get('evidence'))}" if m.get("evidence") else "")

    criteres = "".join(f"- **{m['id']}** : " + "; ".join(clean(c) for c in (m.get("criteria") or [NON_RENSEIGNE])) + "\n"
                       for m in missions)
    blocages = [[b["Mission"], b.get("Auteur"), heure(b["quand"]), b.get("Texte"), f"n°{b.get('MessageId')}"]
                for s in suivi.values() for b in s["blocages"]]
    # La liste de départ est l'audit du tour de table : tant qu'une ligne n'est pas éprouvée, rien ne part.
    depart = ("Chaque geste qui sort du dépôt de son agent, éprouvé au tour de table. Rien ne part tant qu'une ligne "
              "n'est pas « éprouvé ».\n\n" + tableau(["Rôle", "Geste", "Ce qu'il touche", "État", "Preuve ou ce qu'il faut"],
                                                    [[r.get("role"), r.get("gesture"), r.get("touches"), r.get("state"),
                                                      r.get("proof")] for r in data["readiness"]])
              if data["readiness"] else "Pas d'audit au registre : le tour de table n'a rien écrit.\n")
    file_humain = ("Ce que l'équipe n'a pas pu résoudre seule, présenté à l'humain à la fin du chantier.\n\n" +
                   tableau(["Geste ou décision", "Pour", "Pourquoi impossible", "Défaut pris", "Comment le faire"],
                           [[q.get("gesture"), q.get("by"), q.get("why"), q.get("default"), q.get("how")]
                            for q in data["human_queue"]])
                   if data["human_queue"] else "Vide : rien n'attend l'humain.\n")
    plan = (f"# Plan — {nom}\n\n"
            f"**Résultat attendu** : {clean(data.get('result'))}  \n"
            f"**Fini quand** : {clean(data.get('done_when'))}  \n"
            f"**Hors périmètre** : {clean(data.get('out_of_scope'))}  \n"
            f"**Cadrage** : {clean(data.get('framing'))}  \n"
            f"**Équipe** : {clean(data.get('team'))}  \n"
            f"**État au** : {etat_au(borne, journal)}\n\n"
            "## Signaux\n\n" + ("".join(f"- {clean(x)}\n" for x in signaux(data, faits))
                                or "Aucun : le plan porte ce que le registre contrôle.\n") +
            "\n## Liste de départ\n\n" + depart +
            "\n## Features\n\n" + tableau(["Feature", "Branche", "Finalisation"],
                                        [[f.get("name"), f.get("branch"), f.get("finalize")] for f in data["features"]]) +
            "\n## Missions\n\n" + tableau(["Id", "Vague", "Feature", "Pour", "Dépend de", "Relu par", "Criticité", "État",
                                           "Prévu", "Début", "Fin", "Durée"], [ligne_plan(m) for m in missions]) +
            "\n## Coût par mission\n\n" + section_couts(missions, couts) +
            "\n## Fini quand, par mission\n\n" + (criteres or "Aucune mission.\n") +
            "\n## Gantt\n\n" + (gantt(missions, suivi, borne, attentes) if faits else "Pas mesuré : aucun fait de la Cantina reçu.\n") +
            "\n## Risques\n\n" + tableau(["Risque", "Ce qui le montrerait", "État"],
                                         [[r.get("risk"), r.get("signal"), r.get("status")] for r in data["risks"]]) +
            "\n## Blocages remontés\n\n" + (tableau(["Mission", "Par", "Quand", "Message", "Source"], blocages)
                                             if journal else "Pas mesuré.\n") +
            "\n## Attentes de l'humain\n\n" + section_attentes(attentes, borne, journal, permissions, anciennes) +
            "\n## File de l'humain\n\n" + file_humain +
            "\n## Décisions\n\n" + tableau(["Décision", "Motif"], [[d.get("decision"), d.get("reason")] for d in data["decisions"]]) +
            "\n## Suivi\n\n" + ("".join(f"- {clean(x)}\n" for x in data["follow_up"]) or "Aucun.\n"))

    faites = [m for m in missions if suivi[m["id"]]["acceptee"] or (not journal and m.get("state") == "acceptée")]
    restantes = [m for m in missions if m not in faites]
    bilan = (f"# Bilan technico-fonctionnel — {nom}\n\n"
             "Les verdicts cités sont les déclarations des relecteurs, à leur numéro de message : ce bilan ne les certifie pas.\n\n"
             "## Réalisé\n\n" + tableau(["Mission", "Résultat", "Preuve"], [[m["id"], m.get("result"), preuve(m)] for m in faites]) +
             "\n## Non réalisé\n\n" + tableau(["Mission", "État", "Pourquoi"],
                                              [[m["id"], etat(m, suivi[m["id"]], journal), motif(m)] for m in restantes]) +
             "\n## Choix structurants\n\n" + tableau(["Décision", "Motif"], [[d.get("decision"), d.get("reason")] for d in data["decisions"]]) +
             "\n## Écarts\n\n" + (tableau(["Mission", "Revues refusées", "Blocages"],
                                           [[i, str(s["refus"]), str(len(s["blocages"]))] for i, s in suivi.items()
                                            if s["refus"] or s["blocages"]]) if journal else "Pas mesuré.\n") +
             section_illisibles(suivi) +
             "\n## Pas vérifié\n\n" + tableau(["Mission", "Pas vérifié"], [[m["id"], m.get("unverified")] for m in missions]) +
             "\n## File de l'humain\n\n" + file_humain +
             "\n## Mesures\n\n" + mesures(missions, suivi, faits, couts, attentes))

    retenues = [o for o in data["observations"] if not o.get("duplicate_of")]
    doublons = [o for o in data["observations"] if o.get("duplicate_of")]
    actions = actions_du_rex(retenues)
    ids = {id(a["source"]): a["id"] for a in actions}
    avec_etat = any(a["etat"] for a in actions)
    indicateurs = indicateurs_rex(data, retenues, missions, suivi, faits, borne, couts, attentes, arrets)
    rex = (f"# {reference('rex', nom)} — Retour d'expérience du chantier {nom}\n\n"
           "## Indicateurs\n\n" + section_indicateurs_md(indicateurs) +
           "\n## Actions à porter\n\n" + ("Triées par ROI, puis par gain, puis par effort. Effort et gain en minutes par "
                                         "chantier : des estimations, pas des mesures.\n\n" if any(a["roi"] for a in actions) else "") +
           tableau(["Id", "Obs.", "Action", "Coût", "Effort", "Gain", "ROI"] + (["État"] if avec_etat else []),
                   [[a["id"], a["obs"], a["action"], a["cost"], estimation(a["effort_min"], a["effort"]),
                     estimation(a["gain_min"], a["gain"]), libelle_roi(a)] + ([a["etat"][1] if a["etat"] else "à porter"]
                                                                              if avec_etat else []) for a in actions]) +
           mot_numerotees(actions) +
           "\n## Observations\n\n" + tableau(["Id", "Fait", "Preuve", "Cause établie ou hypothèse", "Coût", "Portée", "Action"],
                                           [[o.get("id"), o.get("fact"), o.get("evidence"), o.get("cause"), o.get("cost"),
                                             o.get("scope"), "; ".join(f"{ids[id(a)]} — {a['action']}" for a in entrees_action(o))]
                                            for o in retenues]) +
           "\n## Doublons écartés\n\n" + tableau(["Id", "Doublon de"], [[o.get("id"), o["duplicate_of"]] for o in doublons]) +
           "\n## Attentes de l'humain\n\n" + section_attentes(attentes, borne, journal, permissions, anciennes) +
           "\n## Mesures du chantier\n\n" + mesures(missions, suivi, faits, couts, attentes, fin_du_chantier(data, suivi, borne)))

    # La note de livraison se lit sans savoir ce qu'est un SHA : seule la déclaration « delivered », posée après la
    # livraison effective, fait passer une capacité dans « disponible ».
    libelles = {"finalized": "prête, pas encore livrée", "planned": "prévue", "dropped": "abandonnée"}
    livrees = [c for c in data["capabilities"] if c.get("state") == "delivered"]
    autres = [c for c in data["capabilities"] if c.get("state") != "delivered"]
    livraison = (f"# {reference('livraison', nom)} — Note de livraison du chantier {nom}\n\n"
                 "## Ce qui est disponible\n\n" + tableau(["Fonction", "Comment s'en servir", "Limites", "Prérequis"],
                                                          [[c.get("name"), c.get("usage"), c.get("limits"), c.get("prerequisites")]
                                                           for c in livrees]) +
                 "\n## Ce qui n'est pas encore disponible\n\n" +
                 tableau(["Fonction", "Où elle en est"], [[c.get("name"), libelles.get(c.get("state"), c.get("state") or "non livrée")]
                                                          for c in autres]))
    return {"plan.md": plan, "bilan.md": bilan, "rex.md": rex, "livraison.md": livraison,
            "livraison.html": note_livraison(data),
            "rex.html": page_rex(data, missions, suivi, faits, borne, couts, attentes, permissions, anciennes, indicateurs),
            "suivi.html": page_suivi(data, missions, suivi, journal, borne, couts, attentes, anciennes)}


# --- La note de livraison -------------------------------------------------------------------------------------------
# Épic 233 de KoA : la note des autres métiers n'était qu'un inventaire en deux tableaux, qu'un opérateur a dû reprendre
# à la main avant de la diffuser — « un document destiné au métier, pour lui expliquer les mises à jour, les nouveaux
# process, règles, screens à l'appui, pédagogique ». Le gabarit est celui de la note reprise, figé par des tests :
# public en tête, un geste par sous-titre, une capture par geste, rien de ce que seule l'équipe comprend.

def t(valeur):
    """Un texte de la note : échappé, et sans SHA — le métier ne sait pas ce que c'est, et n'a pas à l'apprendre."""
    if valeur is None or valeur == "" or valeur == []:
        return ""
    texte = ", ".join(map(str, valeur)) if isinstance(valeur, list) else str(valeur)
    return h(re.sub(r"\s{2,}", " ", SHA.sub("", texte)).strip())


def ancre(titre, deja):
    base = re.sub(r"[^a-z0-9]+", "-", sans_accents(titre).lower()).strip("-") or "section"
    cle, n = base, 2
    while cle in deja:
        cle, n = f"{base}-{n}", n + 1
    deja.add(cle)
    return cle


ETIQUETTES = {"info": "Bon à savoir", "astuce": "Astuce", "attention": "Attention", "nouveau": "Nouveau"}


def encart(kind, texte):
    return f'<div class="encart {kind}"><p class="etiq">{ETIQUETTES[kind]}</p><p>{texte}</p></div>'


RIEN = re.compile(r"(?:aucune?|rien|néant|—|-)\s*\.?", re.IGNORECASE)


def geste(c, numero):
    """Un geste de « Ce qui change pour vous » : qui, les étapes, la capture. Une capture absente se dit (loi 4)."""
    morceaux = []
    if c.get("who"):
        morceaux.append(f'<p class="qui"><strong>Qui :</strong> {t(c["who"])}</p>')
    etapes = [t(e) for e in c["steps"] if e] or ([t(c["usage"])] if c.get("usage") else [])
    if etapes:
        morceaux.append("<ol>" + "".join(f"<li>{e}</li>" for e in etapes) + "</ol>")
    for capture in c["screenshots"]:
        numero[0] += 1
        legende = t(capture.get("caption")) or "Légende non renseignée."
        morceaux.append(f'<figure><img src="{h(capture["file"])}" alt="{legende}" loading="lazy">'
                        f'<figcaption><span class="num">Figure {numero[0]}.</span>{legende}</figcaption></figure>')
    if not c["screenshots"]:
        morceaux.append(encart("attention", f"Pas de capture : {t(c.get('no_screenshot')) or 'non renseigné'}."))
    for e in c["notes"]:
        morceaux.append(encart(e["kind"], t(e.get("text"))))
    # Chacun sa ligne, et les limites en encart : en petit gris au bout d'un paragraphe, « 1 500 est lu comme 1 et 500 » ne se
    # voyait pas. « Aucun. » n'apprend rien à personne.
    for cle, libelle in (("rules", "Règles"), ("prerequisites", "Prérequis")):
        if c.get(cle) and not RIEN.fullmatch(str(c[cle]).strip()):
            morceaux.append(f'<p class="pied"><strong>{libelle} :</strong> {t(c[cle])}</p>')
    if c.get("limits") and not RIEN.fullmatch(str(c["limits"]).strip()):
        morceaux.append(f'<div class="encart attention"><p class="etiq">À savoir</p><p>{t(c["limits"])}</p></div>')
    return "".join(morceaux)


def note_livraison(data):
    note, nom = data["delivery_note"], t(data["name"])
    livrees = [c for c in data["capabilities"] if c.get("state") == "delivered"]
    autres = [c for c in data["capabilities"] if c.get("state") != "delivered"]
    libelles = {"finalized": "prête, pas encore livrée", "planned": "prévue", "dropped": "abandonnée"}
    deja, sections, numero = set(), [], [0]

    def section(titre, corps):
        sections.append((titre, ancre(titre, deja), corps))

    points = [f"<li>{t(p)}</li>" for p in note["highlights"] if p]
    if not livrees:
        points.insert(0, "<li><strong>Rien n’est encore livré</strong> : cette note se complète à la livraison.</li>")
    verifie = (f'<p>{t(note["verified"])}</p>' if note.get("verified")
               else f'<p class="non-renseigne">Ce qui a été vérifié, où et avec quels comptes : {NON_RENSEIGNE.lower()}.</p>')
    section("En bref", f"<ul>{''.join(points)}</ul>" if points else verifie)
    if livrees:
        corps = []
        for c in livrees:
            titre = str(c.get("name") or NON_RENSEIGNE)
            corps.append(f'<h3 id="{ancre(titre, deja)}">{t(titre)}</h3>{geste(c, numero)}')
        section("Ce qui change pour vous", "".join(corps))
    if note["rules"]:
        section("Ce que fait l’application", "".join(
            (f"<h3>{t(r.get('title'))}</h3>" if r.get("title") else "") + f"<p>{t(r.get('text'))}</p>" for r in note["rules"]))
    if note["faq"]:
        section("Questions fréquentes", "".join(
            f"<h3>{t(q.get('question'))}</h3><p>{t(q.get('answer'))}</p>" for q in note["faq"]))
    if autres:
        section("Ce qui n’est pas encore là", "<ul>" + "".join(
            f"<li><strong>{t(c.get('name'))}</strong> — {t(libelles.get(c.get('state'), c.get('state') or 'non livrée'))}"
            + (f" : {t(c['limits'])}" if c.get("limits") else "") + "</li>" for c in autres) + "</ul>")
    else:
        section("Ce qui n’est pas encore là", "<p>Tout ce qui était prévu est livré." + (" Les limites connues sont signalées « À savoir », sous chaque geste."
                                                       if any(c.get("limits") and not RIEN.fullmatch(str(c["limits"]).strip())
                                                              for c in livrees) else "") + "</p>")
    if note["next"]:
        section("Et ensuite", "<ul>" + "".join(f"<li>{t(n)}</li>" for n in note["next"] if n) + "</ul>")

    # Ce qui a été vérifié vient en dernier : vingt lignes serrées sous « En bref » arrêtaient le lecteur avant ce qui change pour lui.
    if points:
        section("Ce qui a été vérifié", verifie)
    ref = t(reference("livraison", data["name"]))
    meta = f'<li class="ref">Réf. <code>{ref}</code></li>' + "".join(f"<li>{v}</li>" for v in (t(note.get("date")),
                                             f"Pour : {t(data['audience'])}" if data.get("audience") else "") if v)
    public = ("" if data.get("audience")
              else '<p class="alerte">Public non renseigné : il se demande au cadrage (audience).</p>')
    sommaire = "".join(f'<li><a href="#{a}">{h(titre)}</a></li>' for titre, a, _ in sections)
    corps = "".join(f'<h2 id="{a}">{h(titre)}</h2>{c}' for titre, a, c in sections)
    return NOTE_GABARIT.format(titre=t(note.get("title")) or nom, ref=ref, sous_titre=t(note.get("subtitle")),
                               meta=meta, public=public, sommaire=sommaire, corps=corps)


NOTE_GABARIT = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{ref} — {titre}</title>
<style>
:root {{
  --fond: #f6f5f2; --papier: #ffffff; --encre: #1d2330; --doux: #5b6372; --trait: #e3e1dc;
  --accent: #2f5bd3; --accent-doux: #e8eefc; --vert: #1f7a4d; --vert-doux: #e6f4ec;
  --ambre: #9a6400; --ambre-doux: #fbf1dc; --violet: #6a3fb5; --violet-doux: #f0eafb;
  --ombre: 0 1px 2px rgba(20,24,33,.06), 0 8px 24px rgba(20,24,33,.06);
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    --fond: #14171d; --papier: #1b1f27; --encre: #e7e9ee; --doux: #a3aab8; --trait: #2c323d;
    --accent: #8aa8ff; --accent-doux: #1f2a45; --vert: #6fd3a0; --vert-doux: #17302a;
    --ambre: #f0c060; --ambre-doux: #33290f; --violet: #c3a6ff; --violet-doux: #2a2140;
    --ombre: 0 1px 2px rgba(0,0,0,.3), 0 8px 24px rgba(0,0,0,.25);
  }}
}}
:root[data-theme="dark"] {{
  --fond: #14171d; --papier: #1b1f27; --encre: #e7e9ee; --doux: #a3aab8; --trait: #2c323d;
  --accent: #8aa8ff; --accent-doux: #1f2a45; --vert: #6fd3a0; --vert-doux: #17302a;
  --ambre: #f0c060; --ambre-doux: #33290f; --violet: #c3a6ff; --violet-doux: #2a2140;
  --ombre: 0 1px 2px rgba(0,0,0,.3), 0 8px 24px rgba(0,0,0,.25);
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--fond); color: var(--encre);
  font: 17px/1.65 system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }}
.page {{ max-width: 860px; margin: 0 auto; padding: 0 16px 64px; }}
header.couverture {{ margin: 32px 0 28px; padding: 40px 40px 32px; border-radius: 18px; color: #fff;
  background: linear-gradient(135deg, #22356f 0%, #2f5bd3 60%, #4f7cf0 100%); box-shadow: var(--ombre); }}
.couverture .surtitre {{ margin: 0 0 12px; font-size: 13px; letter-spacing: .08em; text-transform: uppercase; opacity: .85; }}
.couverture h1 {{ margin: 0 0 10px; font-size: clamp(28px, 5vw, 40px); line-height: 1.15; }}
.couverture .sous-titre {{ margin: 0 0 24px; font-size: 19px; opacity: .92; max-width: 40em; }}
.couverture .sous-titre:empty {{ display: none; }}
.couverture .meta {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 0; padding: 0; list-style: none; font-size: 14px; }}
.couverture .meta li {{ padding: 4px 12px; border-radius: 999px; background: rgba(255,255,255,.16); }}
.couverture .meta .ref code {{ font: 600 13.5px/1 ui-monospace, "Cascadia Mono", Consolas, monospace; user-select: all; }}
.alerte {{ margin: 16px 0 0; padding: 8px 12px; border-radius: 8px; background: rgba(0,0,0,.25); font-size: 14px; }}
nav.sommaire {{ margin: 0 0 32px; padding: 20px 24px; background: var(--papier); border: 1px solid var(--trait); border-radius: 14px; }}
nav.sommaire p {{ margin: 0 0 8px; font-size: 13px; letter-spacing: .06em; text-transform: uppercase; color: var(--doux); }}
nav.sommaire ol {{ margin: 0; padding-left: 20px; columns: 2; column-gap: 32px; }}
nav.sommaire li {{ break-inside: avoid; }}
nav.sommaire a {{ color: var(--encre); text-decoration: none; }}
nav.sommaire a:hover {{ color: var(--accent); text-decoration: underline; }}
main {{ background: var(--papier); border: 1px solid var(--trait); border-radius: 18px; padding: 8px 40px 32px; box-shadow: var(--ombre); }}
h2 {{ margin: 40px 0 12px; padding-top: 24px; border-top: 1px solid var(--trait); font-size: 26px; line-height: 1.25; }}
main > h2:first-child {{ border-top: 0; padding-top: 16px; margin-top: 16px; }}
h3 {{ margin: 28px 0 8px; font-size: 20px; line-height: 1.3; }}
p {{ margin: 0 0 14px; }}
ul, ol {{ margin: 0 0 16px; padding-left: 24px; }}
li {{ margin: 4px 0; }}
strong {{ font-weight: 650; }}
a {{ color: var(--accent); }}
.qui, .pied {{ color: var(--doux); }}
.pied {{ font-size: 15px; }}
.non-renseigne {{ color: var(--ambre); }}
figure {{ margin: 22px 0 26px; break-inside: avoid; }}
figure img {{ display: block; width: 100%; height: auto; border-radius: 10px; border: 1px solid var(--trait);
  box-shadow: var(--ombre); background: #fff; }}
figcaption {{ margin-top: 10px; font-size: 14.5px; color: var(--doux); }}
figcaption .num {{ font-weight: 650; color: var(--encre); margin-right: 6px; }}
.encart {{ margin: 18px 0 22px; padding: 14px 18px; border-radius: 12px; border-left: 4px solid; break-inside: avoid; }}
.encart p {{ margin: 0; }}
.encart .etiq {{ margin-bottom: 4px; font-size: 12.5px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; }}
.encart.info {{ background: var(--accent-doux); border-color: var(--accent); }} .encart.info .etiq {{ color: var(--accent); }}
.encart.astuce {{ background: var(--vert-doux); border-color: var(--vert); }} .encart.astuce .etiq {{ color: var(--vert); }}
.encart.attention {{ background: var(--ambre-doux); border-color: var(--ambre); }} .encart.attention .etiq {{ color: var(--ambre); }}
.encart.nouveau {{ background: var(--violet-doux); border-color: var(--violet); }} .encart.nouveau .etiq {{ color: var(--violet); }}
@media (max-width: 640px) {{
  body {{ font-size: 16px; }}
  header.couverture {{ padding: 28px 22px 24px; border-radius: 14px; }}
  main {{ padding: 4px 18px 24px; border-radius: 14px; }}
  nav.sommaire ol {{ columns: 1; }}
  h2 {{ font-size: 22px; }}
}}
@page {{ size: A4; margin: 16mm 14mm; }}
@media print {{
  :root {{ --fond: #fff; --papier: #fff; --ombre: none; }}
  body {{ font-size: 11.5pt; background: #fff; }}
  .page {{ max-width: none; padding: 0; }}
  header.couverture, .encart {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  header.couverture {{ margin-top: 0; }}
  main {{ border: 0; box-shadow: none; padding: 0; }}
  h2 {{ break-before: page; border-top: 0; padding-top: 0; }}
  main > h2:first-child {{ break-before: auto; }}
  h2, h3 {{ break-after: avoid; }}
}}
</style>
</head>
<body>
<div class="page">
  <header class="couverture">
    <p class="surtitre">Note de livraison</p>
    <h1>{titre}</h1>
    <p class="sous-titre">{sous_titre}</p>
    <ul class="meta">{meta}</ul>{public}
  </header>
  <nav class="sommaire" aria-label="Sommaire"><p>Sommaire</p><ol>{sommaire}</ol></nav>
  <main>{corps}</main>
</div>
</body>
</html>
"""


# --- Le motif des pages techniques --------------------------------------------------------------------------------
# Suivi, REX et compte rendu d'étude n'avaient ni la même palette, ni les mêmes polices, ni le même ordre ; le REX n'avait
# même pas de page, l'orchestrateur l'improvisait depuis rex.md, en un tableau de sept colonnes. Un seul motif depuis le
# 11/12/2026, sombre et doré : celui du compte rendu d'étude ETU-011-1, que l'humain a préféré à toute version claire.
# Toujours dans cet ordre : bande de référence, alerte s'il y a lieu, en-tête, bandeau de chiffres, sommaire, sections
# numérotées, pied. Des cartes pour ce qui se discute (O1, P1…), des tableaux pour ce qui se compte. La note de
# livraison, écrite pour le métier, garde sa propre forme.

POLICES_TECH = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
                '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@500;700;800'
                '&amp;family=Source+Sans+3:wght@400;600&amp;family=JetBrains+Mono:wght@500;600&amp;display=swap">')

# Sombre seulement : une version claire a été montrée, et refusée. Les couleurs d'état sont adoucies pour ce fond.
STYLE_TECH = """:root {
  --bg: #12161d; --surface: #1a1f28; --fg: #e6e9ef; --muted: #9aa4b4; --rule: #2c3340; --rule-fort: #3a4252;
  --accent: #e0a050; --accent-clair: #f0bd78; --accent-soft: #2a2418;
  --ok: #8cc9a0; --ok-bg: #1d3226; --run: #e0a050; --run-bg: #3a2c18; --hot: #f0a090; --hot-bg: #3a211c;
  --todo: #aab6c0; --todo-bg: #262e33;
  --display: "Archivo", "Helvetica Neue", Arial, sans-serif;
  --body: "Source Sans 3", "Segoe UI", Roboto, sans-serif;
  --mono: "JetBrains Mono", ui-monospace, Menlo, Consolas, monospace;
  color-scheme: dark;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font-family: var(--body); font-size: 15.5px; line-height: 1.55; }
a { color: var(--accent); } a:hover { color: var(--accent-clair); }
.page { max-width: 1180px; margin: 0 auto; padding-block: 28px 56px; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); display: grid; gap: 28px; }
.page > * { min-width: 0; }
.bande, .fraicheur { display: flex; flex-wrap: wrap; gap: 8px 18px; align-items: center; background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; padding: 10px 14px; font-family: var(--mono); font-size: 13px; }
.bande b, .fraicheur b { font-weight: 600; }
.fraicheur .note { margin: 0; }
.fraicheur.vieille { border-color: var(--run); }
.bande.attend, .fraicheur.attend { background: var(--hot-bg); border-color: var(--hot); color: var(--hot); }
.bande.question { background: var(--run-bg); border-color: var(--run); color: var(--accent-clair); }
.bande.attend a, .bande.question a { color: inherit; }
.freres { margin-left: auto; color: var(--muted); }
.ref { font: 600 13px/1 var(--mono); background: var(--fg); color: var(--bg); padding: 6px 10px; border-radius: 4px; user-select: all; white-space: nowrap; }
.id { font: 600 12.5px/1 var(--mono); background: var(--fg); color: var(--bg); padding: 5px 8px; border-radius: 4px; white-space: nowrap; }
.tk { font: 600 12px/1 var(--mono); border: 1px solid var(--rule-fort); color: var(--fg); padding: 4px 7px; border-radius: 4px; text-decoration: none; white-space: nowrap; }
header { display: grid; gap: 10px; border-bottom: 3px solid var(--accent); padding-bottom: 20px; }
.eyebrow { font-family: var(--mono); font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--accent); }
h1 { font-family: var(--display); font-weight: 800; font-size: clamp(24px, 4vw, 38px); line-height: 1.15; margin: 0; text-wrap: balance; overflow-wrap: anywhere; }
h2 { font-family: var(--display); font-weight: 700; font-size: 22px; line-height: 1.2; margin: 0 0 12px; }
h2 .no { font-family: var(--mono); font-size: 14px; font-weight: 600; color: var(--accent); margin-right: 10px; }
h3 { font-family: var(--display); font-weight: 700; font-size: 16px; line-height: 1.35; margin: 0 0 10px; }
.chapeau { margin: 0; max-width: 78ch; font-size: 16.5px; color: var(--muted); }
.meta { color: var(--muted); font-size: 13.5px; max-width: 80ch; margin: 0; overflow-wrap: anywhere; }
.meta b { color: var(--fg); font-weight: 600; }
.cadrage { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 4px 16px; margin: 0; max-width: 110ch; font-size: 14.5px; }
.cadrage dt, .lignes dt, .lbl { font-size: 11.5px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); padding-top: 3px; }
.cadrage dd, .lignes dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
.bandeau { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; }
.kpi { background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; padding: 12px 14px; display: grid; gap: 2px; align-content: start; }
.kpi > b { font-family: var(--display); font-weight: 800; font-size: 28px; line-height: 1.2; font-variant-numeric: tabular-nums; }
.kpi > b.ok { color: var(--ok); } .kpi > b.run { color: var(--run); } .kpi > b.hot { color: var(--hot); }
.kpi span { color: var(--muted); font-size: 12px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; }
.kpi small { color: var(--muted); font-size: 12px; }
.sommaire { display: flex; flex-wrap: wrap; gap: 6px 20px; font-family: var(--mono); font-size: 13px; border-top: 1px solid var(--rule); border-bottom: 1px solid var(--rule); padding: 10px 0; }
section { min-width: 0; }
section > .meta { margin-top: 8px; }
.cadre { background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; padding: 16px; overflow-x: auto; -webkit-overflow-scrolling: touch; }
table { border-collapse: collapse; width: 100%; min-width: 860px; font-size: 14px; }
table.serre { min-width: 640px; }
th, td { text-align: left; vertical-align: top; padding: 9px 10px; border-bottom: 1px solid var(--rule); }
thead th { font-size: 11.5px; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); font-weight: 600; white-space: nowrap; }
tbody tr:last-child td { border-bottom: 0; }
tr.total td { font-weight: 600; }
.mono { font-family: var(--mono); font-size: 12.5px; }
.num { font-family: var(--mono); font-size: 12.5px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.duree.ok { color: var(--ok); } .duree.hot { color: var(--hot); }
.note { color: var(--muted); font-size: 12.5px; margin-top: 2px; }
td details { margin-top: 4px; font-size: 12.5px; color: var(--muted); }
details summary { cursor: pointer; }
td details ul { margin: 4px 0 0; padding-left: 18px; }
.pill { display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 12px; font-weight: 600; white-space: nowrap; }
.pill.ok { color: var(--ok); background: var(--ok-bg); } .pill.run { color: var(--run); background: var(--run-bg); }
.pill.hot { color: var(--hot); background: var(--hot-bg); } .pill.todo, .pill.off { color: var(--todo); background: var(--todo-bg); }
.cartes { display: grid; gap: 12px; }
.carte { background: var(--surface); border: 1px solid var(--rule); border-radius: 8px; padding: 16px 18px; display: grid; gap: 10px; min-width: 0; }
.carte-tete { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.carte-tete h3 { flex: 1 1 320px; margin: 0; font-size: 17px; }
.lignes { display: grid; grid-template-columns: 150px minmax(0, 1fr); gap: 6px 16px; margin: 0; font-size: 14.5px; }
.lignes .fort { font-weight: 600; } .lignes .attendu { color: var(--accent-clair); font-weight: 600; } .lignes .regle { color: var(--ok); }
.lignes .preuve { font-family: var(--mono); font-size: 12.5px; color: var(--muted); }
.tickets { display: flex; flex-wrap: wrap; gap: 6px; }
.replis { background: var(--surface); border: 1px dashed var(--rule-fort); border-radius: 8px; padding: 12px 18px; }
.replis > summary { color: var(--accent); font-size: 14px; }
.replis[open] > summary { margin-bottom: 12px; }
.colonnes { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(280px, 100%), 1fr)); gap: 16px; }
.colonnes ul, .bloc ul { margin: 0; padding-left: 18px; display: grid; gap: 6px; font-size: 14px; }
.colonnes li, .bloc li { min-width: 0; overflow-wrap: anywhere; }
.bloc { background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; padding: 16px; min-width: 0; display: grid; gap: 8px; align-content: start; }
.bloc h3 { margin: 0; }
.bloc.alerte { border-color: var(--hot); }
.bloc details summary { color: var(--accent); font-size: 13.5px; }
.bloc details ul { margin-top: 6px; }
.ecrans { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(300px, 100%), 1fr)); gap: 12px; }
.ecrans figure { margin: 0; display: grid; gap: 6px; }
.ecrans img { width: 100%; height: auto; border: 1px solid var(--rule); border-radius: 6px; background: var(--surface); }
.ecrans figcaption { font-size: 13.5px; color: var(--muted); }
.pied { display: flex; flex-wrap: wrap; gap: 6px 18px; align-items: center; border-top: 1px solid var(--rule); padding-top: 14px; font-family: var(--mono); font-size: 12.5px; color: var(--muted); }
.pill.roi4 { color: #0f2417; background: #6fcf8f; } .pill.roi3 { color: #a8e0b8; background: #1d3226; }
.pill.roi2 { color: var(--run); background: var(--run-bg); } .pill.roi1 { color: var(--hot); background: var(--hot-bg); }
.pill.barre { text-decoration: line-through; }
.actions { display: grid; gap: 10px; }
.action { --roi: var(--todo); background: var(--surface); border: 1px solid var(--rule); border-left: 5px solid var(--roi); border-radius: 8px; padding: 14px 18px; display: grid; grid-template-columns: 92px minmax(0, 1fr) minmax(260px, 340px); gap: 8px 18px; align-items: start; min-width: 0; }
.action.roi4 { --roi: #6fcf8f; } .action.roi3 { --roi: #a8e0b8; } .action.roi2 { --roi: var(--run); } .action.roi1 { --roi: var(--hot); }
.action-id { display: grid; gap: 4px; }
.action-id b { font: 800 26px/1 var(--display); color: var(--roi); }
.action-id a { font: 12.5px var(--mono); }
.action-corps { display: grid; gap: 8px; min-width: 0; }
.action-corps p { margin: 0; font-weight: 600; overflow-wrap: anywhere; }
.action-mesure { display: grid; gap: 6px; }
.jauge { display: flex; gap: 3px; align-items: center; }
.jauge i { width: 22px; height: 8px; border-radius: 2px; background: var(--rule-fort); }
.jauge i.on { background: var(--roi); }
.jauge b { margin-left: 8px; font-size: 12.5px; color: var(--roi); }
.barre { display: grid; grid-template-columns: 48px minmax(0, 1fr) 58px; gap: 2px 8px; align-items: center; font-size: 12.5px; }
.barre .lbl { padding-top: 0; }
.barre .piste { height: 8px; background: var(--bg); border-radius: 4px; overflow: hidden; }
.barre .piste i { display: block; height: 100%; border-radius: 4px; }
.barre.gain .piste i { background: var(--ok); } .barre.effort .piste i { background: #7fa8e8; }
.barre .num { text-align: right; }
.barre small { grid-column: 2 / 4; color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }
.indicateurs { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.indicateur { --note: var(--todo); background: var(--surface); border: 1px solid var(--rule); border-left: 5px solid var(--note); border-radius: 8px; padding: 14px 16px; display: grid; gap: 6px; align-content: start; min-width: 0; }
.indicateur.note5 { --note: #6fcf8f; } .indicateur.note4 { --note: #a8e0b8; } .indicateur.note3 { --note: #e8d36a; }
.indicateur.note2 { --note: var(--run); } .indicateur.note1 { --note: var(--hot); }
.etoiles { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; }
.etoiles span { color: var(--note); font-size: 22px; letter-spacing: 2px; line-height: 1; }
.etoiles b { font: 700 15px/1 var(--mono); color: var(--note); }
.indicateur.note0 .etoiles b { color: var(--muted); font-weight: 600; }
.indicateur .valeur { margin: 0; font-weight: 600; overflow-wrap: anywhere; }
.indicateur .meta, .indicateur .note { margin: 0; overflow-wrap: anywhere; }
.indicateur details { font-size: 12.5px; color: var(--muted); }
.indicateur details p { margin: 6px 0 0; }
@media (max-width: 820px) { .indicateurs { grid-template-columns: 1fr; } .action { grid-template-columns: 1fr; } .action-id { grid-auto-flow: column; justify-content: start; align-items: baseline; gap: 10px; } }
@media (max-width: 640px) { .lignes, .cadrage { grid-template-columns: 1fr; } .freres { margin-left: 0; } }
"""


def compte(n, mot, mots=None):
    """« 1 action », « 2 actions » : un « (s) » se lit comme un formulaire, pas comme une page."""
    return f"{n} {mot if n == 1 else mots or mot + 's'}"


def kpi(libelle, valeur, detail="", ton=""):
    """Une case du bandeau de chiffres ; les textes arrivent échappés."""
    classe = f' class="{ton}"' if ton else ""
    return f'<div class="kpi"><span>{libelle}</span><b{classe}>{valeur}</b>' + (f"<small>{detail}</small>" if detail else "") + "</div>"


def pilule(texte, ton="todo"):
    return f'<span class="pill {ton}">{h(texte)}</span>' if texte else ""


def sections_numerotees(entrees):
    """[(ancre, titre, corps)] → (sommaire, sections). Une section sans corps n'existe pas, et ne laisse pas de trou dans
    la numérotation : « 03 » désigne la même chose dans le sommaire et dans la page."""
    presentes = [e for e in entrees if e[2]]
    sommaire = "".join(f'<a href="#{a}">{i:02d} {t}</a>' for i, (a, t, _) in enumerate(presentes, 1))
    corps = "".join(f'<section id="{a}"><h2><span class="no">{i:02d}</span>{t}</h2>{c}</section>'
                    for i, (a, t, c) in enumerate(presentes, 1))
    return f'<nav class="sommaire" aria-label="Sommaire">{sommaire}</nav>', corps


def url_publiee(valeur):
    """Une adresse de publication tenue au registre, ou None : rien d'autre qu'un lien https ne devient un lien."""
    return valeur.strip() if isinstance(valeur, str) and valeur.strip().startswith("https://") else None


def freres(liens):
    """Les autres livrables, cités par leur référence ; un lien quand le registre connaît leur adresse."""
    cites = [f'<a href="{h(url)}">{h(ref)}</a>' if url else f"<b>{h(ref)}</b>" for ref, url in liens]
    return f'<span class="freres">Voir aussi {" · ".join(cites)}</span>' if cites else ""


def carte(ident, titre, pilules, lignes):
    """Un point qui se discute : son identifiant, son titre, ses pastilles, puis une ligne par rubrique renseignée.
    `lignes` : (rubrique, contenu déjà échappé, classe) ; une rubrique vide n'apparaît pas."""
    rubriques = "".join(f"<dt>{r}</dt><dd" + (f' class="{c}"' if c else "") + f">{v}</dd>" for r, v, c in lignes if v)
    return (f'<article class="carte" id="{h(ident)}"><div class="carte-tete"><span class="id">{h(ident)}</span><h3>{titre}</h3>'
            + "".join(p for p in pilules if p) + "</div>" + (f'<dl class="lignes">{rubriques}</dl>' if rubriques else "") + "</article>")


def pied(ref, *mentions):
    return f'<footer class="pied"><span class="ref">{h(ref)}</span>' + "".join(f"<span>{m}</span>" for m in mentions if m) + "</footer>"


def page_tech(titre, corps, script=""):
    return ('<!doctype html>\n<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'
            f"<title>{titre}</title>\n{POLICES_TECH}\n<style>\n{STYLE_TECH}</style></head><body>\n"
            f'<div class="page">\n{corps}\n</div>\n{script}</body></html>\n')


# --- La page de suivi ---------------------------------------------------------------------------------------------
# Ce que l'humain a validé au fil des chantiers, figé ici pour qu'aucun chantier ne le refasse, et donc ne le perde.
# Chaque cluster réécrivait sa page à chaque changement d'outil, et un réglage obtenu un soir disparaissait le
# chantier suivant (épic 210 de KoA). Les tests de cette forme sont dans tests/test_livrables.py.
# - La durée réelle seule, en couleur : verte si elle tient dans le prévu, rouge sinon. Jamais d'écart écrit en mots :
#   « 24 min prévu et 36 min d'avance » ne se lit pas, et « 1 h 18 de plus que prévu » non plus.
# - Le coût par mission, toujours : il avait disparu avec un changement d'outil.
# - Un bandeau d'avancement, et le Gantt du plan entier, missions à venir comprises.
# - L'heure de l'état : la page ne bouge qu'à l'actualisation, et un état figé ne doit pas se lire à jour.

# état de la vue → (libellé, pastille, case du bandeau)
CATEGORIES = {
    "acceptée": ("Faite", "ok", "fait"),
    "en cours": ("En cours", "run", "en_cours"),
    "en revue": ("En revue", "run", "en_cours"),
    "en reprise": ("En reprise", "run", "en_cours"),
    "prévue": ("À venir", "todo", "a_venir"),
    "abandonnée": ("Abandonnée", "off", "off"),
    "reportée": ("Reportée", "off", "off"),
}
ANCRE_SANS_JOURNAL = datetime.datetime(2000, 1, 1, 9, 0)


def h(valeur):
    if valeur is None or valeur == "" or valeur == []:
        return ""
    if isinstance(valeur, list):
        valeur = ", ".join(str(v) for v in valeur)
    return html.escape(str(valeur), quote=True)


def minutes_entre(debut, fin):
    return int((fin - debut).total_seconds() // 60)


def colore(minutes, prevue):
    """La durée mesurée, en couleur face au prévu, et rien d'autre."""
    if minutes is None:
        return "—"
    if prevue is None:
        return duree_minutes(minutes)
    return f'<b class="duree {"ok" if minutes <= prevue else "hot"}">{duree_minutes(minutes)}</b>'


def titres_vagues(data):
    vagues = data.get("waves")
    if isinstance(vagues, dict):
        return {str(k): str(v) for k, v in vagues.items()}
    if isinstance(vagues, list):
        return {str(v.get("id")): str(v.get("title")) for v in vagues if isinstance(v, dict) and v.get("title")}
    return {}


def missions_suivies(missions, suivi, journal, borne, clos=False):
    rangs = []
    for m in missions:
        s = suivi[m["id"]]
        e = etat(m, s, journal)
        lib, cls, cat = CATEGORIES.get(e, (e, "todo", "a_venir"))
        if s["bloquee"] and cat in ("en_cours", "a_venir"):
            lib, cls, cat = f"{lib} · blocage", "hot", "bloque"
        # Chantier clos, plus rien n'est en cours ni à venir : ce qui n'a pas été accepté est dit tel quel, hors de
        # l'avancement, et jamais en rouge. Le Gantt de c27, clos, montrait encore cinq barres rouges « en cours ».
        if clos and cat in ("en_cours", "a_venir", "bloque"):
            lib, cls, cat = ("Non conclue", "off", "off") if s["debut"] else ("Non lancée", "off", "off")
        reel = minutes_entre(s["debut"], s["fin"]) if s["debut"] and s["fin"] else None
        # Une mission en cours se mesure jusqu'au dernier fait reçu, jamais jusqu'à l'heure de génération.
        ecoule = minutes_entre(s["debut"], borne) if s["debut"] and not s["fin"] and borne and cat != "off" else None
        rangs.append({"m": m, "s": s, "lib": lib, "cls": cls, "cat": cat, "prevu": prevu(m), "attendue": duree_attendue(m, s),
                      "reel": reel, "ecoule": ecoule})
    return rangs


# Le Gantt de la page est dessiné ici, plus par Mermaid (chantier c32) : Mermaid pose le libellé d'une barre trop courte
# hors d'elle, à gauche quand la droite manque, par-dessus les titres de section — et une attente de l'humain vieille de
# dix jours, venue d'un chantier précédent, étirait l'axe au point que toutes les barres l'étaient. Ici, les libellés
# vivent dans leur colonne, coupés par le navigateur à la largeur qu'il a, entiers au survol, et l'axe tient au chantier.
UNE_MINUTE = datetime.timedelta(minutes=1)
PAS_DE_GRADUATION = (5, 10, 15, 30, 60, 120, 180, 240, 360, 720, 1440, 2880, 10080)
LEGENDE_GANTT = (("fait", "Faite"), ("run", "En cours"), ("hot", "Dépassée ou bloquée"), ("todo", "À venir"),
                 ("off", "Abandonnée ou non conclue"), ("attente", "Attente de l’humain"))


def barres_du_plan(rangs, vagues, borne, clos):
    """Chaque mission tracée, datée : ce qui est parti à ses heures, ce qui reste derrière ses dépendances, à sa durée
    prévue, ou au dernier fait — jamais à l'heure de génération : mêmes entrées, mêmes octets."""
    ancre = borne or ANCRE_SANS_JOURNAL
    # Chantier clos, une mission jamais partie n'a pas de place sur le plan : elle se lirait comme à faire. Le tableau
    # des missions la garde, « Non lancée ». Ce qui en dépendait ne s'y accroche plus.
    tracees = {r["m"]["id"]: r for r in rangs if not (clos and not r["s"]["debut"] and r["cat"] == "off")}
    places = {}

    def placer(ident, pile=()):
        if ident in places:
            return places[ident]
        r = tracees[ident]
        m, s = r["m"], r["s"]
        duree_prevue = datetime.timedelta(minutes=r["prevu"] or PREVU_PAR_DEFAUT)
        reste = None
        # Le premier signe d'une mission partie sans que la table le dise : son RÉSULTAT, ou sa REVUE.
        signes = ([s["dernier_resultat"]["quand"]] if s["dernier_resultat"] else []) + [x["quand"] for x in s["revues"]]
        if s["debut"] and s["fin"]:
            debut, fin = s["debut"], max(s["fin"], s["debut"] + UNE_MINUTE)
        elif s["fin"] or (signes and not s["debut"]):
            # Sa fin est écrite, pas son départ : la barre finit où elle a fini, jamais à une durée prévue. Le c44 dessinait
            # son train de livraison onze minutes trop long, et l'infobulle le disait « Faite · pas partie ».
            fin = s["fin"] or max(borne, min(signes))
            avant = [placer(d, pile + (ident,))["fin"] for d in m.get("depends_on") or [] if d in tracees and d not in pile + (ident,)]
            debut = min(max(avant, default=min(signes + [fin])), min(signes + [fin]), fin - UNE_MINUTE)
        elif s["debut"] and r["cat"] == "off":
            # Non conclue : de son départ à son dernier signe de vie, sans la prolonger jusqu'à une fin prévue.
            dernier = max([s["debut"]] + [x["quand"] for x in s["revues"]]
                          + ([s["dernier_resultat"]["quand"]] if s["dernier_resultat"] else []))
            debut, fin = s["debut"], max(dernier, s["debut"] + UNE_MINUTE)
        elif s["debut"]:
            # En cours : pleine jusqu'au dernier fait, en pointillé jusqu'à la fin prévue si elle est plus loin.
            debut, fin = s["debut"], max(borne or s["debut"], s["debut"] + UNE_MINUTE)
            if s["debut"] + duree_prevue > fin:
                reste = s["debut"] + duree_prevue
        else:
            # Une dépendance circulaire ne se suit pas : la mission part au dernier fait plutôt que de boucler.
            avant = [placer(d, pile + (ident,)) for d in m.get("depends_on") or [] if d in tracees and d not in pile + (ident,)]
            # Jamais avant le dernier fait reçu : ce qui n'est pas parti ne peut pas être commencé dans le passé.
            debut = max([b["reste"] or b["fin"] for b in avant] + [ancre])
            fin = debut + duree_prevue
        depasse = r["ecoule"] is not None and r["attendue"] is not None and r["ecoule"] > r["attendue"]
        # « off » à part : une mission abandonnée ou non conclue ne se peint ni faite, ni en cours.
        classe = {"fait": "fait", "off": "off", "bloque": "hot", "a_venir": "todo"}.get(
            r["cat"], "hot" if depasse else "run")
        places[ident] = {"id": ident, "titre": str(m.get("result") or ""), "classe": classe, "lib": r["lib"],
                         "debut": debut, "fin": fin, "reste": reste, "depart": bool(s["debut"]),
                         "muette": not s["debut"] and bool(s["fin"] or signes),
                         "apres": [d for d in m.get("depends_on") or [] if d in tracees],
                         "section": vagues.get(str(m.get("wave"))) or f"Vague {m.get('wave')}", "ordre": ordre_vague(m)}
        return places[ident]

    for ident in tracees:
        placer(ident)
    return sorted(places.values(), key=lambda b: b["ordre"])


def graduations(debut, fin, absolu):
    """Un pas rond qui donne au plus huit graduations, et l'axe calé sur lui : la marge vient de l'arrondi."""
    etendue = max(minutes_entre(debut, fin), 30)
    pas = next((p for p in PAS_DE_GRADUATION if etendue / p <= 8), PAS_DE_GRADUATION[-1])
    origine = datetime.datetime(2000, 1, 1)
    depuis = minutes_entre(origine, debut)
    debut_axe = origine + datetime.timedelta(minutes=depuis - depuis % pas)
    fin_axe = debut_axe + datetime.timedelta(minutes=pas * -(-minutes_entre(debut_axe, fin) // pas))
    if fin_axe <= debut_axe:
        fin_axe = debut_axe + datetime.timedelta(minutes=pas)
    marques, t, jour = [], debut_axe, None
    while t <= fin_axe:
        if not absolu:
            texte = "+" + duree_minutes(minutes_entre(debut_axe, t)) if t > debut_axe else "départ"
        elif pas >= 1440:
            texte = f"{t:%d/%m}"
        else:
            # La date ne se répète pas : elle ne s'écrit qu'au changement de jour.
            texte = f"{t:%d/%m %H:%M}" if t.date() != jour else f"{t:%H:%M}"
            jour = t.date()
        marques.append((t, texte))
        t += datetime.timedelta(minutes=pas)
    return debut_axe, fin_axe, marques


def gantt_suivi(rangs, vagues, borne, attentes=(), clos=False, anciennes=()):
    barres = barres_du_plan(rangs, vagues, borne, clos)
    if not barres:
        return '<p class="meta">Aucune mission au plan : pas de Gantt.</p>'
    premier_depart = min((b["debut"] for b in barres if b["depart"]), default=None)
    # Une attente du chantier commencée avant son cadrage ne tire pas l'axe plus loin que lui.
    seuil = (premier_depart or borne or min(b["debut"] for b in barres)) - CADRAGE
    retenues = [dict(a, i=i, debut_trace=max(a["debut"], seuil),
                     fin_trace=max(a["fin"] or borne or a["debut"], a["debut"] + UNE_MINUTE)) for i, a in enumerate(attentes, 1)]
    instants = ([b["debut"] for b in barres] + [b["reste"] or b["fin"] for b in barres]
                + [a["debut_trace"] for a in retenues] + [a["fin_trace"] for a in retenues] + ([borne] if borne else []))
    debut_axe, fin_axe, marques = graduations(min(instants), max(instants), absolu=borne is not None)
    total = (fin_axe - debut_axe).total_seconds()

    def x(t):
        return f"{100 * (t - debut_axe).total_seconds() / total:.2f}%"

    def large(debut, fin):
        return f"{100 * (fin - debut).total_seconds() / total:.2f}%"

    def quand(t):
        return heure(t) if borne else "+" + duree_minutes(minutes_entre(debut_axe, t))

    def ligne(ident, nom, titre, classe, debut, fin, infobulle, reste=None):
        barre = f'<i class="g-barre {classe}" style="left:{x(debut)};width:{large(debut, fin)}" title="{h(infobulle)}"></i>'
        if reste:
            barre += f'<i class="g-barre g-reste" style="left:{x(fin)};width:{large(fin, reste)}" title="{h(infobulle)}"></i>'
        return (f'<div class="g-ligne" data-id="{h(ident)}" data-etat="{classe}" data-debut="{debut:%Y-%m-%dT%H:%M}" '
                f'data-fin="{(reste or fin):%Y-%m-%dT%H:%M}"><div class="g-nom" title="{h(titre)}"><b>{h(nom)}</b> '
                f'{h(titre)}</div><div class="g-piste">{barre}</div></div>')

    corps, section = [], object()
    for b in barres:
        if b["section"] != section:
            section = b["section"]
            corps.append(f'<div class="g-section">{h(section)}</div>')
        if b["depart"]:
            periode = f"{quand(b['debut'])} → {quand(b['fin'])}" + (f", prévue jusqu’à {quand(b['reste'])}" if b["reste"] else "")
        elif b["muette"]:
            periode = f"départ non dit à la table → {quand(b['fin'])}"
        else:
            periode = f"pas partie, {duree_minutes(minutes_entre(b['debut'], b['fin']))} prévues" + (
                f", après {', '.join(b['apres'])}" if b["apres"] else "")
        corps.append(ligne(b["id"], b["id"], b["titre"], b["classe"], b["debut"], b["fin"],
                           f"{b['id']} · {b['lib']} · {periode}", b["reste"]))
    if retenues:
        # Une ligne par cause, pas par attente : au c40, vingt-huit lignes d'une barre chacune, dont dix de moins d'une minute,
        # poussaient le reste de la page. Le détail est au bloc des attentes, et au survol.
        corps.append('<div class="g-section">Attente de l’humain</div>')
        for cause, libelle in (("décision", "Décisions"), ("permission", "Permissions")):
            siennes = [a for a in retenues if a["cause"] == cause]
            if not siennes:
                continue
            traits = ""
            for a in siennes:
                nom = f"{a['qui']} · {a['cause']}" + (f" · {a['mission']}" if a["mission"] else "")
                fin = f"{quand(a['fin'])}" if a["fin"] else "en cours"
                infobulle = f"{nom} · {quand(a['debut'])} → {fin} · {duree(a['debut'], a['fin'] or borne)}"
                traits += (f'<i class="g-barre attente" data-id="H{a["i"]}" data-etat="attente" data-debut="{a["debut_trace"]:%Y-%m-%dT%H:%M}" '
                           f'data-fin="{a["fin_trace"]:%Y-%m-%dT%H:%M}" style="left:{x(a["debut_trace"])};'
                           f'width:{large(a["debut_trace"], a["fin_trace"])}" title="{h(infobulle)}"></i>')
            corps.append(f'<div class="g-ligne"><div class="g-nom"><b>{libelle}</b> {compte(len(siennes), "attente")}</div>'
                         f'<div class="g-piste">{traits}</div></div>')

    axe = "".join(f'<span style="left:{x(t)}">{h(texte)}</span>' for t, texte in marques)
    grille = "".join(f'<i style="left:{x(t)}"></i>' for t, _ in marques)
    if borne and not clos:
        grille += f'<i class="g-borne" style="left:{x(borne)}" title="dernier fait reçu : {h(heure(borne))}"></i>'
    legende = "".join(f'<span><i class="g-barre {c}"></i>{lib}</span>' for c, lib in LEGENDE_GANTT)
    if borne and not clos:
        legende += '<span><i class="g-borne"></i>dernier fait reçu</span>'
    note = f'<p class="meta">{h(mot_anciennes(anciennes))}</p>' if anciennes else ""
    return (f'<div class="cadre"><div class="gantt"><div class="g-ligne g-tete"><div></div><div class="g-axe">{axe}</div></div>'
            f'<div class="g-corps"><div class="g-grille" aria-hidden="true">{grille}</div>{"".join(corps)}</div>'
            f'<div class="g-legende">{legende}</div></div></div>{note}')


def couts_suivi(missions, couts):
    if couts is None:
        return '<p class="meta">Pas mesuré : la génération n\'a pas reçu les coûts, relevés par KoA à chaque actualisation.</p>'
    par_mission = couts["Missions"]
    connues = [m["id"] for m in missions]
    par_id = {m["id"]: m for m in missions}
    # Les missions que ce registre ne porte pas tiennent en une ligne : au c33, C31…, ETU-009-1 et H0612-… — un chantier
    # voisin à la même table — remplissaient le tableau d'un chantier qui n'était pas le leur. Leur détail reste à plan.md.
    etrangeres = sorted(i for i in par_mission if i not in connues)
    corps = []
    for libelle, cout, classe in ([(i, par_mission.get(i), "") for i in connues] +
                                  ([("hors du plan", cumul([par_mission[i] for i in etrangeres]), "")] if etrangeres else []) +
                                  [("hors mission", couts.get("HorsMission") or {}, ' class="total"'),
                                   ("total", couts.get("Total") or {}, ' class="total"')]):
        cellules = ([valeurs(cout, "Modeles"), valeurs(cout, "Efforts"), str(cout.get("Tours", 0)), jetons(cout.get("CacheLu", 0)),
                     jetons(cout.get("CacheCree", 0)), jetons(cout.get("Sortie", 0))] if cout is not None else ["—"] * 6)
        cellules.append(cellule_vise(par_id[libelle], cout) if libelle in par_id else "")
        corps.append(f'<tr{classe}><td class="mono">{h(libelle)}</td>' + "".join(f'<td class="num">{h(c)}</td>' for c in cellules) + "</tr>")
    note = ("Les totaux sont exacts. L'attribution est approchée : un tour compte pour la mission du dernier message que son "
            "agent a envoyé ou reçu. « hors mission » : prise de poste, coordination, finalisation et clôture. « Visé » : le modèle "
            "et l'effort que le plan choisissait ; « écart » quand la mission a tourné à un autre niveau.")
    if etrangeres:
        note += (f" « hors du plan » : {h(', '.join(etrangeres))}, des missions que ce registre ne porte pas — le cadrage, "
                 "l'audit de départ, ou un autre chantier à la même table ; le détail est à plan.md.")
    if couts.get("NonMesures"):
        note += f" Transcript non lu, ces chiffres sont donc des minimums : {h(couts['NonMesures'])}."
    return ('<div class="cadre"><table class="serre"><thead><tr><th>Mission</th><th>Modèle</th><th>Effort</th><th>Tours</th>'
            '<th>Lus en cache</th><th>Créés en cache</th><th>Sortie</th><th>Visé</th></tr></thead><tbody>' + "".join(corps) +
            f'</tbody></table></div><p class="meta">{note}</p>')


def cumul(couts):
    """Plusieurs portées de coût en une : les sommes, et les modèles et efforts rencontrés."""
    somme = {cle: sum(c.get(cle, 0) or 0 for c in couts) for cle in ("Tours", "CacheLu", "CacheCree", "Sortie")}
    return dict(somme, Modeles=sorted({str(m) for c in couts for m in c.get("Modeles") or []}),
                Efforts=sorted({str(e) for c in couts for e in c.get("Efforts") or []}))


def freres_du_chantier(data, sauf):
    """Les autres livrables du chantier : le suivi toujours, le REX une fois clos, la note s'il livre."""
    nom = data["name"]
    liens = [(nom, url_publiee(data.get("suivi_url")), "suivi"),
             (reference("rex", nom), url_publiee(data.get("rex_url")), "rex") if data.get("closed") else None,
             (reference("livraison", nom), url_publiee(data.get("livraison_url")), "livraison") if data.get("delivery") else None]
    return freres([(ref, url) for ref, url, cle in filter(None, liens) if cle != sauf])


def indicateur_fraicheur(borne, journal, premier_depart, tete="", fin=""):
    """Tout en haut : de quand date ce que la page montre, et depuis combien de temps — demandé le 08/11/2026.

    L'heure est celle du dernier fait reçu de la Cantina, la seule que porte la génération : une heure de génération
    changerait les octets à chaque actualisation. « Il y a … » se calcule donc dans le navigateur ; sans script, l'heure
    seule reste lisible. Au-delà de 30 min, le bandeau change de couleur."""
    if not journal or borne is None:
        return (f'<div class="fraicheur">{tete}<span><b>Mise à jour</b> : pas mesurée, aucun fait de la Cantina reçu</span>'
                f'<span class="note">la page ne bouge qu’à l’actualisation</span>{fin}</div>')
    iso = f"{borne:%Y-%m-%dT%H:%M}"
    depart = (f'<span><b>Chantier parti</b> : {heure(premier_depart)} '
              f'<span data-depuis="{premier_depart:%Y-%m-%dT%H:%M}" data-prefixe="· depuis "></span></span>') if premier_depart else ""
    return (f'<div class="fraicheur" data-maj="{iso}">{tete}<span><b>Mise à jour</b> : {heure(borne)} '
            f'<span data-depuis="{iso}" data-prefixe="· il y a "></span></span>{depart}'
            f'<span class="note">au dernier fait reçu de la Cantina ; la page ne bouge qu’à l’actualisation</span>{fin}</div>')


def puces(items, vide):
    return "".join(f"<li>{x}</li>" for x in items) or f"<li>{vide}</li>"


# Au c33, quarante points de suivi s'empilaient sous les décisions : les premiers se lisent, la suite se déplie.
VISIBLES = 8


def liste_repliee(items, vide):
    if len(items) <= VISIBLES:
        return f"<ul>{puces(items, vide)}</ul>"
    return (f"<ul>{puces(items[:VISIBLES], vide)}</ul><details><summary>Voir les {len(items) - VISIBLES} autres</summary>"
            f"<ul>{puces(items[VISIBLES:], vide)}</ul></details>")


def etat_risque(statut, clos):
    """L'état d'un risque en pastille. Chantier clos, un risque encore « ouvert » se dit tel : resté ouvert à la clôture,
    pas menaçant — au c33, livré, les six risques s'affichaient « ouvert » comme au premier jour."""
    texte = str(statut or "").strip()
    bas = texte.lower()
    if not texte:
        return "—"
    if "ouvert" in bas:
        return pilule("ouvert à la clôture", "todo") if clos else pilule(texte, "run")
    if any(mot in bas for mot in ("survenu", "arrivé", "avéré", "réalisé")):
        return pilule(texte, "hot")
    if any(mot in bas for mot in ("clos", "levé", "écarté", "évité", "maîtrisé", "fermé")):
        return pilule(texte, "ok")
    return pilule(texte, "todo")


def attente_suivi(attentes, borne, journal, premier, anciennes=(), fin=None):
    """Le bandeau et le bloc des attentes de l'humain. Une attente ouverte se dit en tête : c'est l'humain qui lit la page,
    et c'est lui que l'équipe attend."""
    if not journal:
        return "pas mesurée", "", "<li>Pas mesuré.</li>", ""
    fin = fin or borne
    attendu = temps_d_attente(attentes_avant(attentes, fin), fin)
    debut = debut_du_chantier(attentes, premier) if premier else None
    etendue = minutes_entre(debut, fin) if debut and fin else 0
    # Une boîte acceptée dans la minute n'a fait attendre personne : elle se compte, sans prendre une ligne « 0 h 00 ».
    breves = [a for a in attentes if a["fin"] and minutes_entre(a["debut"], a["fin"]) < 1]
    part = f"{round(100 * attendu / etendue)} % du chantier" if etendue else "rien à rapporter"
    items = puces([f"<b>{h(a['qui'])}</b> · {h(a['cause'])}{' · ' + h(a['mission']) if a['mission'] else ''} · "
                   f"{h(heure(a['debut']))} → {h(heure(a['fin'])) if a['fin'] else 'en cours'} · "
                   f"{h(duree(a['debut'], a['fin'] or borne))} <span class=\"mono\">({h(source_attente(a))})</span>"
                   for a in attentes if a not in breves], "Personne n'a attendu l'humain.")
    if breves:
        items += f'<li class="note">Et {compte(len(breves), "attente")} de moins d’une minute.</li>'
    if anciennes:
        items += f'<li class="note">{h(mot_anciennes(anciennes))}</li>'
    ouvertes = [a for a in attentes if not a["fin"]]
    alerte = ""
    if ouvertes:
        qui = ", ".join(f"@{a['qui']} ({a['cause']}, depuis {heure(a['debut'])})" for a in ouvertes)
        alerte = f'<div class="fraicheur attend"><span><b>L’équipe t’attend</b> : {h(qui)}</span></div>'
    return duree_minutes(attendu), part, items, alerte


# --- La page du REX -------------------------------------------------------------------------------------------------
# Le REX n'avait que rex.md : l'orchestrateur en faisait une page à la main, chaque fois différente, autour d'un tableau
# de sept colonnes illisible. Ici, ce qui se fait en premier — les actions — puis chaque observation en carte, citable
# (« REX-<chantier> / O8 »), puis ce qui se mesure.

def chiffres_rex(missions, suivi, faits, borne, couts, attentes, retenues, doublons, liste=()):
    debuts = [s["debut"] for s in suivi.values() if s["debut"]]
    fins = [s["fin"] for s in suivi.values() if s["fin"]]
    cases = [kpi("Observations", len(retenues), compte(len(doublons), "doublon écarté", "doublons écartés") if doublons
                 else compte(len(liste), "action"))]
    if any(a["etat"] for a in liste):
        faites = sum(1 for a in liste if a["etat"] and a["etat"][0] == "ok")
        cases.append(kpi("Actions faites", f"{faites}/{len(liste)}", "", "ok" if faites == len(liste) else ""))
    if faits is None:
        return cases + [kpi("Mesures", "pas mesurées", "aucun fait de la Cantina reçu")]
    apres = attente_apres_lancement(attentes, min(debuts) if debuts else None, borne)
    cases += [
        kpi("Attente après lancement", duree_minutes(apres) if apres is not None else "—", "cible : 0",
            "" if apres is None else "hot" if apres else "ok"),
        kpi("Premier départ → fin", h(duree(min(debuts), max(fins))) if debuts and fins else "—"),
        kpi("Revues refusées", sum(s["refus"] for s in suivi.values()), f"sur {len(missions)} missions"),
        kpi("Blocages", sum(len(s["blocages"]) for s in suivi.values())),
    ]
    total = (couts or {}).get("Total") or {}
    if total.get("Tours"):
        part = round(100 * ((couts.get("HorsMission") or {}).get("Tours", 0)) / total["Tours"])
        cases.append(kpi("Tours hors mission", f"{part} %", f"sur {total['Tours']}"))
    return cases


def attentes_rex(attentes, borne, journal, permissions, anciennes):
    if not journal:
        return '<p class="meta">Pas mesuré : la génération n\'a pas reçu le journal de la Cantina.</p>'
    notes = []
    if permissions is None:
        notes.append("Les demandes de permission du Journal de KoA n'ont pas été reçues : seules comptent celles que la table a dites.")
    if anciennes:
        notes.append(mot_anciennes(anciennes))
    if not attentes:
        return "".join(f'<p class="meta">{h(n)}</p>' for n in ["Aucune : personne n'a attendu l'humain.", *notes])
    lignes = []
    for a in attentes:
        qui, mission, cause, debut, fin, duree_a, source = ligne_attente(a, borne)
        fin = h(fin) if a["fin"] else pilule("en cours", "hot")
        lignes.append(f'<tr><td class="mono">@{h(qui)}</td><td class="mono">{h(mission)}</td><td>{h(cause)}</td>'
                      f'<td class="num">{h(debut)}</td><td class="num">{fin}</td><td class="num">{h(duree_a)}</td>'
                      f'<td class="note">{h(source)}</td></tr>')
    notes.append("Une permission se pose au tour de table, éprouvée à blanc ; une décision prévisible se met au mandat. Chaque "
                  "attente après le lancement appelle une observation.")
    return ('<div class="cadre"><table class="serre"><thead><tr><th>Qui</th><th>Mission</th><th>Cause</th><th>Début</th>'
            '<th>Fin</th><th>Durée</th><th>Source</th></tr></thead><tbody>' + "".join(lignes) + "</tbody></table></div>"
            + "".join(f'<p class="meta">{h(n)}</p>' for n in notes))


TONS_ROI = {"très élevé": "roi4", "élevé": "roi3", "moyen": "roi2", "faible": "roi1"}


def pastille_roi(a):
    """Le ROI en toutes lettres dans sa couleur : jamais la couleur seule (NF2)."""
    return f'<span class="pill {TONS_ROI[a["roi"]]}">ROI {h(libelle_roi(a))}</span>'


def mot_numerotees_html(liste):
    texte = mot_numerotees(liste).strip()
    return f'<p class="meta">{h(texte)}</p>' if texte else ""


def section_actions_roi(liste, ref):
    """Une carte par action (EF5) : l'identifiant dans la couleur du ROI, l'observation d'origine, la jauge à quatre crans
    et deux barres — gain et effort — à la même échelle, pour lire d'un coup d'œil ce qu'elle coûte et ce qu'elle rapporte."""
    echelle = max([a[c] for a in liste for c in ("gain_min", "effort_min") if a[c]] or [0])

    def barre(classe, libelle, minutes, texte):
        largeur = 0 if not echelle or not minutes else max(1, round(100 * minutes / echelle))
        return (f'<div class="barre {classe}"><span class="lbl">{libelle}</span><span class="piste"><i style="width:{largeur}%">'
                f'</i></span><b class="num">{h(minutes_estimees(minutes))}</b>'
                + (f'<small>{h(texte)}</small>' if texte else "") + "</div>")

    def jauge(a):
        n = crans(a["roi"])
        return (f'<div class="jauge" role="img" aria-label="ROI {h(libelle_roi(a))}, {n} cran{"s" if n > 1 else ""} sur 4">'
                + "".join(f'<i class="{"on" if i < n else ""}"></i>' for i in range(4))
                + f'<b>{h(libelle_roi(a))}</b></div>')

    cartes = []
    for a in liste:
        ton = TONS_ROI.get(a["roi"], "roi0")
        etat = f'<span class="pill {a["etat"][0]}">{h(a["etat"][1])}</span>' if a["etat"] else ""
        cartes.append(
            f'<article class="action {ton}" id="{h(a["id"])}"><div class="action-id"><b>{h(a["id"])}</b>'
            f'<a href="#{h(a["obs"])}">issue de {h(a["obs"])}</a></div>'
            f'<div class="action-corps"><p>{h(a["action"])}</p><div class="tickets">{pilule(a["scope"])}{pilule(a["cost"], "run")}'
            f'{etat}</div></div><div class="action-mesure">{jauge(a)}'
            + barre("gain", "Gain", a["gain_min"], a["gain"]) + barre("effort", "Effort", a["effort_min"], a["effort"])
            + "</div></article>")

    etats = ""
    if any(a["etat"] for a in liste):
        faites = sum(1 for a in liste if a["etat"] and a["etat"][0] == "ok")
        en_cours = sum(1 for a in liste if a["etat"] and a["etat"][0] == "run")
        abandonnees = sum(1 for a in liste if a["etat"] and a["etat"][0].startswith("off"))
        a_porter = len(liste) - faites - en_cours - abandonnees
        etats = " " + ", ".join(m for m in (
            compte(faites, "faite", "faites") if faites else "", compte(en_cours, "en cours", "en cours") if en_cours else "",
            compte(abandonnees, "abandonnée", "abandonnées") if abandonnees else "",
            f"{a_porter} à porter" if a_porter else "") if m) + "."
    legende = (f'<p class="meta">Triées par ROI, puis par gain, puis par effort.{etats} ROI : '
               + " ".join(f'<span class="pill {TONS_ROI[r]}">{r}</span>' for r in ROIS)
               + f'. Gain en vert, effort en bleu, à la même échelle — {h(minutes_estimees(echelle) if echelle else "aucune")} '
               f'au plus, en minutes par chantier : <b>des estimations, pas des mesures</b>. Dans une remarque, citez « '
               f'{h(ref)} / {h(liste[0]["id"])} ».</p>')
    return legende + f'<div class="actions">{"".join(cartes)}</div>' + mot_numerotees_html(liste)


def cartes_indicateurs(indicateurs):
    """EF1 : trois cartes sous le titre, avant le bandeau des chiffres. La note s'écrit en étoiles et en « n/5 », la couleur
    ne fait que la répéter (NF2) ; sans mesure, « non mesuré » et des étoiles vides, jamais une note inventée (NF4)."""
    if not indicateurs:
        return ""
    cartes = []
    for k in indicateurs:
        n = k["etoiles"]
        if n is None:
            note = ('<div class="etoiles" role="img" aria-label="non mesuré"><span aria-hidden="true">☆☆☆☆☆</span>'
                    '<b>non mesuré</b></div>')
        else:
            note = (f'<div class="etoiles" role="img" aria-label="{n} sur 5"><span aria-hidden="true">{"★" * n}{"☆" * (5 - n)}</span>'
                    f'<b>{n}/5</b></div>')
        mentions = ([pilule("note posée par l’orchestrateur", "run")] if k["posee"] else []) + (
            [pilule("estimation", "todo")] if k["estimation"] else [])
        calculee = (f'<p class="note">Note calculée : {k["calculee"]}/5.</p>' if k["calculee"] else
                    '<p class="note">Le calcul ne la mesure pas.</p>') if k["posee"] and k["calculee"] != n else ""
        cartes.append(
            f'<article class="indicateur note{n or 0}" id="kpi-{k["cle"]}"><span class="lbl">{h(k["titre"])}</span>{note}'
            + (f'<div class="tickets">{"".join(mentions)}</div>' if mentions else "")
            + f'<p class="valeur">{h(k["valeur"])}</p><p class="meta">{h(k["detail"])}</p>{calculee}'
            f'<details><summary>Barème</summary><p class="note">{h(k["bareme"])}</p></details></article>')
    return f'<div class="indicateurs">{"".join(cartes)}</div>'


def page_rex(data, missions, suivi, faits, borne, couts, attentes, permissions, anciennes, indicateurs=()):
    nom = data["name"]
    ref = reference("rex", nom)
    fin = fin_du_chantier(data, suivi, borne)
    retenues = [o for o in data["observations"] if not o.get("duplicate_of")]
    doublons = [o for o in data["observations"] if o.get("duplicate_of")]
    liste = actions_du_rex(retenues)
    par_source = {id(a["source"]): a for a in liste}
    if any(a["roi"] for a in liste):
        actions = section_actions_roi(liste, ref)
    else:
        # Rien d'estimé : le tableau d'avant, qui suffit à un registre ancien (rétrocompatibilité de l'EF5).
        actions = ('<div class="cadre"><table class="serre"><thead><tr><th>Id</th><th>Obs.</th><th>Action</th><th>Portée</th>'
                   '</tr></thead><tbody>' + "".join(
                       f'<tr><td class="mono" id="{h(a["id"])}">{h(a["id"])}</td><td><a class="id" href="#{h(a["obs"])}">'
                       f'{h(a["obs"])}</a></td><td>{h(a["action"])}</td><td>{pilule(a["scope"])}</td></tr>' for a in liste)
                   + "</tbody></table></div>" + mot_numerotees_html(liste)
                   if liste else '<p class="meta">Aucune action au registre.</p>')

    def ligne_action(o):
        return "<br>".join(f'<a class="tk" href="#{h(par_source[id(a)]["id"])}">{h(par_source[id(a)]["id"])}</a> {h(a["action"])}'
                           for a in entrees_action(o))

    def lignes_estimees(o):
        """L'effort, le gain et le ROI sur la carte de l'observation (EF7), quand elle ne porte qu'une action."""
        entrees = entrees_action(o)
        if len(entrees) != 1:
            return []
        a = par_source[id(entrees[0])]
        return [("Effort", h(estimation(a["effort_min"], a["effort"])) if a["effort_min"] is not None or a["effort"] else "", ""),
                ("Gain", h(estimation(a["gain_min"], a["gain"])) if a["gain_min"] is not None or a["gain"] else "", ""),
                ("ROI", pastille_roi(a) if a["roi"] else "", "")]

    cartes = "".join(carte(o.get("id") or "O?", h(o.get("fact")) or NON_RENSEIGNE,
                           [pilule(o.get("scope")), pilule(o.get("cost"), "run")],
                           [("Cause", h(o.get("cause")), ""), ("Action", ligne_action(o), "fort"), *lignes_estimees(o),
                            ("Preuve", h(o.get("evidence")), "preuve")]) for o in retenues)
    if doublons:
        cartes += ('<p class="meta">Doublons écartés : ' + ", ".join(f"{h(o.get('id'))} (de {h(o['duplicate_of'])})" for o in doublons)
                   + ".</p>")
    observations = ((f'<p class="meta">Dans l\'ordre du registre. Dans une remarque, citez le REX et '
                     f'l\'observation : « {h(ref)} / {h(retenues[0].get("id") or "O1")} ».</p><div class="cartes">{cartes}</div>')
                    if retenues else '<p class="meta">Aucune observation au registre : le chantier n\'est pas encore clos.</p>')
    mesures_rex = ('<p class="meta">Pas mesuré : la génération n\'a pas reçu le journal de la Cantina.</p>' if faits is None else
                   '<div class="cadre"><table class="serre"><thead><tr><th>Mesure</th><th>Valeur</th></tr></thead><tbody>'
                   + "".join(f'<tr><td>{h(m)}</td><td class="mono">{h(v)}</td></tr>'
                             for m, v in lignes_mesures(missions, suivi, faits, couts, attentes, fin)) + "</tbody></table></div>")
    sommaire, sections = sections_numerotees([
        ("actions", "Actions à porter", actions),
        ("observations", "Observations", observations),
        ("attentes", "Attentes de l’humain", attentes_rex(attentes, borne, faits is not None, permissions, anciennes)),
        ("mesures", "Mesures", mesures_rex),
    ])
    etat = "chantier clos" if data.get("closed") else "chantier en cours, REX provisoire"
    bande = (f'<div class="bande"><span class="ref">{h(ref)}</span><span>Retour d’expérience</span>'
             f'<span class="note">{etat}{" · dernier fait " + h(heure(borne)) if borne else ""}</span>{freres_du_chantier(data, "rex")}</div>')
    chapeau = f'<p class="chapeau">{h(data["rex_summary"])}</p>' if data.get("rex_summary") else ""
    entete = (f'<header><div class="eyebrow">Retour d’expérience · {compte(len(retenues), "observation")}, {compte(len(liste), "action")}'
              f'</div><h1>{h(nom)}</h1>{chapeau}</header>')
    bandeau = ('<div class="bandeau">' + "".join(chiffres_rex(missions, suivi, faits, fin, couts, attentes_avant(attentes, fin), retenues,
                                                              doublons, liste)) + "</div>")
    return page_tech(f"{h(ref)} — Retour d’expérience", bande + entete + cartes_indicateurs(indicateurs) + bandeau + sommaire + sections +
                     pied(ref, "Retour d’expérience", "rendu par koa-skills depuis chantier.json et le journal de la Cantina"))


# La page de fin (épic 228 de KoA) : les livrables de fin n'étaient que des .md au QG, qu'il fallait cloner pour les lire.
# Chantier clos, la page de suivi devient le bilan, à la même URL : ce que l'humain lit en revenant, en tête.
VERDICTS = {"réalisé": "ok", "non réalisé": "hot", "pas vérifié": "run"}


def tableau_html(entetes, lignes):
    if not lignes:
        return '<p class="meta">Aucun.</p>'
    tete = "".join(f"<th>{h(e)}</th>" for e in entetes)
    corps = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in ligne) + "</tr>" for ligne in lignes)
    return f'<div class="cadre"><table class="serre"><thead><tr>{tete}</tr></thead><tbody>{corps}</tbody></table></div>'


def bilan_suivi(data):
    if not data.get("closed"):
        return ""
    def verdict_critere(etat):
        cle = str(etat or "").strip().lower()
        return f'<span class="pill {VERDICTS.get(cle, "todo")}">{h(etat) or "—"}</span>'
    criteres = tableau_html(["Critère", "Verdict", "Preuve"],
                            [[h(c.get("criterion")), verdict_critere(c.get("state")), h(c.get("evidence"))]
                             for c in data["acceptance"]])
    resolus = tableau_html(["Obstacle", "Solution prise", "Créé puis retiré"],
                           [[h(r.get("obstacle")), h(r.get("solution")), h(r.get("removed")) or "—"] for r in data["resolved"]])
    file_humain = tableau_html(["Geste ou décision", "Pour", "Pourquoi impossible", "Comment le faire"],
                               [[h(q.get("gesture")), h(q.get("by")), h(q.get("why")), f'<span class="mono">{h(q.get("how"))}</span>']
                                for q in data["human_queue"]])
    libelles = {"delivered": ("disponible", "ok"), "finalized": ("prête, pas encore livrée", "run"),
                "planned": ("prévue", "todo"), "dropped": ("abandonnée", "off")}
    capacites = tableau_html(["Fonction", "État", "Comment s'en servir", "Limites", "Prérequis"],
                             [[h(c.get("name")),
                               '<span class="pill {1}">{0}</span>'.format(*map(h, libelles.get(c.get("state"), (c.get("state") or "non livrée", "todo")))),
                               h(c.get("usage")), h(c.get("limits")), h(c.get("prerequisites"))] for c in data["capabilities"]])
    rex = tableau_html(["Fait", "Cause", "Action"],
                       [[h(o.get("fact")), h(o.get("cause")), h(o.get("action"))]
                        for o in data["observations"] if not o.get("duplicate_of")])
    return ('<section class="bilan"><h2>Bilan du chantier</h2>'
            '<p class="meta">Chantier clos : cette page est le compte rendu de fin. Les vues détaillées restent au QG.</p></section>'
            f"<section><h2>Critères d’acceptation</h2>{criteres}</section>"
            f"<section><h2>Livraison</h2>{capacites}</section>"
            f"<section><h2>Ce que l’équipe a résolu seule</h2>{resolus}</section>"
            f"<section><h2>File de l’humain</h2>{file_humain}</section>"
            f"<section><h2>Retour d’expérience</h2>{rex}</section>")


# L'identifiant de conversation et le poste servent à reprendre un agent, au registre. À l'écran, ils noyaient l'équipe.
CONVERSATION = re.compile(r",?\s*conversation\s+[0-9a-f]{8}-[0-9a-f-]{27}(?:\s*\(poste [^)]*\))?", re.IGNORECASE)


def en_ce_moment(data, rangs, journal, borne):
    """Ce que l'humain vient chercher en ouvrant la page pendant le chantier : qui fait quoi, depuis quand ; ce qui peut partir ;
    ce qui vient de finir ; ce qui l'attend, lui. Tout y était, réparti entre un Gantt et des tables de plusieurs écrans
    (épic 286 de KoA). Clos, le bilan tient ce rôle."""
    if data.get("closed") or not journal:
        return ""
    faites = {r["m"]["id"] for r in rangs if r["cat"] == "fait"}
    connues = {r["m"]["id"] for r in rangs}

    def ligne(r, qui, fin):
        return (f'<li><span class="pill {r["cls"]}">{h(r["lib"])}</span> <b class="mono">{h(r["m"]["id"])}</b> '
                f'<span class="quoi">{h(r["m"].get("result"))}</span><span class="qui">{h(qui)}{" · " if qui and fin else ""}{fin}</span></li>')

    cours = []
    for r in sorted((r for r in rangs if r["cat"] in ("en_cours", "bloque")), key=lambda r: (r["cat"] != "bloque", ordre_vague(r["m"]))):
        # En revue, c'est le relecteur qui tient la mission, pas son exécutant.
        qui = r["m"].get("reviewers") if r["lib"].startswith("En revue") and r["m"].get("reviewers") else r["m"].get("owner")
        depuis = (f'depuis {colore(r["ecoule"], r["attendue"])}' + (f', prévu {duree_minutes(r["attendue"])}' if r["attendue"] else "")
                  if r["ecoule"] is not None else "départ non dit à la table")
        cours.append(ligne(r, ", ".join(qui) if isinstance(qui, list) else qui, depuis))
    pretes = [ligne(r, r["m"].get("owner"), "") for r in sorted((r for r in rangs if r["cat"] == "a_venir"), key=lambda r: ordre_vague(r["m"]))
              if all(d in faites or d not in connues for d in r["m"].get("depends_on") or [])]
    finies = [ligne(r, r["m"].get("owner"), f"à {r['s']['fin']:%H:%M}") for r in
              sorted((r for r in rangs if r["cat"] == "fait" and r["s"]["fin"]), key=lambda r: r["s"]["fin"], reverse=True)[:3]]
    gestes = [f'<li><b>{h(q.get("gesture"))}</b>' + (f'<div class="note">{h(q.get("how"))}</div>' if q.get("how") else "") + "</li>"
              for q in data["human_queue"] if q.get("gesture")]
    blocs = [("En cours", cours, "Aucune mission en cours."), ("Peut partir", pretes, ""), ("Vient de finir", finies, ""),
             ("Pour toi, sans urgence", gestes, "")]
    corps = "".join(f"<h3>{t}</h3>" + (f'<ul class="fil">{"".join(l)}</ul>' if l else f'<p class="meta">{vide}</p>')
                    for t, l, vide in blocs if l or vide)
    return f'<section id="maintenant" class="bloc maintenant"><h2>En ce moment</h2>{corps}</section>'


def page_suivi(data, missions, suivi, journal, borne, couts, attentes=(), anciennes=()):
    vagues = titres_vagues(data)
    rangs = missions_suivies(missions, suivi, journal, borne, clos=bool(data.get("closed")))
    # Une mission non conclue ou non lancée d'un chantier clos reste au dénominateur : sortie de l'avancement, elle
    # ferait lire 100 % à un chantier qui ne l'est pas. Seules l'abandonnée et la reportée en sortent.
    non_faites = ("Non conclue", "Non lancée")
    actives = [r for r in rangs if r["cat"] != "off" or r["lib"] in non_faites]
    compte = {k: sum(1 for r in rangs if r["cat"] == k) for k in ("fait", "en_cours", "a_venir", "bloque")}
    if data.get("closed"):
        compte["en_cours"] = sum(1 for r in rangs if r["lib"] == "Non conclue")
        compte["a_venir"] = sum(1 for r in rangs if r["lib"] == "Non lancée")
    libelles_kpi = ("Non conclues", "Non lancées") if data.get("closed") else ("En cours", "À venir")
    if actives and all(r["prevu"] for r in actives):
        total = sum(r["prevu"] for r in actives)
        avance = round(100 * sum(r["prevu"] for r in actives if r["cat"] == "fait") / total)
        base = "pondéré par les durées prévues"
    else:
        avance = round(100 * compte["fait"] / len(actives)) if actives else 0
        base = "au nombre de missions"
    faites = [r for r in rangs if r["cat"] == "fait" and r["reel"] is not None]
    if faites:
        reel = sum(r["reel"] for r in faites)
        prevues = [r["prevu"] for r in faites if r["prevu"]]
        duree_reelle = colore(reel, sum(prevues) if len(prevues) == len(faites) else None)
    else:
        duree_reelle = "—"

    restantes = [r for r in actives if r["cat"] != "fait"]
    if data.get("closed"):
        phase = "clos · bilan"
    elif not actives:
        phase = "aucune mission au plan"
    elif not restantes:
        phase = "toutes les missions acceptées"
    else:
        premiere = min(restantes, key=lambda r: ordre_vague(r["m"]))["m"].get("wave")
        partie = any(r["s"]["debut"] for r in restantes if r["m"].get("wave") == premiere)
        phase = f"Vague {premiere} {'en cours' if partie else 'à venir'}"

    colonnes = ("<th>Id</th><th>Résultat attendu</th><th>Pour</th><th>Relu par</th><th>Dépend de</th><th>Durée prévue</th>"
                "<th>Début / fin</th><th>Durée réelle</th><th>État</th>")
    # Une table par vague, sous son titre : la ligne de vague à colspan se perdait dans une table de quarante lignes.
    tables = []
    for v in sorted({r["m"].get("wave") for r in rangs}, key=lambda w: (0, w) if isinstance(w, int) else (1, str(w))):
        lignes = []
        for r in [r for r in rangs if r["m"].get("wave") == v]:
            m, s = r["m"], r["s"]
            criteres = "".join(f"<li>{h(c)}</li>" for c in (m.get("criteria") or []))
            details = f"<details><summary>Fini quand</summary><ul>{criteres}</ul></details>" if criteres else ""
            note = f'<div class="note">{h(m.get("note"))}</div>' if m.get("note") else ""
            titre = f"<strong>{h(m.get('result'))}</strong>" if m.get("result") else ""
            if r["reel"] is not None:
                mesure = colore(r["reel"], r["attendue"])
            elif r["ecoule"] is not None:
                mesure = colore(r["ecoule"], r["attendue"]) + '<div class="note">en cours</div>'
            else:
                mesure = "—"
            debut = heure(s["debut"]) if s["debut"] else "—"
            fin = heure(s["fin"]) if s["fin"] else ""
            lignes.append(
                f'<tr><td class="mono">{h(m["id"])}<div class="note">{h(m.get("criticality"))}</div></td>'
                f"<td>{titre}{note}{details}</td>"
                f'<td class="mono">{h(m.get("owner"))}</td><td class="mono">{h(m.get("reviewers")) or "—"}</td>'
                f'<td class="mono">{h(m.get("depends_on")) or "—"}</td>'
                f'<td class="num">{duree_minutes(r["prevu"])}</td><td class="num">{h(debut)}<br>{h(fin)}</td>'
                f'<td class="num">{mesure}</td><td><span class="pill {r["cls"]}">{h(r["lib"])}</span></td></tr>')
        tables.append(f'<h3 class="vague">{h(vagues.get(str(v)) or f"Vague {v}")}</h3>'
                      f'<div class="cadre"><table><thead><tr>{colonnes}</tr></thead><tbody>\n' + "\n".join(lignes) +
                      "\n</tbody></table></div>")

    blocs = [b for s in suivi.values() for b in s["blocages"]]
    if not journal:
        blocages = "<li>Pas mesuré.</li>"
    else:
        blocages = puces([f"<b>{h(b['Mission'])}</b> · {h(b.get('Auteur'))} · {h(heure(b['quand']))} : {h(b.get('Texte'))} "
                          f'<span class="mono">(n°{h(b.get("MessageId"))})</span>' for b in blocs], "Aucun.")
    jalons = puces([f'<span class="pill {r["cls"]}">{h(r["lib"])}</span> <b>{h(r["m"]["id"])}</b> {h(r["m"].get("result"))}'
                    for r in rangs if r["m"]["id"].startswith("I")], "Aucun jalon d'intégration au plan.")
    equipe = data.get("team")
    equipe = puces([h(CONVERSATION.sub("", str(x))) for x in (equipe if isinstance(equipe, list) else [equipe] if equipe else [])],
                   "Non renseignée.")
    # Une décision sans texte ne se rend pas : au c33, cinq puces vides fermaient la liste. Le registre le signale (signaux).
    decisions = puces([h(d["decision"]) + (f'<div class="note">{h(d.get("reason"))}</div>' if d.get("reason") else "")
                       for d in data["decisions"] if d.get("decision")], "Aucune.")
    a_suivre = liste_repliee([h(x) for x in data["follow_up"] if str(x).strip()], "Rien pour l'instant.")
    clos = bool(data.get("closed"))
    # Une colonne que le registre ne remplit pas ne s'affiche pas : au c44, « Ce qui le montrerait » et « État » étaient vides
    # sur toutes les lignes. Le manque se dit à l'orchestrateur (signaux), pas à l'humain.
    col_signal, col_etat = (any(str(x.get(c) or "").strip() for x in data["risks"]) for c in ("signal", "status"))
    risques = ('<div class="cadre"><table class="serre"><thead><tr><th>Risque</th>'
               + ("<th>Ce qui le montrerait</th>" if col_signal else "") + ("<th>État</th>" if col_etat else "")
               + "</tr></thead><tbody>" + "".join(f"<tr><td>{h(x.get('risk'))}</td>"
                                                   + (f"<td>{h(x.get('signal'))}</td>" if col_signal else "")
                                                   + (f"<td>{etat_risque(x.get('status'), clos)}</td>" if col_etat else "") + "</tr>"
                                                   for x in data["risks"])
               + "</tbody></table></div>") if data["risks"] else '<p class="meta">Aucun.</p>'

    cadrage = [("Résultat attendu", data.get("result") or NON_RENSEIGNE), ("Fini quand", data.get("done_when") or NON_RENSEIGNE),
               ("Hors périmètre", data.get("out_of_scope"))]
    meta = '<dl class="cadrage">' + "".join(f"<dt>{t}</dt><dd>{h(v)}</dd>" for t, v in cadrage if v) + "</dl>"
    premier = min((r["s"]["debut"] for r in rangs if r["s"]["debut"]), default=None)
    fin = fin_du_chantier(data, suivi, borne)
    nom = data["name"]
    fraicheur = indicateur_fraicheur(borne, journal, premier, f'<span class="ref">{h(nom)}</span><span>Suivi de chantier</span>',
                                     freres_du_chantier(data, "suivi"))
    attente, part_attente, attentes_li, attend = attente_suivi(attentes, borne, journal, premier, anciennes, fin)
    sans_date = "" if borne else ('<p class="meta">Aucune mission partie : le Gantt montre l\'enchaînement prévu, '
                                  "sans date réelle.</p>")
    sommaire, sections = sections_numerotees([
        ("gantt", "Gantt", gantt_suivi(rangs, vagues, fin, attentes_avant(attentes, fin), clos=clos, anciennes=anciennes) + sans_date),
        ("missions", "Missions", "".join(tables) or '<p class="meta">Aucune mission au plan.</p>'),
        ("couts", "Coût par mission", couts_suivi(missions, couts)),
        ("equipe", "Blocages, attentes et équipe",
         f'<div class="colonnes"><div class="bloc{" alerte" if blocs else ""}"><h3>Blocages</h3><ul>{blocages}</ul></div>'
         f'<div class="bloc"><h3>Jalons</h3><ul>{jalons}</ul></div><div class="bloc"><h3>Équipe</h3><ul>{equipe}</ul></div></div>'
         f'<div class="bloc{" alerte" if attend else ""}"><h3>Attentes de l’humain</h3><ul>{attentes_li}</ul></div>'),
        ("decisions", "Décisions et suivi",
         f'<div class="colonnes"><div class="bloc"><h3>Décisions</h3><ul>{decisions}</ul></div>'
         f'<div class="bloc"><h3>Suivi</h3>{a_suivre}</div></div>'),
        ("risques", "Risques", risques),
    ])
    return GABARIT_SUIVI.format(
        titre=h(nom), polices=POLICES_TECH, style=STYLE_TECH, phase=h(phase), meta=meta, fraicheur=fraicheur, avance=avance,
        base=h(base), lib_en_cours=libelles_kpi[0], lib_a_venir=libelles_kpi[1],
        fait=compte["fait"], en_cours=compte["en_cours"], a_venir=compte["a_venir"], bloque=compte["bloque"], total=len(rangs),
        duree_reelle=duree_reelle, attente=attente, part_attente=h(part_attente), attend=attend, bilan=bilan_suivi(data),
        quota=quota_suivi(data), maintenant=en_ce_moment(data, rangs, journal, borne),
        sommaire=sommaire, sections=sections,
        pied=pied(nom, "Suivi de chantier", "rendu par koa-skills depuis chantier.json et le journal de la Cantina"))


GABARIT_SUIVI = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titre}</title>
{polices}
<style>
{style}
.colonnes + .bloc {{ margin-top: 16px; }}
h3.vague {{ margin: 22px 0 8px; font-size: 14.5px; color: var(--accent-clair); }}
h3.vague:first-of-type {{ margin-top: 0; }}
.avance {{ height: 6px; border-radius: 3px; background: var(--todo-bg); overflow: hidden; margin-top: 6px; }}
.avance i {{ display: block; height: 100%; background: var(--accent); }}
@media (min-width: 900px) {{ .bandeau {{ grid-template-columns: repeat(4, minmax(0, 1fr)); }} }}
.maintenant {{ border-left: 5px solid var(--accent); gap: 6px; }}
.maintenant h2 {{ margin: 0; }}
.maintenant h3 {{ margin: 10px 0 0; font-size: 13px; color: var(--muted); }}
.bloc ul.fil {{ list-style: none; padding: 0; gap: 0; font-size: 14.5px; }}
.fil li {{ display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: baseline; padding: 7px 0; border-top: 1px solid var(--rule); }}
.fil li:first-child {{ border-top: 0; }}
.fil .quoi {{ flex: 1 1 320px; }}
.fil .qui {{ color: var(--muted); font-size: 13.5px; }}
.fil .note {{ flex-basis: 100%; }}
.gantt {{ --g-nom: clamp(170px, 30%, 320px); min-width: 760px; padding-right: 28px; font-size: 12.5px; }}
.g-ligne {{ display: grid; grid-template-columns: var(--g-nom) 1fr; align-items: center; min-height: 26px; }}
.g-nom {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding-right: 12px; color: var(--fg); }}
.g-nom b {{ font-family: var(--mono); font-weight: 500; font-size: 12px; }}
.g-piste {{ position: relative; height: 26px; }}
.g-tete {{ min-height: 22px; }}
.g-axe {{ position: relative; height: 22px; }}
.g-axe span {{ position: absolute; top: 0; transform: translateX(-50%); white-space: nowrap; font-family: var(--mono); font-size: 11px; color: var(--muted); }}
.g-corps {{ position: relative; }}
.g-grille {{ position: absolute; top: 0; bottom: 0; left: var(--g-nom); right: 0; pointer-events: none; }}
.g-grille i {{ position: absolute; top: 0; bottom: 0; border-left: 1px solid var(--rule); }}
.g-grille i.g-borne, .g-legende i.g-borne {{ border-left: 2px solid var(--hot); }}
.g-section {{ font-family: var(--display); font-weight: 700; font-size: 12.5px; padding: 10px 0 2px; border-top: 1px solid var(--rule); position: relative; color: var(--accent-clair); }}
.g-grille + .g-section {{ border-top: 0; padding-top: 2px; }}
.g-barre {{ position: absolute; top: 6px; height: 14px; min-width: 4px; border-radius: 3px; }}
.g-barre.fait {{ background: var(--ok); }} .g-barre.run {{ background: var(--run); }} .g-barre.hot, .g-barre.attente {{ background: var(--hot); }}
.g-barre.todo {{ background: transparent; border: 1.5px dashed var(--todo); }}
.g-barre.off {{ background: var(--todo); opacity: .45; }}
.g-barre.g-reste {{ background: transparent; border: 1.5px dashed var(--run); border-left: 0; border-radius: 0 3px 3px 0; }}
.g-legende {{ display: flex; flex-wrap: wrap; gap: 6px 18px; margin-top: 12px; color: var(--muted); font-size: 12px; }}
.g-legende span {{ display: inline-flex; align-items: center; gap: 6px; }}
.g-legende .g-barre {{ position: static; display: inline-block; width: 18px; height: 10px; }}
.g-legende i.g-borne {{ display: inline-block; height: 12px; }}
</style></head><body>
<div class="page">
  {fraicheur}
  {attend}
  <header>
    <div class="eyebrow">Chantier · {phase}</div>
    <h1>{titre}</h1>
    {meta}
  </header>
  {bilan}
  <div class="bandeau">
    <div class="kpi"><span>Avancement</span><b>{avance} %</b><div class="avance"><i style="width: {avance}%"></i></div><small>{base}</small></div>
    <div class="kpi"><span>Faites</span><b>{fait}</b><small>sur {total}</small></div>
    <div class="kpi"><span>{lib_en_cours}</span><b>{en_cours}</b></div>
    <div class="kpi"><span>{lib_a_venir}</span><b>{a_venir}</b></div>
    <div class="kpi"><span>Bloquées</span><b>{bloque}</b></div>
    <div class="kpi"><span>Durée réelle, en tout</span><b style="font-size:20px">{duree_reelle}</b><small>missions faites</small></div>
    <div class="kpi"><span>Attente de l’humain</span><b style="font-size:20px">{attente}</b><small>{part_attente}</small></div>{quota}
  </div>
  {maintenant}
  {sommaire}
  {sections}
  {pied}
</div>

<script>
// L'écart à maintenant se calcule à l'affichage : la page, elle, reste la même pour les mêmes faits.
(function () {{
  function ecart(iso) {{
    var m = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
    if (!(m >= 0)) return null;
    return m < 60 ? m + " min" : Math.floor(m / 60) + " h " + String(m % 60).padStart(2, "0");
  }}
  function maj() {{
    try {{
      document.querySelectorAll("[data-depuis]").forEach(function (el) {{
        var e = ecart(el.getAttribute("data-depuis"));
        if (e) el.textContent = el.getAttribute("data-prefixe") + e;
      }});
      var bloc = document.querySelector(".fraicheur[data-maj]");
      if (bloc) {{
        var m = (Date.now() - new Date(bloc.getAttribute("data-maj")).getTime()) / 60000;
        bloc.classList.toggle("vieille", m > 30);
      }}
    }} catch (e) {{}}
  }}
  maj();
  setInterval(maj, 60000);
}})();
</script>
</body></html>
"""


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("registry", type=Path, help="chantier.json, le registre de l'orchestrateur au QG")
    p.add_argument("--output", required=True, type=Path, help="le dossier des vues et de la page de suivi")
    p.add_argument("--evenements", type=Path, help="les faits de la Cantina exportés par KoA (chantier_actualiser)")
    p.add_argument("--couts", type=Path, help="le coût par mission relevé par KoA dans les transcripts (chantier_actualiser)")
    p.add_argument("--permissions", type=Path,
                   help="les demandes de permission que KoA a lues à son Journal pendant le chantier (chantier_actualiser)")
    p.add_argument("--arrets", type=Path,
                   help="les arrêts que KoA a lus à son Journal pendant le chantier : sessions tombées, WSL arrêté ou redémarré")
    a = p.parse_args(argv)
    try:
        data = json.loads(a.registry.read_text(encoding="utf-8"))
        evenements = json.loads(a.evenements.read_text(encoding="utf-8")) if a.evenements else None
        couts = json.loads(a.couts.read_text(encoding="utf-8")) if a.couts else None
        permissions = json.loads(a.permissions.read_text(encoding="utf-8")) if a.permissions else None
        arrets = json.loads(a.arrets.read_text(encoding="utf-8")) if a.arrets else None
        documents = render(data, evenements, couts, permissions, arrets)
        a.output.mkdir(parents=True, exist_ok=True)
        for nom, contenu in documents.items():
            with (a.output / nom).open("w", encoding="utf-8", newline="\n") as fichier:
                fichier.write(contenu)
        # Les signaux voyagent dans la réponse : l'orchestrateur ne relit pas les vues, il lit ce que chantier_actualiser rend.
        print(json.dumps({"documents": sorted(documents), "faits": evenements is not None, "signaux": signaux(
            data, lire_evenements(evenements) if evenements is not None else None)}))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as e:
        print(json.dumps({"erreur": str(e)}, ensure_ascii=False))
        sys.exit(2)


if __name__ == "__main__":
    main()
