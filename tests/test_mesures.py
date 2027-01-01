"""Les mesures d'une revue de service : ce qui n'a pas été mesuré ne passe jamais pour bon, et rien de secret ne sort."""
import contextlib
import datetime
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
SKILL = RACINE / "plugins" / "koa" / "skills" / "revue"
sys.path.insert(0, str(RACINE / "plugins" / "koa" / "scripts"))
import mesures  # noqa: E402


class Serveur(BaseHTTPRequestHandler):
    def do_GET(self):
        corps = b"<p>" + b"a" * 3000 + b"</p>"
        self.send_response(500 if self.path.startswith("/casse") else 200)
        self.send_header("Content-Type", "text/html")
        self.send_header("X-Powered-By", "Express")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        self.wfile.write(corps)

    def log_message(self, *_):
        pass


def par_nom(liste):
    return {m["nom"].split(" / ")[-1]: m for m in liste}


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.serveur = HTTPServer(("127.0.0.1", 0), Serveur)
        cls.adresse = f"http://127.0.0.1:{cls.serveur.server_port}"
        threading.Thread(target=cls.serveur.serve_forever, daemon=True).start()
        mesures.PAUSE = 0

    @classmethod
    def tearDownClass(cls):
        cls.serveur.shutdown()
        cls.serveur.server_close()

    def test_une_page_nue_montre_ce_qui_lui_manque(self):
        m = par_nom(mesures.http(self.adresse + "/", "x", 3, {}))
        self.assertEqual("mauvais", m["compression absente"]["etat"])
        self.assertEqual("mauvais", m["en-têtes de sécurité absents"]["etat"])
        self.assertNotIn("strict-transport-security", m["en-têtes de sécurité absents"]["note"], "sans objet en http")
        self.assertIn("Express", m["en-têtes bavards"]["note"])
        self.assertEqual("x-frame-options (valeurs différentes)", m["en-têtes de sécurité en double"]["note"])
        self.assertEqual("bon", m["échecs"]["etat"])

    def test_une_erreur_du_serveur_compte_comme_un_echec(self):
        m = par_nom(mesures.http(self.adresse + "/casse", "x", 2, {}))
        self.assertEqual(100, m["échecs"]["valeur"])

    def test_un_service_injoignable_n_est_pas_mesure_et_n_est_pas_bon(self):
        m = mesures.http("http://127.0.0.1:9/", "x", 2, {}, delai=1)
        self.assertEqual(["pas mesuré"], [x["etat"] for x in m])

    def test_les_parametres_d_une_adresse_ne_s_ecrivent_pas(self):
        texte = json.dumps(mesures.http(self.adresse + "/?jeton=abcdef123", "x", 1, {}))
        self.assertNotIn("abcdef123", texte)

    def test_le_nombre_de_requetes_est_plafonne(self):
        m = par_nom(mesures.http(self.adresse + "/", "x", 100000, {}))
        self.assertIn(f"{mesures.PLAFOND_REQUETES} requêtes", m["p50"]["note"])

    def test_un_entete_dont_la_variable_est_vide_arrete_au_lieu_de_mesurer_un_refus(self):
        with self.assertRaises(SystemExit):
            mesures.main(["http", self.adresse, "--nom", "x", "--entete-env", "Authorization=VARIABLE_ABSENTE"])


