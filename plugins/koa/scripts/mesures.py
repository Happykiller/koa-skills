#!/usr/bin/env python3
"""Les mesures d'une revue de service (`koa:revue`) : bibliothèque standard seule, rien à installer dans le projet relu.

    mesures.py http <url> --nom accueil [-n 20] [--vers mesures.json] [--entete-env Authorization=MON_JETON]
    mesures.py journaux <fichier|-> [--vers mesures.json] [--tete 15]
    mesures.py docs [dossier] [--vers mesures.json] [--tete 15]
    mesures.py comparer <avant.json> <apres.json>

Un état vaut « bon », « moyen », « mauvais » ou « pas mesuré » : une mesure qui n'a pas pu se faire n'est jamais bonne.
Une adresse perd ses paramètres avant d'être écrite : ils portent parfois un jeton.
"""
import argparse
import collections
import datetime
import gzip
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlsplit

# Au-delà, ce n'est plus une mesure mais une charge, et une charge demande un accord (grille performance).
PLAFOND_REQUETES = 50
PAUSE = 0.2
EGALITE = 0.10  # deux relevés à moins de 10 % l'un de l'autre sont égaux

ENTETES_DE_SECURITE = ("strict-transport-security", "content-security-policy", "x-content-type-options",
                       "referrer-policy")


def etat(valeur, bon, mauvais):
    if valeur is None:
        return "pas mesuré"
    return "bon" if valeur <= bon else "mauvais" if valeur > mauvais else "moyen"


def mesure(nom, valeur, unite="", bon=None, mauvais=None, note=""):
    m = {"nom": nom, "valeur": valeur, "unite": unite}
    if bon is not None:
        m.update(seuil=bon, etat=etat(valeur, bon, mauvais if mauvais is not None else bon))
    elif valeur is None:
        m["etat"] = "pas mesuré"
    if note:
        m["note"] = note
    return m


