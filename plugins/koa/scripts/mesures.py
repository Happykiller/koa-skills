#!/usr/bin/env python3
"""Les mesures d'une revue de service (`koa:revue`) : bibliothèque standard seule, rien à installer dans le projet relu.

    mesures.py http <url> --nom accueil [-n 20] [--vers mesures.json] [--entete-env Authorization=MON_JETON]
    mesures.py journaux <fichier|-> [--vers mesures.json] [--tete 15]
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
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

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
    else:
        with open(a.avant, encoding="utf-8") as f, open(a.apres, encoding="utf-8") as g:
            print(comparer(json.load(f), json.load(g)))


if __name__ == "__main__":
    main()