class Docs(unittest.TestCase):
    def depot(self, pages):
        d = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        for nom, texte in pages.items():
            (d / nom).parent.mkdir(parents=True, exist_ok=True)
            (d / nom).write_text(texte, encoding="utf-8")
        return d

    def test_une_page_sans_index_un_lien_mort_et_une_recopie_se_voient(self):
        redite = "Une règle assez longue pour que deux pages ne la portent pas par hasard, " * 3
        d = self.depot({
            "CLAUDE.md": "Voir la [KB](docs/KB/README.md).",
            "README.md": "# P\n[perdu](absent.md)\n`[exemple](rien.md)`\n```\n[code](rien.md)\n```\n[site](https://exemple.org/x.md)",
            "docs/KB/README.md": "[a](a.md)",
            "docs/KB/a.md": redite,
            "docs/KB/b.md": "# B\n\n" + redite + "\n\nÀ COMPLÉTER",
        })
        liste, details = mesures.docs(d)
        m = par_nom(liste)
        self.assertEqual(1, m["liens morts"]["valeur"], details)
        self.assertIn("[liens morts] README.md -> absent.md", details)
        self.assertEqual(1, m["pages de KB hors d'atteinte depuis CLAUDE.md ou un README"]["valeur"])
        self.assertIn("[pages de KB hors d'atteinte depuis CLAUDE.md ou un README] docs/KB/b.md", details)
        self.assertEqual(1, m["paragraphes recopiés entre pages tenues"]["valeur"])
        self.assertEqual(1, m["trous de KB à compléter"]["valeur"])
        self.assertEqual("pas mesuré", m["plus long trou de HISTORY.md"]["etat"])

    def test_ce_qui_se_charge_d_office_compte_les_imports_meme_en_rond(self):
        d = self.depot({"CLAUDE.md": "@regles.md\n`@exemple.md`", "regles.md": "@CLAUDE.md " + "a" * 2048, "exemple.md": "b" * 9000})
        charge = par_nom(mesures.docs(d)[0])["chargé à chaque session"]
        self.assertIn("2 fichier(s)", charge["note"])
        self.assertLess(charge["valeur"], 3)

    def test_ce_qui_manque_n_est_pas_bon(self):
        m = par_nom(mesures.docs(self.depot({"autre.md": "# P"}))[0])
        self.assertEqual("pas mesuré", m["lignes de CLAUDE.md"]["etat"])
        self.assertEqual("pas mesuré", m["pages de KB"]["etat"])
        self.assertEqual("mauvais", m["README absent"]["etat"])

    def test_hors_de_git_rien_n_est_mesure(self):
        ancien, mesures.git = mesures.git, lambda *_: None
        self.addCleanup(setattr, mesures, "git", ancien)
        self.assertEqual(["pas mesuré"], [x["etat"] for x in mesures.docs(".")[0]])

    def test_les_liens_d_un_modele_ne_sont_pas_morts(self):
        m = par_nom(mesures.docs(self.depot({"modeles/page.md": "[kb](docs/KB/README.md)"}))[0])
        self.assertEqual(0, m["liens morts"]["valeur"])

    def test_une_page_publiee_ailleurs_se_declare(self):
        d = self.depot({"vitrine/LISEZMOI.md": "[x](assets/x.png)"})
        self.assertEqual(1, par_nom(mesures.docs(d)[0])["liens morts"]["valeur"])
        self.assertEqual(0, par_nom(mesures.docs(d, ailleurs=["vitrine/*.md"])[0])["liens morts"]["valeur"])

    def test_une_ligne_recente_ne_cache_pas_un_trou_d_historique(self):
        j = lambda *n: [datetime.date(2026, 12, x) for x in n]  # noqa: E731
        self.assertEqual((9, *j(17, 26)), mesures.plus_long_trou(j(1, 17, 26, 27), j(20, 27)))
        self.assertEqual(0, mesures.plus_long_trou(j(1, 27), j(27))[0], "sans commit entre les deux, rien ne manquait")
        self.assertEqual((10, *j(10, 20)), mesures.plus_long_trou(j(10), j(15, 20)), "la fin compte aussi")
        self.assertIsNone(mesures.plus_long_trou([], j(1)))

    def test_un_index_qui_date_mal_sa_page_et_un_caractere_avale_se_voient(self):
        d = self.depot({"docs/KB/README.md": "| [a](a.md) | quoi | 2026-10-15 |\n| [b](b.md) | quoi | 2026-10-16 |",
                        "docs/KB/a.md": "---\nmaj: 2026-12-27\n---\nC:" + chr(7) + "gent", "docs/KB/b.md": "---\nmaj: 2026-10-16\n---"})
        m = par_nom(mesures.docs(d)[0])
        self.assertEqual(1, m["dates d'index qui contredisent la page"]["valeur"])
        self.assertEqual(1, m["pages avec un caractère de contrôle"]["valeur"])

    def test_un_recit_qui_se_repete_ne_compte_pas_contre_les_pages_tenues(self):
        m = par_nom(mesures.docs(self.depot({"notes/1.md": "mot " * 60, "notes/2.md": "mot " * 60}))[0])
        self.assertEqual(0, m["paragraphes recopiés entre pages tenues"]["valeur"])
        self.assertEqual(1, m["paragraphes répétés ailleurs"]["valeur"])

    def test_une_fin_de_mois_est_une_date_et_une_coquille_non(self):
        self.assertEqual(["2026-12-31"], [str(j) for j in mesures.jours("2026-12-31, 2026-02-31")])