def centile(valeurs, p):
    """Rang le plus proche : sur peu de valeurs, une interpolation inventerait un chiffre que personne n'a mesuré."""
    tri = sorted(valeurs)
    return tri[max(0, -(-len(tri) * p // 100) - 1)]


def sans_parametres(url):
    u = urlsplit(url)
    return f"{u.scheme}://{u.hostname}{':' + str(u.port) if u.port else ''}{u.path or '/'}"


def ecrire(mesures, vers):
    """Ajoute au fichier : une mesure du même nom est remplacée, les autres restent."""
    contenu = {"date": None, "mesures": []}
    if vers and os.path.exists(vers):
        with open(vers, encoding="utf-8") as f:
            contenu = json.load(f)
    neufs = {m["nom"] for m in mesures}
    contenu["mesures"] = [m for m in contenu.get("mesures", []) if m["nom"] not in neufs] + mesures
    contenu["date"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    if vers:
        with open(vers, "w", encoding="utf-8", newline="\n") as f:
            json.dump(contenu, f, ensure_ascii=False, indent=2)
            f.write("\n")
    for m in mesures:
        valeur = "—" if m["valeur"] is None else f"{m['valeur']} {m['unite']}".strip()
        print(f"{m.get('etat', ''):<11} {m['nom']} : {valeur}" + (f"  ({m['note']})" if m.get("note") else ""))


# --- http -----------------------------------------------------------------------------------------------------------

def en_double(paires):
    """Deux émetteurs, l'application et le relais : le navigateur n'en retient qu'un, et pas toujours celui qu'on croit."""
    vus = collections.defaultdict(list)
    for k, v in paires:
        if k.lower() in ENTETES_DE_SECURITE + ("x-frame-options",):
            vus[k.lower()].append(v)
    return [k + (" (valeurs différentes)" if len(set(v)) > 1 else "") for k, v in vus.items() if len(v) > 1]


def une_requete(url, entetes, delai):
    requete = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": "koa-revue", **entetes})
    debut = time.perf_counter()
    try:
        reponse = urllib.request.urlopen(requete, timeout=delai)
    except urllib.error.HTTPError as e:
        reponse = e
    with reponse:
        premier = (time.perf_counter() - debut) * 1000
        corps = reponse.read()
        return {"code": reponse.status, "premier": premier, "total": (time.perf_counter() - debut) * 1000,
                "corps": corps, "entetes": {k.lower(): v for k, v in reponse.headers.items()},
                "doubles": en_double(reponse.headers.items())}


def http(url, nom, n, entetes, delai=15):
    if urlsplit(url).scheme not in ("http", "https"):
        raise SystemExit("adresse http ou https attendue")
    n = max(1, min(n, PLAFOND_REQUETES))
    reponses, echecs = [], []
    for i in range(n):
        if i:
            time.sleep(PAUSE)
        try:
            reponses.append(une_requete(url, entetes, delai))
        except (OSError, ssl.SSLError) as e:
            echecs.append(type(getattr(e, "reason", e)).__name__)
            if len(echecs) >= 3 and not reponses:
                break
    p = f"http / {nom} / "
    note = f"{len(reponses)} requêtes en série vers {sans_parametres(url)}, connexion neuve à chaque fois"
    if not reponses:
        return [mesure(p + "p95", None, "ms", 500, 1000, f"injoignable : {', '.join(sorted(set(echecs)))}")]
    totaux = [r["total"] for r in reponses]
    derniere = reponses[-1]
    recus = derniere["entetes"]
    corps = derniere["corps"]
    comprime = recus.get("content-encoding")
    brut = len(gzip.decompress(corps)) if comprime == "gzip" else len(corps)
    codes = collections.Counter(r["code"] for r in reponses)
    en_erreur = len(echecs) + sum(c for k, c in codes.items() if k >= 500)
    m = [
        mesure(p + "p50", round(centile(totaux, 50)), "ms", note=note),
        mesure(p + "p95", round(centile(totaux, 95)), "ms", 500, 1000, "vu du client, réseau et TLS compris"),
        mesure(p + "premier octet p50", round(centile([r["premier"] for r in reponses], 50)), "ms", 800, 1800),
        mesure(p + "échecs", round(100 * en_erreur / (len(reponses) + len(echecs)), 1), "%", 0, 1,
               "codes " + ", ".join(f"{k} × {c}" for k, c in sorted(codes.items()))),
        mesure(p + "poids reçu", round(len(corps) / 1024, 1), "Ko"),
    ]
    # Sous 1,4 Ko, tout tient dans un paquet : compresser n'y gagne rien.
    texte = re.search(r"text|json|javascript|xml", recus.get("content-type", ""))
    if texte and brut > 1400:
        m.append(mesure(p + "compression absente", 0 if comprime else 1, "", 0, 0, comprime or "réponse texte non compressée"))
    if "text/html" in recus.get("content-type", ""):
        voulus = [e for e in ENTETES_DE_SECURITE if e != ENTETES_DE_SECURITE[0] or url.startswith("https")]
        manque = [e for e in voulus if e not in recus]
        if "x-frame-options" not in recus and "frame-ancestors" not in recus.get("content-security-policy", ""):
            manque.append("encadrement (frame-ancestors)")
        m.append(mesure(p + "en-têtes de sécurité absents", len(manque), "", 0, 1, ", ".join(manque) or "tous présents"))
        if derniere["doubles"]:
            m.append(mesure(p + "en-têtes de sécurité en double", len(derniere["doubles"]), "", 0, 2, ", ".join(derniere["doubles"])))
        bavards = [f"{k}: {recus[k]}" for k in ("server", "x-powered-by") if re.search(r"\d|express|php", recus.get(k, ""), re.I)]
        if bavards:
            m.append(mesure(p + "en-têtes bavards", len(bavards), "", 0, 1, ", ".join(bavards)))
    return m


# --- journaux -------------------------------------------------------------------------------------------------------

MASQUES = [
    (re.compile(r"\beyJ[\w-]+\.[\w-]+(\.[\w-]+)?"), "<jeton>"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[\w.~+/=-]{8,}"), r"\1 <jeton>"),
    (re.compile(r"(?i)([\"']?[\w-]*(?:password|passwd|pwd|secret|token|api[_-]?key|authorization|cookie)[\"']?\s*[:=]\s*)"
                r"(\"[^\"]*\"|'[^']*'|[^\s,;&}]+)"), r"\1<masqué>"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<adresse>"),
    (re.compile(r"(https?://[^\s\"'?]+)\?[^\s\"']+"), r"\1?<paramètres>"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<id>"),
    (re.compile(r"\b\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?"), "<date>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "<ip>"),
    (re.compile(r"\b(?=[\w+/-]*\d)(?=[\w+/-]*[a-zA-Z])[\w+/-]{20,}={0,2}"), "<id>"),
    (re.compile(r"\b0x[0-9a-f]+\b|\b\d+(?:[.,]\d+)?"), "<n>"),
]
ERREUR = re.compile(r"\b(error|erreur|err|fatal|critical|crit|panic|exception|unhandled|traceback|uncaught)\b"
                    r"|\"level\"\s*:\s*\"?(?:50|60)\b|\bHTTP/\d(?:\.\d)?\"\s+5\d\d\b", re.I)
ALERTE = re.compile(r"\b(warn|warning|avertissement)\b|\"level\"\s*:\s*\"?40\b", re.I)
SENSIBLE = re.compile(r"\beyJ[\w-]{10,}\.|(?i:\b(?:password|passwd|secret|api[_-]?key)[\"']?\s*[:=]\s*[\"']?(?!\*|<|null|undefined|\[)[^\s\"',}]{4,})")


def expurger(ligne):
    for motif, par in MASQUES:
        ligne = motif.sub(par, ligne)
    return re.sub(r"\s+", " ", ligne).strip()[:220]


def journaux(lignes, tete):
    total = 0
    erreurs, alertes, sensibles = collections.Counter(), collections.Counter(), 0
    for ligne in lignes:
        if not ligne.strip():
            continue
        total += 1
        if SENSIBLE.search(ligne):
            sensibles += 1
        if ERREUR.search(ligne):
            erreurs[expurger(ligne)] += 1
        elif ALERTE.search(ligne):
            alertes[expurger(ligne)] += 1
    if not total:
        return [mesure("journaux / lignes", None, "", note="extrait vide : rien n'a été lu, rien n'est prouvé")], []
    nb = sum(erreurs.values())
    m = [mesure("journaux / lignes", total),
         mesure("journaux / erreurs", nb, note=f"{len(erreurs)} signatures"),
         mesure("journaux / alertes", sum(alertes.values()), note=f"{len(alertes)} signatures"),
         mesure("journaux / lignes qui semblent porter un secret", sensibles, "", 0, 0)]
    if nb:
        m.append(mesure("journaux / part de la première signature", round(100 * erreurs.most_common(1)[0][1] / nb), "%"))
    return m, erreurs.most_common(tete) + [(f"[alerte] {s}", c) for s, c in alertes.most_common(max(3, tete // 3))]


# --- docs -----------------------------------------------------------------------------------------------------------

LIGNES_PAGE, OCTETS_PAGE = 200, 15 * 1024  # le seuil de koa:poser-la-memoire : au-delà, une page devient un dossier
LIGNES_CLAUDE = 200  # ce que Claude Code conseille pour un CLAUDE.md, chargé en entier à chaque session
PARAGRAPHE = 160  # en deçà, deux phrases se ressemblent sans que personne ait recopié
CLOTURE = re.compile(r"^ {0,3}(```|~~~).*?^ {0,3}\1[ \t]*$", re.M | re.S)
LIEN = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)|(?:src|href)=\"([^\"]+)\"")
IMPORT = re.compile(r"(?<![\w`@/.])@((?:~|\.{1,2})?[\w./-]+\.md)\b")
CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")  # « \a » d'un chemin Windows avalé par un script : invisible à la relecture
JOUR = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")


def git(racine, *args):
    try:
        r = subprocess.run(["git", "-C", str(racine), "-c", "core.quotepath=off", *args], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def pages_suivies(racine):
    """Ce que git suit : une dépendance installée n'est pas de la documentation du projet."""
    suivis = git(racine, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.md")
    if suivis is None:
        return None
    return sorted({(racine / f).resolve() for f in suivis.split("\0") if f and (racine / f).is_file()})


def liens(page, texte, racine):
    """Les cibles locales d'une page. Un lien de site (http, ancre, adresse) n'en est pas une."""
    for m in LIEN.finditer(re.sub(r"`[^`\n]*`", "", CLOTURE.sub("", texte))):
        brut = m.group(1) or m.group(2)
        cible = unquote(brut.split("#")[0].split("?")[0])
        if not cible or re.match(r"[a-zA-Z][\w+.-]*:|//", brut) or re.search(r"[<>{}$*]", cible):
            continue
        yield brut, ((racine / cible.lstrip("/")) if cible.startswith("/") else (page.parent / cible)).resolve()


def charge_d_office(depart):
    """CLAUDE.md et ce qu'il importe : lu à chaque session, que la tâche en ait besoin ou non."""
    vus, attente = {}, [depart]
    while attente:
        page = attente.pop()
        if page in vus or not page.is_file():
            continue
        vus[page] = texte = page.read_text(encoding="utf-8", errors="replace")
        for m in IMPORT.finditer(CLOTURE.sub("", texte)):
            attente.append((Path(m.group(1)).expanduser() if m.group(1).startswith("~") else page.parent / m.group(1)).resolve())
    return vus


def jours(texte):
    trouves = []
    for a, mois, j in JOUR.findall(texte):
        try:
            trouves.append(datetime.date(int(a), int(mois), int(j)))
        except ValueError:  # « 2026-02-31 » : une coquille, pas une date
            continue
    return trouves


def plus_long_trou(ecrits, commits):
    """La plus longue absence entre deux lignes d'historique, si git a travaillé pendant ce temps. Avant la première ligne, rien n'était tenu."""
    if not ecrits or not commits:
        return None
    bornes = sorted(set(ecrits))
    pire = (0, None, None)
    for a, b in zip(bornes, bornes[1:] + [max(max(commits), bornes[-1])]):
        dedans = [c for c in commits if a < c < b or (c == b and b not in ecrits)]
        if dedans and (b - a).days > pire[0]:
            pire = ((b - a).days, a, b)
    return pire


def dates_d_index(kb, textes, racine, nom):
    faux = []
    for index in (p for p in kb if p.name == "README.md"):
        for ligne in textes[index].splitlines():
            dites = jours(ligne)
            if not ligne.startswith("|") or not dites:
                continue
            for _, cible in list(liens(index, ligne, racine))[:1]:
                vraie = re.search(r"^maj:\s*(\S+)", textes.get(cible, ""), re.M)
                if vraie and (reelle := jours(vraie.group(1))) and reelle[0] not in dites:
                    faux.append(f"{nom(index)} dit {dites[-1]} pour {cible.name}, la page dit {reelle[0]}")
    return faux


def docs(dossier, tete=15, ailleurs=()):
    racine = Path(dossier).resolve()
    suivies = pages_suivies(racine)
    if suivies is None:
        return [mesure("docs / pages", None, note="pas un dépôt git, ou git absent : rien n'a été lu")], []
    textes = {p: p.read_text(encoding="utf-8", errors="replace") for p in suivies}
    nom = lambda p: p.relative_to(racine).as_posix() if p.is_relative_to(racine) else str(p)  # noqa: E731
    details = []

    def compte(titre, trouves, bon=0, mauvais=0, note=""):
        details.extend(f"[{titre}] {t}" for t in trouves[:tete])
        if len(trouves) > tete:
            details.append(f"[{titre}] … et {len(trouves) - tete} de plus")
        return mesure("docs / " + titre, len(trouves), "", bon, mauvais, note)

    m = [mesure("docs / pages", len(textes), note=f"{sum(len(t.encode()) for t in textes.values()) // 1024} Ko de markdown suivi")]
    claude = next((p for p in (racine / "CLAUDE.md", racine / ".claude" / "CLAUDE.md") if p.is_file()), None)
    if claude is None:
        m.append(mesure("docs / lignes de CLAUDE.md", None, "", LIGNES_CLAUDE, 2 * LIGNES_CLAUDE, "absent : aucun agent n'est guidé"))
    else:
        office = charge_d_office(claude.resolve())
        m += [mesure("docs / lignes de CLAUDE.md", len(textes.get(claude.resolve(), office[claude.resolve()]).splitlines()), "",
                     LIGNES_CLAUDE, 2 * LIGNES_CLAUDE),
              mesure("docs / chargé à chaque session", round(sum(len(t.encode()) for t in office.values()) / 1024, 1), "Ko",
                     note=f"{len(office)} fichier(s), imports compris ; sans les descriptions des skills")]

    vers, morts = {}, []
    for page, texte in textes.items():
        cibles = list(liens(page, texte, racine))
        vers[page] = {c / "README.md" if c.is_dir() else c for _, c in cibles}
        # Un modèle se recopie ailleurs : c'est là-bas que ses liens mènent quelque part.
        relatif = page.relative_to(racine)
        if not {"modeles", "templates", "template"} & set(relatif.parts) and not any(relatif.match(a) for a in ailleurs):
            morts += [f"{nom(page)} -> {brut}" for brut, c in cibles if not c.exists()]
    m.append(compte("liens morts", sorted(set(morts)), note=f"sans {', '.join(ailleurs)}, publié ailleurs" if ailleurs else ""))

    # Atteignable depuis ce qu'un agent ouvre en premier. Un dossier cité sans son index ne mène à aucune de ses pages.
    atteintes, attente = set(), [p for p in (claude and claude.resolve(), racine / "README.md", racine / "docs/KB/README.md") if p]
    while attente:
        page = attente.pop()
        if page not in atteintes and page in textes:
            atteintes.add(page)
            attente.extend(vers[page])
    kb = [p for p in textes if p.is_relative_to(racine / "docs" / "KB")]
    if kb:
        m.append(compte("pages de KB hors d'atteinte depuis CLAUDE.md ou un README", [nom(p) for p in kb if p not in atteintes]))
        longues = [(len(textes[p].splitlines()), len(textes[p].encode()), p) for p in kb if p.name != "HISTORY.md"]
        m.append(compte("pages de KB trop longues", [f"{nom(p)} : {n} lignes, {o // 1024} Ko" for n, o, p in sorted(longues, reverse=True)
                                                     if n > LIGNES_PAGE or o > OCTETS_PAGE], 0, 3))
        m.append(compte("trous de KB à compléter", [f"{nom(p)} : {n}" for p in kb if (n := len(re.findall("À COMPLÉTER", textes[p])))], 0, 5))
        m.append(compte("dates d'index qui contredisent la page", dates_d_index(kb, textes, racine, nom), 0, 5))
        histoire = racine / "docs" / "KB" / "HISTORY.md"
        commits = jours(git(racine, "log", "--format=%cs") or "")
        trou = plus_long_trou(jours(textes.get(histoire, "")), commits)
        m.append(mesure("docs / plus long trou de HISTORY.md", trou and trou[0], "jours", 7, 30,
                        f"du {trou[1]} au {trou[2]}, alors que git a des commits" if trou and trou[0] else "" if trou else "absent, sans date, ou sans commit"))
        if histoire in textes:
            m.append(mesure("docs / poids de HISTORY.md", len(textes[histoire].encode()) // 1024, "Ko"))
    else:
        m.append(mesure("docs / pages de KB", None, "", note="pas de docs/KB : la mémoire du projet est à poser"))

    # Notes de version, récits et modèles se répètent à dessein : seules les pages qu'on tient à jour divergent.
    tenues = {p for p in textes if p in kb or p.parent in (racine, racine / "docs")}
    ou = collections.defaultdict(dict)
    for page, texte in textes.items():
        for bloc in re.split(r"\n\s*\n", CLOTURE.sub("", texte)):
            serre = re.sub(r"[\W_]+", " ", bloc).strip().lower()
            if len(serre) >= PARAGRAPHE:
                ou[serre].setdefault(page, None)
    repetes = [(serre, [p for p in pages if p in tenues], pages) for serre, pages in ou.items() if len(pages) > 1]
    m.append(compte("paragraphes recopiés entre pages tenues", [f"{', '.join(map(nom, t))} : « {serre[:70]}… »" for serre, t, _ in repetes if len(t) > 1],
                    0, 5, "mot pour mot seulement : une redite reformulée se cherche à la lecture"))
    m.append(mesure("docs / paragraphes répétés ailleurs", sum(len(t) < 2 for _, t, _ in repetes), note="souvent voulus : récits, modèles, notes de version"))
    m.append(compte("pages avec un caractère de contrôle", [nom(p) for p, t in textes.items() if CONTROLE.search(t)]))

    lisezmoi = textes.get(racine / "README.md")
    if lisezmoi:
        m.append(mesure("docs / poids du README", len(lisezmoi.encode()) // 1024, "Ko"))
    m.append(mesure("docs / README absent", 0 if lisezmoi and lisezmoi.strip() else 1, "", 0, 0))
    return m, details


# --- comparer -------------------------------------------------------------------------------------------------------

def se_recouvrent(x, y):
    """Un même site a rendu 1 780 puis 2 824 ms à dix minutes d'écart : sans l'étendue des passages, c'était un « recul »."""
    p, q = x.get("etendue"), y.get("etendue")
    return bool(p and q and p[0] <= q[1] and q[0] <= p[1])


def comparer(avant, apres):
    a = {m["nom"]: m for m in avant["mesures"]}
    b = {m["nom"]: m for m in apres["mesures"]}
    lignes = ["| Mesure | Avant | Après | Verdict |", "|---|---|---|---|"]
    for nom in sorted(a.keys() | b.keys()):
        x, y = a.get(nom, {}).get("valeur"), b.get(nom, {}).get("valeur")
        juge = "seuil" in a.get(nom, {}) or "seuil" in b.get(nom, {})
        if x is None or y is None:
            verdict = "pas comparable"
        elif not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            verdict = "inchangé" if x == y else "changé"
        elif abs(y - x) <= EGALITE * max(abs(x), abs(y)) or se_recouvrent(a[nom], b[nom]):
            verdict = "stable"
        elif not juge:
            # Sans seuil, on ne sait pas si moins vaut mieux : moins de lignes de journal n'est pas un progrès.
            verdict = "en hausse" if y > x else "en baisse"
        else:
            verdict = "progresse" if y < x else "recule"
        unite = (b.get(nom) or a[nom]).get("unite", "")
        dire = lambda v: "pas mesuré" if v is None else f"{v} {unite}".strip()  # noqa: E731
        lignes.append(f"| {nom} | {dire(x)} | {dire(y)} | {verdict} |")
    return "\n".join(lignes)


def main(argv=None):
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8")  # une console Windows en cp1252 refuse « → » et mange les accents
    p = argparse.ArgumentParser(description="Les mesures d'une revue de service.")
    sous = p.add_subparsers(dest="geste", required=True)
    h = sous.add_parser("http")
    h.add_argument("url")
    h.add_argument("--nom", required=True)
    h.add_argument("-n", type=int, default=20)
    h.add_argument("--vers")
    h.add_argument("--entete-env", action="append", default=[], metavar="Entete=VARIABLE",
                   help="un en-tête dont la valeur vient d'une variable d'environnement, jamais de la ligne de commande")
    j = sous.add_parser("journaux")
    j.add_argument("fichier")
    j.add_argument("--tete", type=int, default=15)
    j.add_argument("--vers")
    d = sous.add_parser("docs")
    d.add_argument("dossier", nargs="?", default=".")
    d.add_argument("--tete", type=int, default=15)
    d.add_argument("--ailleurs", action="append", default=[], metavar="MOTIF", help="une page publiée dans un autre dépôt : ses liens mènent là-bas")
    d.add_argument("--vers")
    c = sous.add_parser("comparer")
    c.add_argument("avant")
    c.add_argument("apres")
    a = p.parse_args(argv)
    if a.geste == "http":
        entetes = {}
        for paire in a.entete_env:
            entete, _, variable = paire.partition("=")
            if not os.environ.get(variable):
                raise SystemExit(f"la variable {variable or '?'} est vide : l'en-tête {entete} ne peut pas partir")
            entetes[entete] = os.environ[variable]
        ecrire(http(a.url, a.nom, a.n, entetes), a.vers)
    elif a.geste == "journaux":
        if a.fichier == "-":
            mesures, signatures = journaux(sys.stdin, a.tete)
        else:
            with open(a.fichier, encoding="utf-8", errors="replace") as f:
                mesures, signatures = journaux(f, a.tete)
        ecrire(mesures, a.vers)
        for signature, compte in signatures:
            print(f"{compte:>7} × {signature}")
    elif a.geste == "docs":
        mesures, details = docs(a.dossier, a.tete, a.ailleurs)
        ecrire(mesures, a.vers)
        for ligne in details:
            print("  " + ligne)
    else:
        with open(a.avant, encoding="utf-8") as f, open(a.apres, encoding="utf-8") as g:
            print(comparer(json.load(f), json.load(g)))


if __name__ == "__main__":
    main()
