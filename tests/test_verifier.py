"""Un motif de fuite qui n'attrape rien protège moins que pas de motif : il rassure."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "outils"))
import verifier  # noqa: E402


class MotifsDeFuite(unittest.TestCase):
    def attrape(self, texte):
        return [quoi for motif, quoi in verifier.FUITES
                for m in re.finditer(motif, texte) if not verifier.FAUX_POSITIFS.match(m.group(0))]

    def test_chaque_motif_attrape_ce_qu_il_vise(self):
        self.assertIn("chemin personnel", self.attrape("voir /home/alice/projet"))
        self.assertIn("chemin personnel", self.attrape(r"C:\Users\alice\x"))
        self.assertIn("jeton", self.attrape("export GH_TOKEN=ghp_abcdefgh12345678"))
        self.assertIn("adresse électronique", self.attrape("écrire à alice@example.com"))
        self.assertIn("format d'un autre outil", self.attrape("lire AGENTS.md"))

    def test_l_adresse_d_un_plugin_n_est_pas_une_fuite(self):
        self.assertEqual(self.attrape("claude plugin install garde-fous@koa-skills"), [])

    def test_un_paquet_epingle_n_est_pas_une_fuite_mais_une_adresse_l_est_toujours(self):
        self.assertEqual(self.attrape("https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.esm.min.mjs"), [])
        self.assertIn("adresse électronique", self.attrape("écrire à alice@exemple.fr ou bob@11.4.fr"))

    def test_une_description_dit_quand_se_declencher(self):
        self.assertTrue(verifier.DECLENCHEUR.search("DevOps — quand : un service arrêté."))
        self.assertTrue(verifier.DECLENCHEUR.search("Rituel de fin de session. Par /koa:clore."))
        # Un objectif n'est pas un déclencheur : c'était le défaut des descriptions de la 0.3.0.
        self.assertIsNone(verifier.DECLENCHEUR.search("Objectif : un pipeline qui bloque ce qu'il doit."))

    def test_l_epinglage_se_lit_sur_une_ligne_comme_sur_plusieurs(self):
        une = '{ "source": "github", "repo": "Happykiller/koa-skills", "ref": "v0.4.0" }'
        plusieurs = '"repo": "Happykiller/koa-skills",\n      "ref": "v0.4.0"'
        self.assertEqual([m.group(1) for m in verifier.EPINGLAGE.finditer(une + plusieurs)], ["v0.4.0", "v0.4.0"])

    def test_l_epinglage_se_lit_aussi_dans_la_commande_d_ajout(self):
        commande = "`claude plugin marketplace add https://github.com/Happykiller/koa-skills.git#v0.4.0`"
        self.assertEqual([m.group(2) for m in verifier.EPINGLAGE.finditer(commande)], ["v0.4.0"])
        self.assertIsNone(verifier.AJOUT_NU.search(commande))

    def test_l_ajout_par_owner_repo_est_une_faute(self):
        self.assertTrue(verifier.AJOUT_NU.search("claude plugin marketplace add Happykiller/koa-skills\n"))
        self.assertTrue(verifier.AJOUT_NU.search("(`claude plugin marketplace add Happykiller/koa-skills`, puis"))

    def test_un_agent_sans_modele_sans_effort_ou_sans_outils_est_une_faute(self):
        entete = 'name: lecteur\ndescription: "Quand : une lecture."\n'
        complet = f"---\n{entete}tools: Read\nmodel: sonnet\neffort: low\n---\ncorps\n"
        self.assertEqual(verifier.fautes_agent("p", "lecteur", complet), [])
        for texte, attendu in (
            (f"---\n{entete}tools: Read\neffort: low\n---\ncorps\n", "model"),
            (f"---\n{entete}tools: Read\nmodel: inherit\neffort: low\n---\ncorps\n", "model"),
            (f"---\n{entete}tools: Read\nmodel: sonnet\n---\ncorps\n", "effort"),
            (f"---\n{entete}model: sonnet\neffort: low\n---\ncorps\n", "tools"),
        ):
            fautes = verifier.fautes_agent("p", "lecteur", texte)
            self.assertEqual(len(fautes), 1, fautes)
            self.assertIn(attendu, fautes[0])

    def test_un_agent_doit_porter_le_nom_de_son_fichier(self):
        texte = '---\nname: autre\ndescription: "Quand : une lecture."\ntools: Read\nmodel: sonnet\neffort: low\n---\ncorps\n'
        self.assertIn("différent du fichier", verifier.fautes_agent("p", "lecteur", texte)[0])

    def test_le_catalogue_porte_les_agents_que_les_livres_citent(self):
        self.assertIn("agent koa:explorateur", verifier.catalogue().split("\n"))

    def test_le_depot_est_propre(self):
        self.assertEqual(verifier.verifier(), [])


if __name__ == "__main__":
    unittest.main()