class Journaux(unittest.TestCase):
    def test_les_memes_erreurs_se_regroupent(self):
        lignes = [f"2026-12-31T10:00:0{i}Z ERROR commande {i} introuvable en {i}00 ms" for i in range(5)] + ["INFO ok"]
        m, signatures = mesures.journaux(lignes, 10)
        self.assertEqual(5, par_nom(m)["erreurs"]["valeur"])
        self.assertEqual([("<date> ERROR commande <n> introuvable en <n> ms", 5)], signatures)

    def test_rien_de_secret_ne_sort(self):
        ligne = ('ERROR login user=jean.dupont' + '@' + 'exemple.fr password="hunter22" authorization: Bearer abcdefgh12345 '
                 'jeton eyJhbGciOi.eyJzdWIiOiIx.c2lnbmF0dXJl de 10.1.2.3 cle a1B2c3D4e5F6g7H8i9J0k1 https://x.fr/r?code=zorglub')
        m, signatures = mesures.journaux([ligne], 5)
        for secret in ("jean.dupont", "hunter22", "abcdefgh12345", "eyJ", "10.1.2.3", "a1B2c3", "zorglub"):
            self.assertNotIn(secret, signatures[0][0])
        self.assertEqual("mauvais", par_nom(m)["lignes qui semblent porter un secret"]["etat"])

    def test_un_secret_deja_masque_n_alerte_pas(self):
        m, _ = mesures.journaux(['INFO password=*** token=<masqué>', '{"password":null}'], 5)
        self.assertEqual(0, par_nom(m)["lignes qui semblent porter un secret"]["valeur"])

    def test_un_journal_vide_n_est_pas_un_journal_sans_erreur(self):
        m, _ = mesures.journaux(["", "\n"], 5)
        self.assertEqual("pas mesuré", m[0]["etat"])


class Comparer(unittest.TestCase):
    def verdict(self, avant, apres, seuil=100):
        f = lambda v: {"mesures": [mesures.mesure("x", v, "ms", seuil)]}  # noqa: E731
        return mesures.comparer(f(avant), f(apres)).splitlines()[-1]

    def test_les_verdicts(self):
        self.assertIn("progresse", self.verdict(200, 100))
        self.assertIn("recule", self.verdict(100, 200))
        self.assertIn("stable", self.verdict(100, 105))
        self.assertIn("pas comparable", self.verdict(100, None))
        self.assertIn("recule", self.verdict(0, 1))

    def test_deux_etendues_qui_se_recouvrent_ne_prouvent_rien(self):
        f = lambda v, e: {"mesures": [{**mesures.mesure("x", v, "ms", 1800), "etendue": e}]}  # noqa: E731
        dernier = lambda a, b: mesures.comparer(a, b).splitlines()[-1]  # noqa: E731
        self.assertIn("stable", dernier(f(1780, [1700, 2900]), f(2824, [1800, 3000])))
        self.assertIn("recule", dernier(f(1780, [1700, 1900]), f(2824, [2700, 3000])))

    def test_sans_seuil_une_baisse_n_est_pas_un_progres(self):
        self.assertIn("en baisse", self.verdict(200, 100, None))


