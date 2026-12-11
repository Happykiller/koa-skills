"""Le compte rendu d'étude : un gabarit pour ce que chaque QG écrivait à la main, dans le motif du suivi et du REX."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
SCRIPT = RACINE / "plugins" / "koa" / "scripts" / "etude.py"
MODELE = RACINE / "plugins" / "koa" / "skills" / "mener-un-chantier" / "etude.modele.json"
sys.path.insert(0, str(SCRIPT.parent))
from etude import compte_rendu  # noqa: E402
from livrables import STYLE_TECH  # noqa: E402


class CompteRenduDEtude(unittest.TestCase):
    def setUp(self):
        self.etude = json.loads(MODELE.read_text(encoding="utf-8"))
        self.page = compte_rendu(copy.deepcopy(self.etude))

    def test_le_modele_se_rend_dans_le_motif_technique(self):
        self.assertIn(STYLE_TECH, self.page)
        self.assertIn("<title>ETU-001-1 — Connexion : ce que l&#x27;étude a trouvé", self.page)
        self.assertIn('<span class="ref">ETU-001-1</span><span>Compte rendu d’étude</span>', self.page)
        self.assertIn("18 novembre 2026 · carte AR-12 Se connecter · version du 17/11", self.page)

    def test_ce_qui_attend_le_metier_se_dit_en_tete_et_en_fin(self):
        self.assertIn('<div class="bande question"><b>1 point attend votre réponse</b>', self.page)
        self.assertLess(self.page.index("bande question"), self.page.index("<header>"))
        self.assertIn('<section id="reponses">', self.page)
        self.assertIn('<dt>Attendu</dt><dd class="attendu">Un quart d&#x27;heure vous convient-il', self.page)

    def test_les_points_mineurs_se_deplient(self):
        replis = self.page[self.page.index('<details class="replis">'):]
        self.assertIn("<summary>Le point mineur</summary>", replis)
        self.assertIn('id="P2"', replis)
        self.assertNotIn('id="P1"', replis)
        self.assertIn('<span class="pill run">important</span>', self.page)

    def test_un_ticket_est_un_lien_quand_l_adresse_est_connue(self):
        self.assertIn('<a class="tk" href="https://suivi.example.org/browse/APP-41">APP-41</a>', self.page)
        sans = dict(copy.deepcopy(self.etude), tickets_url="")
        self.assertIn('<span class="tk">APP-41</span>', compte_rendu(sans))

    def test_le_bandeau_compte_les_points(self):
        self.assertIn("<span>Importants</span><b class=\"run\">1</b>", self.page)
        self.assertIn("<span>Retours repris</span><b class=\"ok\">1 / 1</b>", self.page)
        self.assertIn('<img src="captures/connexion.png"', self.page)

    def test_tout_s_echappe(self):
        etude = copy.deepcopy(self.etude)
        etude["points"][0]["title"] = "<script>alert(1)</script>"
        self.assertNotIn("<script>alert", compte_rendu(etude))

    def test_une_source_mal_formee_se_refuse(self):
        for champ, valeur in (("id", "étude 11"), ("tickets_url", "https://suivi/sans-ticket"),
                              ("screens", [{"file": "../secret.png"}])):
            with self.subTest(champ=champ), self.assertRaises(ValueError):
                compte_rendu(dict(copy.deepcopy(self.etude), **{champ: valeur}))
        etude = copy.deepcopy(self.etude)
        etude["points"][0]["severity"] = "Bloquant"
        with self.assertRaises(ValueError):
            compte_rendu(etude)

    def test_deterministe(self):
        self.assertEqual(self.page, compte_rendu(copy.deepcopy(self.etude)))

    def test_la_ligne_de_commande_ecrit_etude_html(self):
        with tempfile.TemporaryDirectory() as d:
            rendu = subprocess.run([sys.executable, str(SCRIPT), str(MODELE), "--output", d], capture_output=True, text=True)
            self.assertEqual(rendu.returncode, 0, rendu.stdout + rendu.stderr)
            self.assertEqual(json.loads(rendu.stdout), {"documents": ["etude.html"]})
            self.assertTrue((Path(d) / "etude.html").is_file())


if __name__ == "__main__":
    unittest.main()
