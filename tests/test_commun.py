"""Le socle des rituels (commun/) : deux entrées le lisent, et aucune ne doit le perdre ni le recopier."""
import os
import re
import unittest

KOA = os.path.join(os.path.dirname(__file__), "..", "plugins", "koa")
MODELES = os.path.join("skills", "poser-la-memoire", "modeles")
# socle, entrée du cluster, entrée d'un projet seul
PAIRES = [("clore.md", os.path.join("skills", "clore", "SKILL.md"), os.path.join(MODELES, "cloture.md")),
          ("capitaliser.md", os.path.join("skills", "capitaliser", "SKILL.md"), os.path.join(MODELES, "capitalize.md"))]


def lire(*chemin):
    with open(os.path.join(KOA, *chemin), encoding="utf-8") as f:
        return f.read()


class Commun(unittest.TestCase):
    def test_chaque_entree_envoie_au_socle(self):
        for socle, cluster, seul in PAIRES:
            self.assertTrue(lire("commun", socle))
            self.assertIn("${CLAUDE_PLUGIN_ROOT}/commun/" + socle, lire(cluster))
            self.assertIn("(commune/" + socle + ")", lire(seul))

    def test_un_projet_seul_passe_la_main_dans_un_cluster(self):
        for (_, _, seul), skill in zip(PAIRES, ("/koa:clore", "/koa:capitaliser")):
            texte = lire(seul)
            self.assertIn("printenv KOA_QG", texte)
            self.assertIn(skill, texte.split("---")[1])

    def test_le_socle_ne_nomme_aucune_variable_de_plugin(self):
        """Il est lu comme un fichier : Claude Code n'y remplace rien, et une copie n'a pas de plugin."""
        for socle, _, _ in PAIRES:
            self.assertNotRegex(lire("commun", socle), r"CLAUDE_(PLUGIN_ROOT|SKILL_DIR)")

    def test_aucune_ligne_du_socle_n_est_recopiee_dans_une_entree(self):
        """Une règle écrite aux deux endroits diverge : c'est ce que le socle existe pour éviter."""
        for socle, *entrees in PAIRES:
            lignes = {l.strip() for l in lire("commun", socle).splitlines() if len(l.strip()) > 60}
            for entree in entrees:
                communes = lignes & {l.strip() for l in lire(entree).splitlines()}
                self.assertEqual(communes, set(), entree)

    def test_poser_la_memoire_copie_tout_le_socle(self):
        texte = lire("skills", "poser-la-memoire", "SKILL.md")
        for f in os.listdir(os.path.join(KOA, "commun")):
            self.assertIn("${CLAUDE_PLUGIN_ROOT}/commun/" + f, texte)
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/scripts/cloture.sh", texte)

    def test_les_paragraphes_cites_existent(self):
        """Les entrées renvoient au socle par numéro : un § déplacé les ferait mentir en silence."""
        for socle, *entrees in PAIRES:
            titres = set(re.findall(r"^## (\d+)\.", lire("commun", socle), re.M))
            for entree in entrees:
                for n in re.findall(r"§ (\d+)", lire(entree)):
                    self.assertIn(n, titres, entree)


if __name__ == "__main__":
    unittest.main()
