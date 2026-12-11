#!/usr/bin/env python3
"""Le compte rendu d'une étude, depuis une seule source : `etude.json`, au format de `etude.modele.json` (à côté de la
skill koa:mener-un-chantier).

Une étude relit une carte avant de la construire : ce qu'elle a trouvé (les points P1, P2…, chacun avec son constat, le
choix fait, ce qui est réglé et ce qui attend une réponse), les retours du métier repris, ce qui se constatera à la
livraison. Le compte rendu s'adresse au métier qui a écrit la carte.

Il n'existait aucun gabarit : chaque QG l'écrivait à la main, avec ses polices et ses couleurs. Il prend ici le motif des
pages techniques — celui du suivi et du REX, défini dans livrables.py — et se cite par son identifiant : « ETU-011-1 /
P9 ». Déterministe : mêmes entrées, mêmes octets.

    python3 etude.py <etude.json> --output <dossier>     → <dossier>/etude.html
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from livrables import CAPTURE, carte, compte, h, kpi, page_tech, pied, pilule, sections_numerotees, url_publiee  # noqa: E402

IDENTIFIANT = re.compile(r"[A-Za-z][A-Za-z0-9]{1,9}-[\w.-]{1,40}")
POINT = re.compile(r"[A-Za-z0-9][\w.-]{0,15}")
# La gravité d'un point : fermée, pour que le bandeau compte juste et qu'un « Bloquant » ne passe pas pour un mineur.
GRAVITES = {"bloquant": ("hot", "bloquant"), "important": ("run", "important"), "mineur": ("todo", "mineur")}
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")


def lire_etude(data):
    if not isinstance(data, dict):
        raise ValueError("l'étude doit être un objet JSON")
    if not isinstance(data.get("id"), str) or not IDENTIFIANT.fullmatch(data["id"]):
        raise ValueError("id : l'identifiant de l'étude est obligatoire, au format ETU-011-1")
    if not isinstance(data.get("title"), str) or not data["title"].strip():
        raise ValueError("title : le titre du compte rendu est obligatoire")
    for cle in ("points", "feedback", "acceptance", "screens"):
        valeur = data.setdefault(cle, [])
        if not isinstance(valeur, list) or any(not isinstance(x, dict) for x in valeur):
            raise ValueError(f"{cle} doit être une liste d'objets")
    ids = [p.get("id") for p in data["points"]]
    if any(not isinstance(i, str) or not POINT.fullmatch(i) for i in ids):
        raise ValueError("points : chaque point a un identifiant court (P1, P2…), celui que le métier cite")
    if len(set(ids)) != len(ids):
        raise ValueError("points : identifiant en double")
    for p in data["points"]:
        if p.get("severity", "") not in ("", *GRAVITES):
            raise ValueError(f"{p['id']} : severity « {p['severity']} » inconnue — {', '.join(GRAVITES)}, ou rien")
        if not isinstance(p.setdefault("tickets", []), list):
            raise ValueError(f"{p['id']} : tickets doit être une liste")
    for e in data["screens"]:
        if not CAPTURE.fullmatch(str(e.get("file", ""))):
            raise ValueError('screens : un objet {"file": "captures/<nom>.png", "caption": …}, publié avec la page')
    gabarit = data.get("tickets_url")
    if gabarit and (not isinstance(gabarit, str) or not gabarit.startswith("https://") or "{ticket}" not in gabarit):
        raise ValueError("tickets_url : une adresse https qui porte {ticket}, ou rien")
    return data


def date_longue(valeur):
    """« 2026-12-09 » → « 9 décembre 2026 » ; une date déjà écrite en toutes lettres passe telle quelle."""
    try:
        jour = datetime.date.fromisoformat(str(valeur))
    except ValueError:
        return str(valeur or "")
    return f"{jour.day} {MOIS[jour.month - 1]} {jour.year}"


def ticket(numero, gabarit):
    numero = str(numero)
    if gabarit and re.fullmatch(r"[\w.-]{1,40}", numero):
        return f'<a class="tk" href="{h(gabarit.replace("{ticket}", numero))}">{h(numero)}</a>'
    return f'<span class="tk">{h(numero)}</span>'


def carte_point(p, gabarit):
    ton, libelle = GRAVITES.get(p.get("severity"), ("todo", ""))
    tickets = "".join(ticket(t, gabarit) for t in p["tickets"])
    return carte(p["id"], h(p.get("title")) or "Sans titre", [pilule(p.get("nature")), pilule(libelle, ton)],
                 [("Constat", h(p.get("finding")), ""), ("Choix", h(p.get("choice")), "fort"),
                  ("Réglé", h(p.get("settled")), "regle"), ("Attendu", h(p.get("expected")), "attendu"),
                  ("Tickets", f'<span class="tickets">{tickets}</span>' if tickets else "", "")])


def compte_rendu(data):
    data = lire_etude(data)
    ref, gabarit = data["id"], data.get("tickets_url")
    points = data["points"]
    par_gravite = {g: [p for p in points if p.get("severity") == g] for g in GRAVITES}
    attendus = [p for p in points if p.get("expected")]
    carte_ = data.get("card") if isinstance(data.get("card"), dict) else {}
    carte_ref = " ".join(x for x in (str(carte_.get("id") or ""), str(carte_.get("name") or "")) if x)

    # Les bloquants et les importants se lisent d'emblée ; les mineurs se déplient.
    ouverts = [p for p in points if p.get("severity") != "mineur"]
    cartes = "".join(carte_point(p, gabarit) for p in ouverts)
    mineurs = "Le point mineur" if len(par_gravite["mineur"]) == 1 else f"Les {len(par_gravite['mineur'])} points mineurs"
    if par_gravite["mineur"]:
        cartes += (f'<details class="replis"><summary>{mineurs}</summary><div class="cartes">'
                   + "".join(carte_point(p, gabarit) for p in par_gravite["mineur"]) + "</div></details>")
    section_points = ((f'<p class="meta">Dans une remarque, citez l’étude et le point : « {h(ref)} / {h(points[0]["id"])} ». '
                       "Rien n’est arrêté en attendant une réponse : le choix décrit s’applique tant que le métier ne dit pas "
                       f'autre chose.</p><div class="cartes">{cartes}</div>') if points else "")

    retours = data["feedback"]
    section_retours = ('<div class="cadre"><table class="serre"><thead><tr><th>Votre ticket</th><th>Votre demande</th>'
                       "<th>Ce que l’étude a vérifié</th><th>Où</th><th>Repris dans</th></tr></thead><tbody>"
                       + "".join(f'<tr><td>{ticket(r.get("ticket"), gabarit) if r.get("ticket") else "—"}</td>'
                                 f'<td>{h(r.get("request"))}</td><td>{h(r.get("checked"))}</td><td>{pilule(r.get("where"), "run")}</td>'
                                 f'<td>{ticket(r.get("taken_into"), gabarit) if r.get("taken_into") else "—"}</td></tr>'
                                 for r in retours) + "</tbody></table></div>") if retours else ""
    constats = data["acceptance"]
    section_constats = ('<div class="cadre"><table class="serre"><thead><tr><th>#</th><th>Ce qui se constatera</th>'
                        "<th>Critère</th></tr></thead><tbody>"
                        + "".join(f'<tr><td class="num">{i}</td><td>{h(c.get("text"))}</td><td class="mono">{h(c.get("criterion")) or "—"}</td></tr>'
                                  for i, c in enumerate(constats, 1)) + "</tbody></table></div>") if constats else ""
    ecrans = "".join(f'<figure><img src="{h(e["file"])}" alt="{h(e.get("caption"))}" loading="lazy">'
                     f'<figcaption>{h(e.get("caption"))}</figcaption></figure>' for e in data["screens"])
    reponses = "".join(f'<div class="carte"><div class="carte-tete"><a class="id" href="#{h(p["id"])}">{h(p["id"])}</a>'
                       f'{pilule("attend le métier", "run")}</div><p style="margin:0;font-weight:600">{h(p["expected"])}</p>'
                       + (f'<p class="meta">{h(p.get("title"))}</p>' if p.get("title") else "") + "</div>" for p in attendus)

    sommaire, sections = sections_numerotees([
        ("points", "Points détectés, et comment on les comble", section_points),
        ("retours", h(data.get("feedback_title") or "Vos retours"), section_retours),
        ("constat", "Ce qui se constatera à la livraison", section_constats),
        ("ecrans", "Les écrans", f'<div class="ecrans">{ecrans}</div>' if ecrans else ""),
        ("reponses", "Vos réponses attendues", f'<div class="colonnes">{reponses}</div>' if reponses else ""),
    ])
    contexte = " · ".join(h(x) for x in (date_longue(data.get("date")), f"carte {carte_ref}" if carte_ref else "",
                                         carte_.get("version")) if x)
    bande = (f'<div class="bande"><span class="ref">{h(ref)}</span><span>Compte rendu d’étude</span>'
             + (f'<span class="note">{contexte}</span>' if contexte else "")
             + (f'<span class="freres">{h(data["audience"])}</span>' if data.get("audience") else "") + "</div>")
    if attendus:
        bande += (f'<div class="bande question"><b>{compte(len(attendus), "point attend", "points attendent")} votre réponse</b>'
                  + "".join(f'<a href="#reponses">{h(p["id"])} · {h(p.get("title"))}</a>' for p in attendus) + "</div>")
    verdict = f" · {h(data['verdict'])}" if data.get("verdict") else ""
    entete = (f'<header><div class="eyebrow">Compte rendu d’étude{verdict}</div><h1>{h(data["title"])}</h1>'
              + (f'<p class="chapeau">{h(data["summary"])}</p>' if data.get("summary") else "") + "</header>")
    repris = sum(1 for r in retours if r.get("taken_into"))
    nb_tickets = data.get("tickets") if isinstance(data.get("tickets"), int) else len({t for p in points for t in p["tickets"]})
    cases = [kpi("Bloquants", len(par_gravite["bloquant"]), ton="hot" if par_gravite["bloquant"] else ""),
             kpi("Importants", len(par_gravite["important"]), ton="run" if par_gravite["important"] else ""),
             kpi("Mineurs", len(par_gravite["mineur"])),
             kpi("Attendent le métier", len(attendus), ton="run" if attendus else "ok"),
             kpi("Tickets", nb_tickets)]
    if retours:
        cases.append(kpi("Retours repris", f"{repris} / {len(retours)}", ton="ok" if repris == len(retours) else "run"))
    bandeau = '<div class="bandeau">' + "".join(cases) + "</div>"
    url = url_publiee(data.get("url"))
    return page_tech(f"{h(ref)} — {h(data['title'])}", bande + entete + bandeau + sommaire + sections +
                     pied(ref, "Compte rendu d’étude", f"carte {h(carte_ref)}" if carte_ref else "",
                          f'<a href="{h(url)}">adresse de publication</a>' if url else "",
                          "rendu par koa-skills depuis etude.json"))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("etude", type=Path, help="etude.json, la source du compte rendu")
    p.add_argument("--output", required=True, type=Path, help="le dossier où écrire etude.html")
    a = p.parse_args(argv)
    try:
        page = compte_rendu(json.loads(a.etude.read_text(encoding="utf-8")))
        a.output.mkdir(parents=True, exist_ok=True)
        with (a.output / "etude.html").open("w", encoding="utf-8", newline="\n") as fichier:
            fichier.write(page)
        print(json.dumps({"documents": ["etude.html"]}))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as e:
        print(json.dumps({"erreur": str(e)}, ensure_ascii=False))
        sys.exit(2)


if __name__ == "__main__":
    main()
