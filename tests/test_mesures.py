"""Les mesures d'une revue de service : ce qui n'a pas été mesuré ne passe jamais pour bon, et rien de secret ne sort."""
import contextlib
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
