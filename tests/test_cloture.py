"""Le script de /koa:clore : ce qu'il dit vide doit l'être, puisqu'il dispense l'agent des étapes suivantes."""
import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "plugins", "koa", "scripts", "cloture.sh")
SH = shutil.which("sh")


def git(dossier, *arguments):
    subprocess.run(["git", "-C", dossier, *arguments], check=True, capture_output=True)


@unittest.skipUnless(SH, "sh introuvable")
class Cloture(unittest.TestCase):
    def setUp(self):
        self.foyer = tempfile.mkdtemp(prefix="koa-cloture-")
        self.addCleanup(shutil.rmtree, self.foyer, ignore_errors=True)
        self.depot = os.path.join(self.foyer, "depot")
        self.amont = os.path.join(self.foyer, ".amont.git")
        subprocess.run(["git", "init", "-q", "--bare", self.amont], check=True)
        subprocess.run(["git", "init", "-q", self.depot], check=True)
        for cle, valeur in (("user.email", "koa"), ("user.name", "koa")):
            git(self.depot, "config", cle, valeur)
        self.ecrire("a.txt")
        git(self.depot, "add", ".")
        git(self.depot, "commit", "-qm", "base")
        git(self.depot, "remote", "add", "origin", self.amont)
        git(self.depot, "push", "-q", "-u", "origin", "HEAD")

    def ecrire(self, nom):
        with open(os.path.join(self.depot, nom), "w", encoding="utf-8") as f:
            f.write("x\n")

    def commettre(self, nom):
        self.ecrire(nom)
        git(self.depot, "add", ".")
        git(self.depot, "commit", "-qm", nom)

    def lancer(self, action, *dossiers, **env):
        environnement = dict(os.environ, HOME=self.foyer, KOA_CLUSTER="cluster-a", KOA_QG="", **env)
        return subprocess.run([SH, SCRIPT, action, *dossiers], capture_output=True, encoding="utf-8", env=environnement)

    def test_un_depot_propre_et_pousse_donne_un_perimetre_vide(self):
        r = self.lancer("recenser")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("cluster=cluster-a", r.stdout)
        self.assertIn("Périmètre : vide", r.stdout)

    def test_un_fichier_modifie_entre_au_perimetre(self):
        self.ecrire("b.txt")
        r = self.lancer("recenser")
        self.assertIn("modifié : ", r.stdout)
        self.assertNotIn("Périmètre : vide", r.stdout)

    def test_un_commit_non_pousse_entre_au_perimetre(self):
        self.ecrire("b.txt")
        git(self.depot, "add", ".")
        git(self.depot, "commit", "-qm", "suite")
        r = self.lancer("recenser")
        self.assertIn("non poussé : ", r.stdout)
        self.assertIn("(1 commit(s))", r.stdout)
        self.assertNotIn("Périmètre : vide", r.stdout)

    def test_un_depot_absent_de_la_carte_du_qg_se_signale(self):
        qg = os.path.join(self.foyer, "qg")
        os.makedirs(qg)
        with open(os.path.join(qg, "CLAUDE.md"), "w", encoding="utf-8") as f:
            f.write("La carte : aucun dépôt.\n")
        environnement = dict(os.environ, HOME=self.foyer, KOA_QG=qg)
        r = subprocess.run([SH, SCRIPT, "recenser"], capture_output=True, encoding="utf-8", env=environnement)
        self.assertIn("hors de la carte du QG : ", r.stdout)

    def test_verifier_sort_en_echec_sur_un_depot_sale(self):
        self.assertEqual(self.lancer("verifier").returncode, 0)
        self.ecrire("b.txt")
        r = self.lancer("verifier")
        self.assertEqual(r.returncode, 1)
        self.assertIn("SALE", r.stdout)

    def test_verifier_sort_en_echec_sur_un_commit_non_pousse(self):
        self.ecrire("b.txt")
        git(self.depot, "add", ".")
        git(self.depot, "commit", "-qm", "suite")
        r = self.lancer("verifier")
        self.assertEqual(r.returncode, 1)
        self.assertIn("retard/avance : 0/1", r.stdout)

    def test_une_branche_neuve_jamais_poussee_entre_au_perimetre(self):
        git(self.depot, "switch", "-q", "-c", "travail")
        self.assertIn("Périmètre : vide", self.lancer("recenser").stdout)
        self.commettre("b.txt")
        r = self.lancer("recenser")
        self.assertIn("non poussé : ", r.stdout)
        self.assertNotIn("Périmètre : vide", r.stdout)
        v = self.lancer("verifier")
        self.assertEqual(v.returncode, 1)
        self.assertIn("1 commit(s) jamais poussé(s)", v.stdout)

    def test_une_autre_branche_jamais_poussee_se_dit_sans_faire_echouer_la_verification(self):
        git(self.depot, "switch", "-q", "-c", "travail")
        self.commettre("b.txt")
        git(self.depot, "switch", "-q", "-")
        r = self.lancer("recenser")
        self.assertRegex(r.stdout, r"branche absente du distant : .* travail \(1 commit\(s\)\)")
        self.assertNotIn("Périmètre : vide", r.stdout)
        v = self.lancer("verifier")
        self.assertEqual(v.returncode, 0, v.stdout)
        self.assertIn("branche absente du distant : travail", v.stdout)

    def test_une_branche_poussee_sans_amont_n_est_pas_un_reste(self):
        git(self.depot, "switch", "-q", "-c", "capitalisation/tech")
        self.commettre("b.txt")
        git(self.depot, "push", "-q", "origin", "HEAD")
        self.assertIn("Périmètre : vide", self.lancer("recenser").stdout)

    def test_un_dossier_nomme_borne_le_recensement(self):
        self.ecrire("b.txt")
        ailleurs = os.path.join(self.foyer, "un autre")
        os.makedirs(ailleurs)
        self.assertIn("Périmètre : vide", self.lancer("recenser", ailleurs).stdout)
        self.assertIn("modifié : ", self.lancer("recenser", ailleurs, self.depot).stdout)
        self.assertEqual(self.lancer("verifier", self.depot).returncode, 1)

    def test_un_depot_dont_le_chemin_porte_un_espace_est_vu(self):
        espace = os.path.join(self.foyer, "mon depot")
        os.rename(self.depot, espace)
        self.depot = espace
        self.ecrire("b.txt")
        self.assertIn("mon depot", self.lancer("recenser").stdout)

    def test_un_dossier_introuvable_est_refuse(self):
        r = self.lancer("recenser", os.path.join(self.foyer, "absent"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("introuvable", r.stderr)

    def test_la_synchro_se_trouve_et_le_rituel_ne_se_trouve_pas_lui_meme(self):
        for nom in ("sync-fixtures", "cloture"):
            d = os.path.join(self.depot, ".claude", "skills", nom)
            os.makedirs(d)
            with open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8") as f:
                f.write(f"---\nname: {nom}\ndescription: lance la synchro\n---\n")
        for dossiers in ((), (self.depot,)):
            sortie = self.lancer("recenser", *dossiers).stdout
            self.assertRegex(sortie, r"synchro : .*sync-fixtures")
            self.assertNotRegex(sortie, r"cloture/SKILL\.md")

    def test_une_synchro_a_lancer_n_est_pas_un_perimetre_vide(self):
        d = os.path.join(self.depot, ".claude", "skills", "sync-fixtures")
        os.makedirs(d)
        with open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: sync-fixtures\n---\n")
        git(self.depot, "add", ".")
        git(self.depot, "commit", "-qm", "synchro")
        git(self.depot, "push", "-q")
        self.assertNotIn("Périmètre : vide", self.lancer("recenser").stdout)

    def test_un_depot_que_git_ne_lit_pas_ne_passe_pas_pour_propre(self):
        casse = os.path.join(self.foyer, "casse")
        os.makedirs(casse)
        with open(os.path.join(casse, ".git"), "w", encoding="utf-8") as f:
            f.write("gitdir: /nulle/part\n")
        self.assertNotIn("Périmètre : vide", self.lancer("recenser").stdout)
        v = self.lancer("verifier")
        self.assertEqual(v.returncode, 1)
        self.assertIn("illisible", v.stdout)

    def test_une_fusion_en_plan_ne_passe_pas_pour_propre(self):
        tete = subprocess.run(["git", "-C", self.depot, "rev-parse", "HEAD"], capture_output=True, encoding="utf-8").stdout
        with open(os.path.join(self.depot, ".git", "MERGE_HEAD"), "w", encoding="utf-8", newline="") as f:
            f.write(tete)
        self.assertNotIn("Périmètre : vide", self.lancer("recenser").stdout)
        v = self.lancer("verifier")
        self.assertEqual(v.returncode, 1)
        self.assertIn("opération en cours (MERGE_HEAD)", v.stdout)

    def test_le_script_n_ecrit_rien(self):
        avant = subprocess.run(["git", "-C", self.depot, "status", "--porcelain"], capture_output=True, encoding="utf-8").stdout
        self.lancer("recenser")
        self.lancer("verifier")
        apres = subprocess.run(["git", "-C", self.depot, "status", "--porcelain"], capture_output=True, encoding="utf-8").stdout
        self.assertEqual(avant, apres)

    def test_une_action_inconnue_est_refusee(self):
        self.assertEqual(self.lancer("nettoyer").returncode, 2)


if __name__ == "__main__":
    unittest.main()