class Fichier(unittest.TestCase):
    def test_une_mesure_refaite_remplace_la_sienne_et_garde_les_autres(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            vers = str(Path(d) / "m.json")
            mesures.ecrire([mesures.mesure("a", 1), mesures.mesure("b", 1)], vers)
            mesures.ecrire([mesures.mesure("a", 2)], vers)
            contenu = json.loads(Path(vers).read_text(encoding="utf-8"))
        self.assertEqual({"a": 2, "b": 1}, {m["nom"]: m["valeur"] for m in contenu["mesures"]})

    def test_la_ligne_de_commande_se_lit_dans_une_console_windows(self):
        r = subprocess.run([sys.executable, str(RACINE / "plugins/koa/scripts/mesures.py"), "journaux", "-"],
                           input="ERROR échec → réseau\n".encode(), capture_output=True, env=None)
        self.assertEqual(0, r.returncode, r.stderr)


class Page(unittest.TestCase):
    """Joué seulement avec Playwright à portée (REVUE_OUTILS) : son absence se dit « sauté », jamais « réussi »."""

    def lancer(self, adresse, env, *plus):
        return subprocess.run(["node", str(RACINE / "plugins/koa/scripts/page.mjs"), adresse, "--nom", "x", "--passages", "1", *plus],
                              capture_output=True, encoding="utf-8", env=env, cwd=tempfile.gettempdir(), timeout=120)

    @unittest.skipUnless(shutil.which("node"), "node absent")
    def test_sans_playwright_rien_n_est_dit_mesure(self):
        r = self.lancer("http://127.0.0.1:9/", {k: v for k, v in os.environ.items() if k != "REVUE_OUTILS"})
        self.assertEqual(3, r.returncode)
        self.assertIn("pas mesuré", r.stderr)

    @unittest.skipUnless(os.environ.get("REVUE_OUTILS") and shutil.which("node"), "REVUE_OUTILS non posé")
    def test_une_page_piegee_montre_ses_defauts(self):
        class Piege(Serveur):
            def do_GET(self):
                self.send_response(200 if self.path == "/" else 404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write("""<html><title>x</title><h3>saut</h3><img src="/absente.png" width="50" height="50"><button style="width:10px;height:10px"></button>
                    <input><div style="width:3000px">large</div><script>console.error('raté')</script></html>""".encode())
        serveur = HTTPServer(("127.0.0.1", 0), Piege)
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as d:
                vers = Path(d) / "m.json"
                r = self.lancer(f"http://127.0.0.1:{serveur.server_port}/", dict(os.environ), "--vers", str(vers))
                self.assertEqual(0, r.returncode, r.stderr)
                m = {x["nom"].removeprefix("page / x / "): x for x in json.loads(vers.read_text(encoding="utf-8"))["mesures"]}
        finally:
            serveur.shutdown()
            serveur.server_close()
        for nom in ("ordinateur / débordement horizontal", "images sans alternative", "boutons et liens sans nom", "champs sans étiquette",
                    "ordinateur / requêtes en échec", "ordinateur / erreurs de console", "défauts de structure"):
            self.assertEqual("mauvais", m[nom]["etat"], nom)


class Skill(unittest.TestCase):
    def test_chaque_axe_du_tableau_a_sa_grille_et_chaque_grille_son_axe(self):
        import re
        texte = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        axes = re.findall(r"^\| `(\w+)` \| \[grilles/(\w+)\.md\]\(grilles/(\w+)\.md\)", texte, re.M)
        self.assertTrue(all(a == b == c for a, b, c in axes))
        self.assertEqual({a for a, *_ in axes}, {f.stem for f in (SKILL / "grilles").glob("*.md")})

    def test_une_revue_rapide_a_ses_points_dans_chaque_grille(self):
        for f in (SKILL / "grilles").glob("*.md"):
            self.assertGreaterEqual(f.read_text(encoding="utf-8").count("◆"), 4, f.name)


if __name__ == "__main__":
    unittest.main()
