"""Les quatre vues : ce que le journal dit s'y lit sans recopie, et rien de ce qu'il ne dit pas ne s'y invente."""
import copy
import html
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
SCRIPT = RACINE / "plugins" / "koa" / "scripts" / "livrables.py"
MODELE = RACINE / "plugins" / "koa" / "skills" / "mener-un-chantier" / "chantier.modele.json"
sys.path.insert(0, str(SCRIPT.parent))
from livrables import etat, relaie_l_humain, render, signaux, suivre, verdict  # noqa: E402

SHA_A = "a" * 40
SHA_B = "b" * 40


def fait(n, type_, mission, auteur, texte, quand):
    return {"MessageId": n, "Version": 1, "Table": "chantier", "Quand": quand, "Auteur": auteur,
            "Destinataire": "orchestrateur", "Type": type_, "Mission": mission, "Texte": texte}


# Le format exact que sérialise KoA : décalage et sept décimales compris.
JOURNAL = [
    fait(1, "MISSION", "M1", "orchestrateur", "MISSION M1 — l'API", "2026-11-01T10:05:12.1234567+01:00"),
    fait(2, "MISSION", "M1", "orchestrateur", "MISSION M1 — l'API", "2026-11-01T10:05:12.1234567+01:00"),
    fait(3, "MISSION", "M2", "orchestrateur", "MISSION M2 — l'écran", "2026-11-01T10:05:30"),
    fait(4, "RÉSULTAT", "M1", "cluster-a-tech", "RÉSULTAT M1 — fait", "2026-11-01T10:30:00"),
    fait(5, "REVUE", "M1", "cluster-a-tech-2", f"REVUE M1 — ACCEPTÉ, sur {SHA_A}", "2026-11-01T10:40:00"),
    fait(6, "REVUE", "M1", "cluster-a-tech-2", f"REVUE M1 — ACCEPTÉ, sur {SHA_A}", "2026-11-01T10:40:00"),
    fait(7, "REVUE", "M2", "cluster-a-tech", f"REVUE M2 — ACCEPTÉ_AVEC_RÉSERVES, sur {SHA_B}", "2026-11-01T10:50:00"),
    fait(8, "MISSION", "I1", "orchestrateur", "MISSION I1 — rencontre", "2026-11-01T10:55:00"),
    fait(9, "REVUE", "I1", "cluster-a-tech", "REVUE I1 — REFUSÉ, sur " + SHA_B, "2026-11-01T11:10:00"),
    fait(10, "BLOCAGE", "I1", "cluster-a-tech-2", "BLOCAGE I1 — le jeton n'a pas le même nom", "2026-11-01T11:12:00"),
]


# Le format exact que sérialise KoA (CoutsChantier.Resultat).
COUTS = {
    "Missions": {
        "L1": {"Tours": 5, "Entree": 10, "CacheLu": 170_000, "CacheCree": 7_500, "Sortie": 3_800,
               "Modeles": ["claude-haiku-5-5"], "Efforts": ["medium"]},
        "M1": {"Tours": 15, "Entree": 30, "CacheLu": 1_230_000, "CacheCree": 12_500, "Sortie": 6_200,
               "Modeles": ["claude-sonnet-5-5"], "Efforts": ["medium", "high"]},
    },
    "HorsMission": {"Tours": 40, "Entree": 80, "CacheLu": 5_000_000, "CacheCree": 90_000, "Sortie": 30_000,
                    "Modeles": ["claude-sonnet-5-5"], "Efforts": ["medium"]},
    "Total": {"Tours": 60, "Entree": 120, "CacheLu": 6_400_000, "CacheCree": 110_000, "Sortie": 40_000,
              "Modeles": ["claude-haiku-5-5", "claude-sonnet-5-5"], "Efforts": ["medium", "high"]},
    "NonMesures": [],
}


class Livrables(unittest.TestCase):
    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))

    def test_le_modele_livre_avec_la_skill_se_genere(self):
        self.assertEqual(set(render(self.registre)), {"plan.md", "bilan.md", "rex.md", "livraison.md", "livraison.html",
                                                       "rex.html", "suivi.html"})

    def test_les_heures_et_les_etats_viennent_du_journal(self):
        plan = render(self.registre, JOURNAL)["plan.md"]
        self.assertIn("| M1 | 1 | socle | @cluster-a-tech | — | @cluster-a-tech-2 | C1 | acceptée | 45 min | 01/11 10:05 | 01/11 10:40 | 0 h 35 |", plan)
        self.assertIn("**État au** : 01/11 11:12, dernier fait reçu de la Cantina", plan)
        self.assertIn("| I1 | 2 |", plan)
        self.assertIn("| en reprise |", plan)
        self.assertIn("M1 :done, M1, 2026-11-01T10:05, 2026-11-01T10:40", plan)
        # Une mission sans acceptation court jusqu'au dernier fait, pas jusqu'à l'heure de génération.
        self.assertIn("I1 :active, I1, 2026-11-01T10:55, 2026-11-01T11:12", plan)
        self.assertIn("n°10", plan)

    def test_une_preuve_cite_sa_revue_et_son_sha(self):
        bilan = render(self.registre, JOURNAL)["bilan.md"]
        self.assertIn(f"REVUE n°5 de cluster-a-tech-2, sur {SHA_A}", bilan)
        self.assertIn("| I1 | en reprise |", bilan)
        self.assertIn("| Jalons d'intégration / ayant trouvé un défaut | 1 / 1 |", bilan)
        # Deux copies d'une même revue ne font pas deux revues.
        self.assertIn("| Missions au plan / parties / acceptées | 5 / 3 / 2 |", bilan)

    def test_le_motif_d_une_mission_abandonnee_se_lit_dans_note(self):
        # Issue 23 de KoA : la skill et le modèle disent `note`, le bilan lisait `gap` et sortait « Non renseigné ».
        bilan = render(self.registre, JOURNAL)["bilan.md"]
        self.assertIn("| M4 | abandonnée | absorbée par M1, qui livre la session entière |", bilan)

    def test_un_registre_ancien_qui_ecrit_gap_garde_son_motif(self):
        m4 = next(m for m in self.registre["missions"] if m["id"] == "M4")
        m4["gap"] = m4.pop("note")
        bilan = render(self.registre, JOURNAL)["bilan.md"]
        self.assertIn("| M4 | abandonnée | absorbée par M1, qui livre la session entière |", bilan)

    def test_une_revue_au_verdict_illisible_se_dit_au_bilan(self):
        journal = JOURNAL + [fait(11, "REVUE", "M1", "orchestrateur", "REVUE M1 contrôlée : rien à redire", "2026-11-01T11:20:00")]
        bilan = render(self.registre, journal)["bilan.md"]
        self.assertIn("## REVUE au verdict illisible", bilan)
        self.assertIn("| M1 | n°11 | orchestrateur |", bilan)
        self.assertIn("| M1 | l'API", bilan)  # toujours réalisée
        self.assertNotIn("verdict illisible", render(self.registre, JOURNAL)["bilan.md"])

    def test_une_revue_plus_recente_qui_refuse_annule_l_acceptation(self):
        journal = JOURNAL + [fait(11, "REVUE", "M1", "cluster-a-tech-2", "REVUE M1 — REFUSÉ, sur " + "c" * 40, "2026-11-01T11:20:00")]
        self.assertIn("| M1 | 1 | socle | @cluster-a-tech | — | @cluster-a-tech-2 | C1 | en reprise | 45 min |",
                      render(self.registre, journal)["plan.md"])

    def test_sans_journal_rien_n_est_mesure_et_c_est_dit(self):
        vues = render(self.registre)
        self.assertIn("Pas mesuré : la génération n'a pas reçu le journal", vues["bilan.md"])
        self.assertIn("| pas mesuré |", vues["plan.md"])
        self.assertNotIn("```mermaid", vues["plan.md"])

    def test_finalise_n_est_pas_livre(self):
        livraison = render(self.registre)["livraison.md"]
        self.assertIn("## Ce qui est disponible\n\nAucun.", livraison)
        self.assertIn("| Se connecter | prête, pas encore livrée |", livraison)
        registre = copy.deepcopy(self.registre)
        registre["capabilities"][0]["state"] = "delivered"
        self.assertIn("| Se connecter | depuis la page d'accueil, avec son adresse |", render(registre)["livraison.md"])

    def test_le_rex_et_la_note_portent_une_reference_citable(self):
        registre = dict(copy.deepcopy(self.registre), name="c3-socle-recette")
        vues = render(registre)
        self.assertTrue(vues["rex.md"].startswith("# REX-c3-socle-recette — "))
        self.assertTrue(vues["livraison.md"].startswith("# LIV-c3-socle-recette — "))
        self.assertIn('Réf. <code>LIV-c3-socle-recette</code>', vues["livraison.html"])
        self.assertIn("<title>LIV-c3-socle-recette — ", vues["livraison.html"])

    def test_pas_verifie_absent_ne_se_lit_pas_vide(self):
        self.assertIn("| M2 | Non renseigné |", render(self.registre)["bilan.md"])

    def test_un_doublon_s_ecarte_sans_disparaitre(self):
        registre = copy.deepcopy(self.registre)
        registre["observations"].append({"id": "O2", "fact": "même attente", "duplicate_of": "O1"})
        rex = render(registre)["rex.md"]
        self.assertIn("| O2 | O1 |", rex)
        self.assertNotIn("même attente", rex)

    def test_une_barre_ne_casse_pas_un_tableau(self):
        registre = copy.deepcopy(self.registre)
        registre["decisions"][0]["reason"] = "a | b\nc"
        self.assertIn("a \\| b c", render(registre)["plan.md"])

    def test_deterministe(self):
        self.assertEqual(render(copy.deepcopy(self.registre), JOURNAL), render(copy.deepcopy(self.registre), JOURNAL))

    def test_un_registre_incoherent_est_refuse(self):
        for casse in ({"missions": []}, {"name": "x", "missions": {}},
                      {"name": "x", "missions": [{"id": "M1"}, {"id": "M1"}]},
                      {"name": "x", "missions": [{"id": "M1", "depends_on": ["M9"]}]},
                      {"name": "x", "missions": [{"id": "M 1"}]}):
            with self.assertRaises(ValueError):
                render(casse)
        with self.assertRaises(ValueError):
            render(self.registre, [{"MessageId": 1, "Quand": "hier"}])

    def test_chaque_mission_dit_son_modele_son_effort_ses_tours_et_ses_jetons(self):
        plan = render(self.registre, JOURNAL, COUTS)["plan.md"]
        self.assertIn("## Coût par mission", plan)
        self.assertIn("| M1 | claude-sonnet-5-5 | medium, high | 15 | 1,23 M | 12,5 k | 6,2 k |", plan)
        self.assertIn("| hors mission | claude-sonnet-5-5 | medium | 40 | 5,00 M | 90,0 k | 30,0 k |", plan)
        self.assertIn("| total | claude-haiku-5-5, claude-sonnet-5-5 | medium, high | 60 | 6,40 M | 110,0 k | 40,0 k |", plan)
        self.assertIn("L'attribution est approchée", plan)

    def test_une_mission_sans_tour_attribue_n_est_pas_a_zero(self):
        self.assertRegex(render(self.registre, JOURNAL, COUTS)["plan.md"], r"\| M2 \| — \| — \| — \| — \| — \| — \|")

    def test_une_mission_hors_du_registre_a_coute_quand_meme(self):
        self.assertIn("| L1 | claude-haiku-5-5 |", render(self.registre, JOURNAL, COUTS)["plan.md"])

    def test_un_agent_non_mesure_se_nomme_et_les_chiffres_sont_des_minimums(self):
        couts = dict(COUTS, NonMesures=["cluster-a-qa"])
        rendu = render(self.registre, JOURNAL, couts)
        self.assertIn("Transcript non lu, ces chiffres sont donc des minimums : cluster-a-qa", rendu["plan.md"])
        self.assertIn("Tours (minimum : un agent non mesuré)", rendu["bilan.md"])

    def test_le_bilan_et_le_rex_portent_le_total(self):
        rendu = render(self.registre, JOURNAL, COUTS)
        for vue in ("bilan.md", "rex.md"):
            self.assertIn("| Lus en cache / créés en cache / sortie | 6,40 M / 110,0 k / 40,0 k |", rendu[vue])
            self.assertIn("| Part des tours hors mission | 67 % |", rendu[vue])

    def test_sans_couts_rien_ne_s_invente(self):
        rendu = render(self.registre, JOURNAL)
        self.assertIn("Pas mesuré : la génération n'a pas reçu les coûts", rendu["plan.md"])
        self.assertIn("| Coût (tours, jetons, modèle, effort) | pas mesuré |", rendu["bilan.md"])

    def test_des_couts_illisibles_sont_refuses(self):
        with self.assertRaises(ValueError):
            render(self.registre, JOURNAL, {"Missions": []})

    def test_memes_entrees_memes_octets_avec_les_couts(self):
        self.assertEqual(render(self.registre, JOURNAL, COUTS), render(copy.deepcopy(self.registre), JOURNAL, copy.deepcopy(COUTS)))

    def test_la_ligne_de_commande_ecrit_les_quatre_vues_ou_sort_en_2(self):
        with tempfile.TemporaryDirectory() as d:
            journal = Path(d) / "evenements.json"
            journal.write_text(json.dumps(JOURNAL), encoding="utf-8")
            couts = Path(d) / "couts.json"
            couts.write_text(json.dumps(COUTS), encoding="utf-8")
            ok = subprocess.run([sys.executable, str(SCRIPT), str(MODELE), "--output", d, "--evenements", str(journal), "--couts", str(couts)],
                                capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertTrue(all((Path(d) / n).is_file() for n in ("plan.md", "bilan.md", "rex.md", "livraison.md", "suivi.html")))
            self.assertIn("| M1 | claude-sonnet-5-5 |", (Path(d) / "plan.md").read_text(encoding="utf-8"))
            self.assertEqual(json.loads(ok.stdout)["signaux"], [])
            casse = Path(d) / "casse.json"
            casse.write_text("{}", encoding="utf-8")
            ko = subprocess.run([sys.executable, str(SCRIPT), str(casse), "--output", d], capture_output=True, text=True)
            self.assertEqual(ko.returncode, 2)
            self.assertIn("erreur", json.loads(ko.stdout))


def dit(n, type_, mission, auteur, a, texte, quand):
    f = fait(n, type_, mission, auteur, texte, quand)
    f["Destinataire"] = a
    return f


# Le c11 d'un cluster, réduit : une décision portée à l'humain, une permission levée par KoA, une autre qui court encore.
ATTENTES = JOURNAL + [
    dit(20, "BLOCAGE", "M2", "orchestrateur", "humain", "BLOCAGE M2 — le classifieur refuse la lecture de release", "2026-11-01T11:20:00"),
    # Le pilote coordonne en attendant : ce message ne dit rien de la réponse, il ne ferme pas l'attente.
    dit(21, "MISSION", "M3", "orchestrateur", "cluster-a-tech", "MISSION M3 — la suite", "2026-11-01T11:25:00"),
    dit(22, "RÉPONSE", "M2", "orchestrateur", "cluster-a-devops", "RÉPONSE M2 — l'humain a donné son accord", "2026-11-01T12:20:00"),
    dit(23, "BLOCAGE", None, "koa", "orchestrateur",
        "BLOCAGE — @cluster-a-tech attend une permission depuis 61 s : seul l'humain peut répondre", "2026-11-01T12:00:30"),
    dit(24, "ATTENTE LEVÉE", None, "koa", "humain",
        "ATTENTE LEVÉE — @cluster-a-tech a eu sa réponse de l'humain", "2026-11-01T13:59:00"),
    dit(25, "BLOCAGE", None, "koa", "orchestrateur",
        "BLOCAGE — @cluster-a-po attend une permission depuis 120 s : seul l'humain peut répondre", "2026-11-01T14:02:00"),
    dit(26, "RÉSULTAT", "M3", "cluster-a-tech", "orchestrateur", "RÉSULTAT M3 — fait", "2026-11-01T14:30:00"),
]


class LectureDesRevues(unittest.TestCase):
    """Issues #19 et #20 de KoA : l'état d'une mission se trompait sur une REVUE à suffixe, sans verdict, à plusieurs
    relecteurs ou à plusieurs têtes."""

    MISSIONS = [{"id": "C26A1"}, {"id": "C26S1"}, {"id": "D"}, {"id": "C7"}, {"id": "C5"},
                {"id": "F1", "reviewers": ["@r1", "@r2", "@r3"]}]

    def etat(self, *revues):
        faits = [dict(fait(i + 1, "REVUE", m, par, texte, "2026-11-30T10:00:00"), quand=i)
                 for i, (m, par, texte) in enumerate(revues)]
        return suivre(self.MISSIONS, faits)

    def test_le_verdict_se_lit_en_tete(self):
        self.assertEqual(verdict(f"REVUE C26A1 (delta) — ACCEPTÉ, sur {SHA_A}"), "accepté")
        self.assertEqual(verdict("REVUE M1 — ACCEPTÉ, le refus du n°12 est levé"), "accepté")
        self.assertEqual(verdict("REVUE M1 — REFUSÉ : le test ne passe pas"), "refusé")
        self.assertEqual(verdict("REVUE C26S1 contrôlée : rien à redire"), "illisible")
        self.assertEqual(verdict("REVUE M1 relue, ACCEPTÉ ici, REFUSÉ là"), "illisible")

    def test_une_revue_sans_verdict_ne_devient_pas_la_derniere(self):
        s = self.etat(("C26S1", "r", f"REVUE C26S1 — ACCEPTÉ, sur {SHA_A}"), ("C26S1", "orch", "REVUE C26S1 contrôlée : ok"))
        self.assertIsNotNone(s["C26S1"]["acceptee"])
        self.assertEqual(len(s["C26S1"]["illisibles"]), 1)

    def test_une_finalisation_sur_plusieurs_tetes_credite_chaque_mission(self):
        s = self.etat(("D", "orch", f"REVUE D — ACCEPTÉ ; C7 — ACCEPTÉ ; C5 — ACCEPTÉ_AVEC_RÉSERVES, sur {SHA_A}"))
        self.assertTrue(all(s[m]["acceptee"] for m in ("D", "C7", "C5")))
        s = self.etat(("D", "orch", "REVUE D — ACCEPTÉ ; C7 — REFUSÉ"))
        self.assertIsNotNone(s["D"]["acceptee"])
        self.assertIsNone(s["C7"]["acceptee"])

    def test_plusieurs_relecteurs_acceptent_tous_sur_la_meme_tete(self):
        ok = f"REVUE F1 — ACCEPTÉ, sur {SHA_A}"
        self.assertIsNone(self.etat(("F1", "r1", ok))["F1"]["acceptee"])
        self.assertIsNone(self.etat(("F1", "r1", ok), ("F1", "r2", ok), ("F1", "r3", "REVUE F1 — REFUSÉ"))["F1"]["acceptee"])
        self.assertIsNone(self.etat(("F1", "r1", ok), ("F1", "r2", ok), ("F1", "r3", f"REVUE F1 — ACCEPTÉ, sur {SHA_B}"))["F1"]["acceptee"])
        self.assertIsNotNone(self.etat(("F1", "r1", ok), ("F1", "r2", ok), ("F1", "r3", ok))["F1"]["acceptee"])
        # Un relecteur qui refuse puis accepte compte pour son dernier verdict.
        self.assertIsNotNone(self.etat(("F1", "r1", "REVUE F1 — REFUSÉ"), ("F1", "r1", ok), ("F1", "r2", ok),
                                       ("F1", "r3", ok))["F1"]["acceptee"])

    def test_une_note_apres_le_verdict_ne_le_remplace_pas(self):
        """Issue #51 de KoA : une note du même relecteur, titrée REVUE et coupée sur « refusé », remettait en reprise."""
        ok = ("C7", "tech", f"REVUE C7 — ACCEPTÉ, sur {SHA_A}")
        note = ("C7", "tech", "REVUE C7 contrôlée : le point refusé hier est repris")
        s = self.etat(ok, note)
        self.assertIsNotNone(s["C7"]["acceptee"])
        self.assertEqual(len(s["C7"]["illisibles"]), 1)
        # Un vrai verdict, en tête, l'emporte toujours ; et un autre relecteur n'écrit pas de note sur le sien.
        self.assertIsNone(self.etat(ok, ("C7", "tech", "REVUE C7 — REFUSÉ : la régression est revenue"))["C7"]["acceptee"])
        self.assertIsNone(self.etat(ok, ("C7", "qa", "REVUE C7 relue, REFUSÉ : la recette casse"))["C7"]["acceptee"])
        # Un RÉSULTAT rendu entre-temps rouvre la question : là, un verdict mal placé compte.
        faits = [("REVUE", "tech", ok[2]), ("RÉSULTAT", "exec", f"RÉSULTAT C7 — delta, {SHA_B}"), ("REVUE", "tech", "REVUE C7 relue, REFUSÉ")]
        s = suivre(self.MISSIONS, [dict(fait(i + 1, t, "C7", par, x, "2026-12-24T10:00:00"), quand=i) for i, (t, par, x) in enumerate(faits)])
        self.assertIsNone(s["C7"]["acceptee"])


class DeltaRelu(unittest.TestCase):
    """Issue #32 de KoA : une mission acceptée repassait « en reprise » quand un second relecteur acceptait le delta, sur
    une autre tête que la revue d'origine."""

    MISSIONS = [{"id": "W2", "reviewers": ["@tech", "@tech-2"]}]

    def suivre(self, *faits):
        return suivre(self.MISSIONS, [dict(fait(i + 1, t, "W2", par, texte, "2026-12-07T10:00:00"), quand=i)
                                      for i, (t, par, texte) in enumerate(faits)])

    def test_le_delta_accepte_sur_la_tete_du_dernier_resultat_vaut(self):
        s = self.suivre(("REVUE", "tech", f"REVUE W2 — ACCEPTÉ, sur {SHA_A}"), ("RÉSULTAT", "exec", f"RÉSULTAT W2 — delta, {SHA_B}"),
                        ("REVUE", "tech-2", f"REVUE W2 (delta) — ACCEPTÉ, sur {SHA_B}"))
        self.assertIsNotNone(s["W2"]["acceptee"])
        self.assertEqual(s["W2"]["acceptee"]["par"], "tech-2")

    def test_deux_tetes_sans_resultat_qui_tranche_restent_en_reprise(self):
        s = self.suivre(("REVUE", "tech", f"REVUE W2 — ACCEPTÉ, sur {SHA_A}"), ("REVUE", "tech-2", f"REVUE W2 — ACCEPTÉ, sur {SHA_B}"))
        self.assertIsNone(s["W2"]["acceptee"])
        # La tête du RÉSULTAT acceptée AVANT lui n'a pas relu ce qu'il rend.
        s = self.suivre(("REVUE", "tech", f"REVUE W2 — ACCEPTÉ, sur {SHA_A}"), ("REVUE", "tech-2", f"REVUE W2 — ACCEPTÉ, sur {SHA_B}"),
                        ("RÉSULTAT", "exec", f"RÉSULTAT W2 — delta, {SHA_B}"))
        self.assertIsNone(s["W2"]["acceptee"])

    def test_un_refus_depuis_le_delta_remet_en_reprise(self):
        s = self.suivre(("REVUE", "tech", f"REVUE W2 — ACCEPTÉ, sur {SHA_A}"), ("RÉSULTAT", "exec", f"RÉSULTAT W2 — delta, {SHA_B}"),
                        ("REVUE", "tech-2", f"REVUE W2 — ACCEPTÉ, sur {SHA_B}"), ("REVUE", "tech", f"REVUE W2 — REFUSÉ, sur {SHA_B}"))
        self.assertIsNone(s["W2"]["acceptee"])


class GanttQuiDitVrai(unittest.TestCase):
    """Chantier c27 : cinq barres rouges « en cours » au Gantt d'un chantier clos, pour des missions faites."""

    MISSIONS = [{"id": "G1"}, {"id": "R1", "reviewers": ["@qa"]}, {"id": "X1"}]

    def suivre(self, *faits):
        return suivre(self.MISSIONS, [dict(fait(i + 1, t, m, par, texte, "2026-12-01T20:00:00"), quand=i)
                                      for i, (t, m, par, texte) in enumerate(faits)])

    def test_une_fiche_sans_relecteur_se_clot_sur_son_resultat(self):
        s = self.suivre(("MISSION", "G1", "orch", "MISSION G1 — la branche"), ("RÉSULTAT", "G1", "devops", f"RÉSULTAT G1 — fait, {SHA_A}"))
        self.assertEqual(s["G1"]["acceptee"]["source"], "RÉSULTAT")
        # Une REVUE de l'orchestrateur reste au-dessus : refusée, la mission repasse en reprise.
        s = self.suivre(("MISSION", "G1", "orch", "MISSION G1 — x"), ("RÉSULTAT", "G1", "devops", "RÉSULTAT G1 — fait"),
                        ("REVUE", "G1", "orch", "REVUE G1 — REFUSÉ : la branche n'est pas inscrite"))
        self.assertIsNone(s["G1"]["acceptee"])
        # Avec un relecteur, le RÉSULTAT ne suffit pas.
        s = self.suivre(("MISSION", "R1", "orch", "MISSION R1 — x"), ("RÉSULTAT", "R1", "devops", "RÉSULTAT R1 — fait"))
        self.assertIsNone(s["R1"]["acceptee"])

    def test_un_blocage_leve_par_la_reprise_ne_bloque_plus(self):
        s = self.suivre(("MISSION", "R1", "orch", "MISSION R1 — x"), ("BLOCAGE", "R1", "devops", "BLOCAGE R1 — la CI"),
                        ("RÉSULTAT", "R1", "devops", "RÉSULTAT R1 — redéployée"))
        self.assertFalse(s["R1"]["bloquee"])
        s = self.suivre(("MISSION", "R1", "orch", "MISSION R1 — x"), ("RÉSULTAT", "R1", "devops", "RÉSULTAT R1 — essai"),
                        ("BLOCAGE", "R1", "devops", "BLOCAGE R1 — la CI"))
        self.assertTrue(s["R1"]["bloquee"])

    def test_un_chantier_clos_n_a_plus_de_barre_en_cours(self):
        registre = json.loads(MODELE.read_text(encoding="utf-8"))
        registre["closed"] = True
        registre["missions"].append({"id": "M9", "wave": 3, "owner": "@cluster-a-tech", "estimate_min": 30, "result": "absorbée"})
        page = render(registre, JOURNAL)["suivi.html"]
        gantt = page[page.index('<div class="gantt"'):page.index('<section id="missions">')]
        # I1, partie sans être acceptée : ni rouge ni en cours
        self.assertIn('data-id="I1" data-etat="off" data-debut="2026-11-01T10:55"', gantt)
        self.assertNotIn('data-id="M9"', gantt)             # jamais partie : hors du plan
        self.assertNotIn("g-borne", gantt)                  # clos : plus de « dernier fait » à suivre
        self.assertIn("Non lancée", page)
        self.assertIn("Non conclue", page)
        self.assertIn("<span>Non conclues</span>", page)
        self.assertNotIn("<span>En cours</span>", page)


class AttentesDeLHumain(unittest.TestCase):
    """Un chantier de 22 h 47 pour sept heures de travail, et un REX qui n'en disait rien (épic 221 de KoA)."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))
        self.vues = render(self.registre, ATTENTES, COUTS)

    def test_chaque_attente_se_date_par_sa_cause(self):
        rex = self.vues["rex.md"]
        self.assertIn("## Attentes de l'humain", rex)
        # La décision court jusqu'au message qui relaie la réponse, pas jusqu'au suivant.
        self.assertIn("| orchestrateur | M2 | décision | 01/11 11:20 | 01/11 12:20 | 1 h 00 | n°20 |", rex)
        # La permission part de ce que KoA a mesuré (61 s avant son message), et s'arrête à sa levée.
        self.assertIn("| cluster-a-tech | — | permission | 01/11 11:59 | 01/11 13:59 | 2 h 00 | n°23 |", rex)
        # Une attente encore ouverte court jusqu'au dernier fait.
        self.assertIn("| cluster-a-po | — | permission | 01/11 14:00 | en cours | 0 h 30 | n°25 |", rex)
        self.assertIn("## Attentes de l'humain", self.vues["plan.md"])

    def test_deux_attentes_qui_se_recouvrent_ne_comptent_qu_une_fois(self):
        # 11:20 → 13:59, puis 14:00 → 14:30 : 2 h 39 + 30 min, sur 10:05 → 14:30.
        for vue in ("rex.md", "bilan.md"):
            self.assertIn("| Attente de l'humain (au moins un agent arrêté) | 3 h 09 (71 % des 4 h 25 depuis le premier départ) |",
                          self.vues[vue])
            self.assertIn("| Attentes de l'humain : permissions / décisions | 2 / 1 |", self.vues[vue])

    def test_un_journal_d_avant_la_levee_se_ferme_au_message_suivant_de_l_agent(self):
        journal = [f for f in ATTENTES if f["MessageId"] != 24]
        rex = render(self.registre, journal)["rex.md"]
        self.assertIn("| cluster-a-tech | — | permission | 01/11 11:59 | 01/11 14:30 | 2 h 31 | n°23 |", rex)

    def test_l_humain_qui_repond_a_la_table_ferme_la_decision(self):
        journal = ATTENTES[:-6] + [dit(30, "RÉPONSE", None, "humain", "orchestrateur", "vas-y, option a", "2026-11-01T11:40:00")]
        self.assertIn("| orchestrateur | M2 | décision | 01/11 11:20 | 01/11 11:40 | 0 h 20 | n°20 |",
                      render(self.registre, journal)["rex.md"])

    def test_une_question_qui_porte_sa_reponse_ne_fait_attendre_personne(self):
        # Issue #22 de KoA : la QUESTION posée après le dialogue, avec la RÉPONSE dans le même message, comptait 1 h 51.
        journal = ATTENTES[:-7] + [
            dit(20, "QUESTION", "M2", "orchestrateur", "humain",
                "QUESTION M2 — validation du plan (dialogue)\n    RÉPONSE de l'humain (01/11 11:20) : « option a »",
                "2026-11-01T11:20:00"),
            dit(21, "MISSION", "M3", "orchestrateur", "cluster-a-tech", "MISSION M3 — la suite", "2026-11-01T11:25:00"),
            dit(26, "RÉSULTAT", "M3", "cluster-a-tech", "orchestrateur", "RÉSULTAT M3 — fait", "2026-11-01T13:10:00"),
        ]
        rex = render(self.registre, journal)["rex.md"]
        self.assertIn("| orchestrateur | M2 | décision | 01/11 11:20 | 01/11 11:20 | 0 h 00 | n°20 |", rex)
        self.assertIn("| Attente de l'humain après le lancement (cible : 0) | 0 min |", rex)

    def test_une_question_a_l_operateur_est_une_attente_a_part(self):
        # Issue #52 de KoA : la question posée par `operateur_alerter` court jusqu'à sa réponse. La permission du même agent, levée
        # entre-temps, ne la ferme pas.
        question = dit(40, "BLOCAGE", None, "koa", "humain",
                       "BLOCAGE — @cluster-a-qa attend une réponse depuis 60 s : quelle base ?", "2026-11-01T12:01:00")
        permission = dit(41, "BLOCAGE", None, "koa", "humain",
                         "BLOCAGE — @cluster-a-qa attend une permission depuis 60 s : npm test", "2026-11-01T12:03:00")
        levee = dit(42, "ATTENTE LEVÉE", None, "koa", "humain",
                    "ATTENTE LEVÉE — @cluster-a-qa n'attend plus l'humain : 3 min d'attente sur une permission.", "2026-11-01T12:05:00")
        reponse = dit(43, "ATTENTE LEVÉE", None, "koa", "humain",
                      "ATTENTE LEVÉE — @cluster-a-qa n'attend plus l'humain : 20 min d'attente sur une question.", "2026-11-01T12:20:00")
        rex = render(self.registre, JOURNAL + [question, permission, levee, reponse], COUTS)["rex.md"]
        self.assertIn("| cluster-a-qa | — | décision | 01/11 12:00 | 01/11 12:20 | 0 h 20 | n°40 |", rex)
        self.assertIn("| cluster-a-qa | — | permission | 01/11 12:02 | 01/11 12:05 | 0 h 03 | n°41 |", rex)

    def test_les_attentes_se_voient_en_rouge_au_gantt(self):
        self.assertIn("    section Attente de l'humain", self.vues["plan.md"])
        self.assertIn("    cluster-a-tech permission :crit, H2, 2026-11-01T11:59, 2026-11-01T13:59", self.vues["plan.md"])
        self.assertIn('data-id="H2" data-etat="attente" data-debut="2026-11-01T11:59" data-fin="2026-11-01T13:59"',
                      self.vues["suivi.html"])

    def test_une_attente_d_un_chantier_precedent_n_etire_pas_le_gantt(self):
        # Chantier c32 : deux permissions du 27/11 et une du 04/12, au journal de la table, étalaient sur dix jours un
        # chantier de deux heures — chaque barre réduite à un trait, chaque libellé jeté par-dessus les sections.
        ancienne = dit(-2, "COORDINATION", None, "koa", "orchestrateur",
                       "@orchestrateur attend une permission depuis 60 s", "2026-10-20T09:01:00")
        levee = dit(-1, "ATTENTE LEVÉE", None, "koa", "orchestrateur", "ATTENTE LEVÉE — @orchestrateur", "2026-10-20T09:05:00")
        page = render(self.registre, [ancienne, levee] + ATTENTES, COUTS)["suivi.html"]
        gantt = page[page.index('<div class="gantt"'):page.index('<section id="missions">')]
        self.assertNotIn("20/10", gantt[:gantt.index('class="g-corps"')])   # l'axe ne remonte pas au 20/10
        self.assertIn("<span style=\"left:0.00%\">01/11 10:00</span>", gantt)
        ecartee = "1 attente de l&#x27;humain d&#x27;un chantier précédent écartée (dès le 20/10 09:00)"
        self.assertIn(ecartee, gantt)
        self.assertIn(ecartee, page[page.index("<h3>Attentes de l’humain</h3>"):])   # dite, pas tue

    def test_une_attente_d_un_chantier_precedent_ne_compte_pas(self):
        # Chantier c32 : « 39 min, 78 % du chantier », dont 16 min venues du 27/11 et du 04/12.
        ancienne = dit(-2, "COORDINATION", None, "koa", "orchestrateur",
                       "@orchestrateur attend une permission depuis 60 s", "2026-10-20T09:01:00")
        levee = dit(-1, "ATTENTE LEVÉE", None, "koa", "orchestrateur", "ATTENTE LEVÉE — @orchestrateur", "2026-10-20T09:05:00")
        vues = render(self.registre, [ancienne, levee] + ATTENTES, COUTS)
        for vue in ("rex.md", "bilan.md"):
            self.assertIn("| 3 h 09 (71 % des 4 h 25 depuis le premier départ) |", vues[vue])
            self.assertIn("| Attentes de l'humain : permissions / décisions | 2 / 1 |", vues[vue])
        self.assertNotIn("| orchestrateur | — | permission | 20/10 09:00", vues["rex.md"])
        self.assertIn("1 attente de l'humain d'un chantier précédent écartée (dès le 20/10 09:00)", vues["rex.md"])
        self.assertIn("<b style=\"font-size:20px\">3 h 09</b><small>71 % du chantier</small>", vues["suivi.html"])

    def test_le_cadrage_compte_et_allonge_le_chantier(self):
        # Une décision posée une heure avant le premier départ (10:05) est du chantier : elle compte, et la durée qu'on
        # lui oppose part d'elle — sans quoi la part pourrait dépasser 100 %.
        cadrage = dit(-1, "QUESTION", None, "orchestrateur", "humain", "QUESTION — on valide le plan ?", "2026-11-01T09:05:00")
        reponse = dit(0, "RÉPONSE", None, "humain", "orchestrateur", "oui", "2026-11-01T09:35:00")
        rex = render(self.registre, [cadrage, reponse] + ATTENTES, COUTS)["rex.md"]
        self.assertIn("| 3 h 39 (67 % des 5 h 25 depuis le cadrage) |", rex)
        # Le cadrage, lui, ne compte pas « après le lancement » : l'humain y est là exprès.
        self.assertIn("| Attente de l'humain après le lancement (cible : 0) | 3 h 09 |", rex)

    def test_la_page_dit_en_tete_que_l_equipe_attend_l_humain(self):
        page = self.vues["suivi.html"]
        self.assertIn('<div class="fraicheur attend"><span><b>L’équipe t’attend</b> : @cluster-a-po (permission, depuis 01/11 14:00)', page)
        self.assertLess(page.index("fraicheur attend"), page.index("<header>"))
        self.assertIn("<span>Attente de l’humain</span><b style=\"font-size:20px\">3 h 09</b><small>71 % du chantier</small>", page)
        self.assertIn('<div class="bloc alerte"><h3>Attentes de l’humain</h3>', page)

    def test_sans_attente_rien_ne_s_affole(self):
        vues = render(self.registre, JOURNAL, COUTS)
        self.assertIn("Aucune : personne n'a attendu l'humain.", vues["rex.md"])
        self.assertIn("| Attente de l'humain (au moins un agent arrêté) | 0 min (0 % des 1 h 07 depuis le premier départ) |", vues["rex.md"])
        self.assertNotIn("fraicheur attend", vues["suivi.html"])
        self.assertIn("Personne n'a attendu l'humain.", vues["suivi.html"])

    def test_sans_journal_rien_n_est_mesure(self):
        vues = render(self.registre)
        self.assertIn("## Attentes de l'humain\n\nPas mesuré", vues["rex.md"])


class LivrablesFiables(unittest.TestCase):
    """Épic 286 de KoA : chaque chiffre recoupé avec le journal d'un vrai cluster, ce que la page disait de faux."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))
        self.missions = [{"id": "D3", "owner": "@devops"}]

    def etat_de(self, *faits):
        s = suivre(self.missions, [dict(dit(i + 1, *f, "2026-11-01T10:00:00"), quand=i + 1) for i, f in enumerate(faits)])["D3"]
        return etat(self.missions[0], s, True), s["debut"]

    def test_une_mission_partie_sans_fiche_est_en_cours(self):
        self.assertEqual(self.etat_de(("DÉPART", "D3", "orch", "devops", "CONSIGNE D3 — prépare le train maintenant")), ("en cours", 1))
        # Dite à un autre que son exécutant, elle l'informe ; avec une vraie fiche, c'est la fiche qui date.
        self.assertEqual(self.etat_de(("DÉPART", "D3", "orch", "qa", "CONSIGNE D3 — maintenant")), ("prévue", None))
        self.assertEqual(self.etat_de(("DÉPART", "D3", "orch", "devops", "CONSIGNE D3 — vois la fiche"),
                                      ("MISSION", "D3", "orch", "devops", "MISSION D3 — le train")), ("en cours", 2))

    def test_un_resultat_sans_depart_n_est_pas_a_venir(self):
        self.missions[0]["reviewers"] = ["@qa"]             # sans relecteur, le RÉSULTAT accepte la mission : rien à prouver
        self.assertNotEqual(self.etat_de(("RÉSULTAT", "D3", "devops", "orch", "RÉSULTAT D3 — fait"))[0], "prévue")

    def test_le_gantt_finit_une_mission_muette_a_sa_vraie_fin(self):
        journal = [f for f in JOURNAL if not (f["Type"] == "MISSION" and f["Mission"] == "M2")]
        page = render(self.registre, journal)["suivi.html"]
        self.assertRegex(page, 'data-id="M2" data-etat="fait" data-debut="[^"]*" data-fin="2026-11-01T10:50"')
        self.assertIn("départ non dit à la table → 01/11 10:50", page)

    def test_une_demande_qui_part_vers_l_humain_ne_ferme_pas_l_attente(self):
        for texte, repondu in (("accord demandé à l'humain dans ton onglet", False), ("j'ai relancé l'humain", False),
                               ("le point va à la file de l'humain", False), ("l'humain n'a pas répondu", False),
                               ("l'humain a tranché : on livre", True), ("l'humain vient de poser l'accès demandé à l'humain", True),
                               ("réglé avec l'humain, on repart", True), ("la suite", False)):
            self.assertEqual(relaie_l_humain(texte), repondu, texte)

    def test_clos_l_attente_se_rapporte_a_la_duree_du_chantier(self):
        # Le journal continue après la fin : la même attente donnait deux parts sur deux pages.
        self.registre["closed"] = True
        plus_tard = dit(90, "RÉPONSE", None, "orchestrateur", "cluster-a-tech", "RÉPONSE — ménage de la nuit", "2026-11-01T23:00:00")
        parts = [render(self.registre, j)["suivi.html"].split("<span>Attente de l’humain</span>")[1][:120]
                 for j in (ATTENTES, ATTENTES + [plus_tard])]
        self.assertEqual(*parts)

    def test_en_ce_moment_dit_qui_fait_quoi(self):
        page = render(self.registre, JOURNAL)["suivi.html"]
        bloc = page[page.index('id="maintenant"'):page.index("</section>", page.index('id="maintenant"'))]
        self.assertIn("I1", bloc)
        self.assertIn("Vient de finir", bloc)
        self.assertIn("désactiver le compte de recette", bloc)       # sa file se lit pendant le chantier, plus seulement à la fin
        self.assertLess(page.index('id="maintenant"'), page.index('<section id="gantt">'))
        self.registre["closed"] = True
        self.assertNotIn('id="maintenant"', render(self.registre, JOURNAL)["suivi.html"])
        self.registre["closed"] = False
        self.assertNotIn('id="maintenant"', render(self.registre)["suivi.html"])

    def test_la_barre_d_avancement_n_herite_pas_d_une_autre_classe(self):
        page = render(self.registre, JOURNAL)["suivi.html"]
        self.assertIn('<div class="avance"><i', page)
        self.assertNotIn('<div class="barre"><i', page)

    def test_une_colonne_de_risque_vide_se_tait_a_l_ecran_et_se_signale(self):
        self.registre["risks"] = [{"risk": "la bascule casse le jeton"}]
        self.assertNotIn("Ce qui le montrerait", render(self.registre, JOURNAL)["suivi.html"])
        self.assertTrue(any("signal" in s and "1 risque" in s for s in signaux(self.registre, None)))

    def test_l_equipe_se_lit_sans_identifiant_de_conversation(self):
        self.registre["team"] = ["@tech — Opus, conversation 0a1b2c3d-1111-2222-3333-444455556666 (poste ici)"]
        page = render(self.registre, JOURNAL)["suivi.html"]
        self.assertIn("@tech — Opus", page)
        self.assertNotIn("0a1b2c3d", page)

    def test_les_limites_d_un_geste_se_voient(self):
        for c in self.registre["capabilities"]:
            c.update(state="delivered", limits="« 1 500 » est lu 1 et 500", prerequisites="Aucun.")
        note = render(self.registre)["livraison.html"]
        self.assertIn('<p class="etiq">À savoir</p><p>« 1 500 » est lu 1 et 500</p>', note)
        self.assertNotIn("Prérequis", note)
        self.assertIn("Les limites connues sont signalées", note)
        self.assertLess(note.index("Ce qui change pour vous</h2>"), note.index("Ce qui a été vérifié</h2>"))


class PageDeSuivi(unittest.TestCase):
    """La forme que l'humain a validée, figée : un chantier qui réécrivait sa page la perdait (épic 210 de KoA)."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))
        # Une mission que personne n'a encore reçue : le plan entier doit se voir, pas seulement ce qui est parti.
        self.registre["missions"].append({"id": "M3", "wave": 3, "feature": "socle", "owner": "@cluster-a-tech",
                                          "depends_on": ["I1"], "estimate_min": 50, "result": "le tableau de bord"})
        self.page = render(self.registre, JOURNAL, COUTS)["suivi.html"]

    def test_la_duree_reelle_se_lit_seule_en_couleur_jamais_en_ecart(self):
        # « 24 min prévu et 36 min d'avance » ne se lisait pas : l'humain a demandé le temps mesuré en couleur, sans la différence.
        for ecart in ("que prévu", "d'avance", "de retard", "à l'heure", "comme prévu"):
            self.assertNotIn(ecart, self.page)
        self.assertIn('<b class="duree ok">35 min</b>', self.page)   # M1 : 35 min pour 45 prévues
        self.assertIn('<b class="duree hot">45 min</b>', self.page)  # M2 : 45 min pour 30 prévues

    def test_une_mission_en_cours_se_mesure_au_dernier_fait(self):
        # I1 : partie à 10:55, dernier fait à 11:12 ; 17 min pour 20 prévues.
        self.assertIn('<b class="duree ok">17 min</b><div class="note">en cours</div>', self.page)

    def test_le_cout_par_mission_est_toujours_la(self):
        self.assertIn('<span class="no">03</span>Coût par mission</h2>', self.page)
        self.assertIn('<td class="mono">M1</td><td class="num">claude-sonnet-5-5</td>', self.page)
        self.assertIn('<tr class="total"><td class="mono">total</td>', self.page)
        sans = render(self.registre, JOURNAL)["suivi.html"]
        self.assertIn("Coût par mission</h2>", sans)
        self.assertIn("Pas mesuré : la génération n'a pas reçu les coûts", sans)

    def test_le_gantt_montre_le_plan_entier(self):
        # M3 attend I1, en cours depuis 10:55 pour 20 min prévues : elle part à 11:15, pour 50 min.
        self.assertIn('data-id="M3" data-etat="todo" data-debut="2026-11-01T11:15" data-fin="2026-11-01T12:05"', self.page)
        self.assertIn('<div class="g-section">la rencontre</div>', self.page)
        self.assertIn("    M3 :M3, after I1, 50m", render(self.registre, JOURNAL)["plan.md"])
        self.assertIn('data-id="M1" data-etat="fait" data-debut="2026-11-01T10:05" data-fin="2026-11-01T10:40"', self.page)

    def test_le_libelle_du_gantt_vit_dans_sa_colonne_entier(self):
        # Mermaid posait un libellé trop long hors de sa barre, par-dessus les titres de section (chantier c32). Le libellé
        # a sa colonne ; le navigateur le coupe à la largeur qu'il a, et le survol le rend entier : rien n'est tronqué ici.
        long = "un résultat attendu bien plus long que la colonne du Gantt ne pourra jamais l'afficher d'un seul tenant"
        self.registre["missions"][-1]["result"] = long
        page = render(self.registre, JOURNAL, COUTS)["suivi.html"]
        self.assertIn(f'<div class="g-nom" title="{html.escape(long)}"><b>M3</b> {html.escape(long)}</div>', page)
        self.assertNotIn("mermaid", page)                   # plus de rendu à la merci d'un CDN, ni de libellé jeté

    def test_l_avancement_se_lit_en_tete(self):
        # 45 + 30 prévues faites, sur 45 + 30 + 20 + 50 + 40 (la mission COM).
        self.assertIn("<span>Avancement</span><b>41 %</b>", self.page)
        self.assertIn("pondéré par les durées prévues", self.page)
        self.assertIn("<span>Faites</span><b>2</b><small>sur 6</small>", self.page)

    def test_l_heure_de_mise_a_jour_et_le_temps_depuis_viennent_tout_en_haut(self):
        self.assertLess(self.page.index('<div class="page">'), self.page.index('class="fraicheur"'))
        self.assertLess(self.page.index('class="fraicheur"'), self.page.index("<header>"))
        self.assertIn('<div class="fraicheur" data-maj="2026-11-01T11:12"><span class="ref">socle de l&#x27;application</span>'
                      '<span>Suivi de chantier</span><span><b>Mise à jour</b> : 01/11 11:12', self.page)
        self.assertIn('data-depuis="2026-11-01T11:12" data-prefixe="· il y a "', self.page)
        self.assertIn("<b>Chantier parti</b> : 01/11 10:05", self.page)
        self.assertIn("pas mesurée, aucun fait de la Cantina reçu", render(self.registre)["suivi.html"])

    def test_memes_entrees_memes_octets(self):
        # Aucune heure de génération : « il y a … » se calcule à l'affichage.
        self.assertEqual(self.page, render(copy.deepcopy(self.registre), copy.deepcopy(JOURNAL), copy.deepcopy(COUTS))["suivi.html"])

    def test_le_registre_ne_s_injecte_pas_dans_la_page(self):
        registre = copy.deepcopy(self.registre)
        registre["name"] = "<script>alert(1)</script>"
        registre["missions"][0]["result"] = '"><img src=x onerror=alert(1)>'
        page = render(registre, JOURNAL, COUTS)["suivi.html"]
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<img src=x", page)


class PageDeFin(unittest.TestCase):
    """Chantier clos, la page de suivi devient le bilan, à la même URL : les livrables de fin n'étaient que des .md au
    QG, qu'il fallait cloner pour les lire (épic 228 de KoA, chantier test du 15/11/2026)."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))

    def clos(self, **champs):
        registre = copy.deepcopy(self.registre)
        registre.update(closed=True, **champs)
        return render(registre, JOURNAL, COUTS)["suivi.html"]

    def test_en_cours_la_page_ne_porte_pas_de_bilan(self):
        self.assertNotIn("Bilan du chantier", render(self.registre, JOURNAL, COUTS)["suivi.html"])

    def test_clos_le_bilan_vient_juste_apres_l_en_tete(self):
        page = self.clos(acceptance=[{"criterion": "une commande démarre l'app", "state": "réalisé", "evidence": "npm start"},
                                     {"criterion": "Firefox", "state": "pas vérifié"}],
                         resolved=[{"obstacle": "base verrouillée sous l'ancienne version", "solution": "busy_timeout"}])
        self.assertIn("Chantier · clos · bilan", page)
        self.assertLess(page.index("</header>"), page.index("Bilan du chantier"))
        self.assertLess(page.index("Bilan du chantier"), page.index('<div class="bandeau">'))
        self.assertIn('<span class="pill ok">réalisé</span>', page)
        self.assertIn('<span class="pill run">pas vérifié</span>', page)
        self.assertIn("busy_timeout", page)

    def test_clos_la_livraison_la_file_et_le_rex_s_y_lisent(self):
        page = self.clos()
        self.assertIn("Se connecter", page)
        self.assertIn("prête, pas encore livrée", page)
        self.assertIn("désactiver le compte de recette", page)
        self.assertIn("lister les secrets au plan", page)

    def test_le_bilan_ne_s_injecte_pas(self):
        page = self.clos(acceptance=[{"criterion": "<script>alert(1)</script>", "state": "<b>x</b>"}])
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<b>x</b>", page)

    def test_acceptance_doit_etre_une_liste_d_objets(self):
        registre = copy.deepcopy(self.registre)
        registre["acceptance"] = ["texte"]
        with self.assertRaises(ValueError):
            render(registre)


class ExecutionAutonome(unittest.TestCase):
    """Le c11 d'a2p : trois attentes de l'humain, toutes visibles au tour de table (revue d'autonomie du 14/11/2026)."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))
        self.vues = render(self.registre, ATTENTES, COUTS)

    def test_la_liste_de_depart_ouvre_le_plan(self):
        plan = self.vues["plan.md"]
        self.assertLess(plan.index("## Liste de départ"), plan.index("## Features"))
        self.assertIn("| @cluster-a-devops | déployer en recette | environnement partagé | éprouvé | make deploy-recette DRY_RUN=1 → rc=0 |", plan)
        self.assertIn("**Cadrage** : livré et déployé en recette", plan)

    def test_un_registre_sans_audit_le_dit(self):
        registre = copy.deepcopy(self.registre)
        del registre["readiness"]
        self.assertIn("Pas d'audit au registre", render(registre)["plan.md"])

    def test_la_file_de_l_humain_se_lit_au_plan_et_au_bilan(self):
        for vue in ("plan.md", "bilan.md"):
            self.assertIn("## File de l'humain", self.vues[vue])
            self.assertIn("| désactiver le compte de recette qui a servi d'acteur d'administration | @cluster-a-devops |", self.vues[vue])
        registre = copy.deepcopy(self.registre)
        registre["human_queue"] = []
        self.assertIn("Vide : rien n'attend l'humain.", render(registre)["bilan.md"])

    def test_l_attente_apres_le_lancement_se_mesure_a_part(self):
        # Premier départ 10:05 : les trois attentes (11:20 → 13:59, 14:00 → 14:30) sont toutes après.
        self.assertIn("| Attente de l'humain après le lancement (cible : 0) | 3 h 09 |", self.vues["rex.md"])
        sans = render(self.registre, JOURNAL, COUTS)["rex.md"]
        self.assertIn("| Attente de l'humain après le lancement (cible : 0) | 0 min |", sans)

    def test_un_audit_mal_forme_est_refuse(self):
        for cle in ("readiness", "human_queue"):
            registre = copy.deepcopy(self.registre)
            registre[cle] = ["une phrase"]
            with self.assertRaises(ValueError):
                render(registre)


class NoteDeLivraison(unittest.TestCase):
    """La note des autres métiers n'était qu'un inventaire en deux tableaux, reprise à la main avant d'être diffusée
    (épic 233 de KoA) : elle s'écrit désormais pour le métier, un geste par sous-titre, une capture par geste."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))

    def note(self, **champs):
        registre = copy.deepcopy(self.registre)
        registre.update(champs)
        return render(registre, JOURNAL, COUTS)["livraison.html"]

    def livree(self, **champs):
        capacite = dict(self.registre["capabilities"][0], state="delivered")
        capacite.update(champs)
        return [capacite]

    def test_le_gabarit_suit_l_ordre_de_la_note_metier(self):
        page = self.note(capabilities=self.livree())
        ordre = ["Note de livraison", "Sommaire", "En bref", "Ce qui change pour vous", "Ce que fait l’application",
                 "Questions fréquentes", "Et ensuite"]
        positions = [page.index(f">{titre}<") for titre in ordre]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("Pour : les utilisateurs de l’application et leur administrateur", page)

    def test_un_geste_porte_qui_ses_etapes_et_sa_capture_numerotee(self):
        page = self.note(capabilities=self.livree())
        self.assertIn("<strong>Qui :</strong> tout utilisateur qui a un compte", page)
        self.assertIn("<li>Ouvrez la page d’accueil.</li>", page)
        self.assertIn('<img src="captures/connexion.png"', page)
        self.assertIn('<span class="num">Figure 1.</span>La page de connexion', page)

    def test_une_capture_manquante_se_dit(self):
        page = self.note(capabilities=self.livree(screenshots=[], no_screenshot="écran pas encore déployé en recette"))
        self.assertIn("Pas de capture : écran pas encore déployé en recette.", page)
        page = self.note(capabilities=self.livree(screenshots=[], no_screenshot=""))
        self.assertIn("Pas de capture : non renseigné.", page)

    def test_une_capacite_finalisee_n_est_jamais_dite_livree(self):
        page = self.note()
        self.assertNotIn("Ce qui change pour vous", page)
        self.assertIn("Rien n’est encore livré", page)
        self.assertIn("<strong>Se connecter</strong> — prête, pas encore livrée", page)

    def test_ni_sha_ni_jargon_d_equipe(self):
        page = self.note(capabilities=self.livree(usage=f"livré sur {SHA_A}", steps=[]))
        self.assertNotIn(SHA_A, page)
        for jargon in ("REVUE", "MISSION", "@cluster-a", "M1", "I1"):
            self.assertNotIn(jargon, page)

    def test_sans_public_la_note_le_dit(self):
        registre = copy.deepcopy(self.registre)
        del registre["audience"]
        self.assertIn("Public non renseigné", render(registre)["livraison.html"])

    def test_le_registre_ne_s_injecte_pas_dans_la_note(self):
        page = self.note(capabilities=self.livree(who="<script>alert(1)</script>",
                                                  screenshots=[{"file": "captures/a.png", "caption": '"><img onerror=x>'}]))
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<img onerror", page)

    def test_une_capture_hors_de_captures_est_refusee(self):
        for fichier in ("../secret.png", "/etc/passwd", "captures/../x.png", "https://exemple.test/a.png", "captures/a.svg"):
            with self.assertRaises(ValueError, msg=fichier):
                render(dict(copy.deepcopy(self.registre), capabilities=self.livree(screenshots=[{"file": fichier}])))

    def test_un_encart_inconnu_est_refuse(self):
        with self.assertRaises(ValueError):
            render(dict(copy.deepcopy(self.registre), capabilities=self.livree(notes=[{"kind": "danger", "text": "x"}])))

    def test_un_registre_d_avant_la_note_reste_valide(self):
        registre = copy.deepcopy(self.registre)
        for cle in ("audience", "delivery_note"):
            registre.pop(cle)
        for c in registre["capabilities"]:
            for cle in ("who", "steps", "screenshots", "notes", "rules", "no_screenshot"):
                c.pop(cle, None)
        self.assertIn("Se connecter", render(registre)["livraison.html"])

    def test_memes_entrees_memes_octets(self):
        self.assertEqual(self.note(capabilities=self.livree()), self.note(capabilities=self.livree()))


class MissionCom(unittest.TestCase):
    """Issue 34 de KoA : la note de livraison du métier s'ajoutait après la mise en production, cinq fois sur un même
    cluster. Le registre dit au cadrage si le chantier livre, et chaque actualisation réclame la mission COM qui manque."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))

    def sans(self, *ids, **champs):
        registre = copy.deepcopy(self.registre)
        registre["missions"] = [m for m in registre["missions"] if m["id"] not in ids]
        registre.update(champs)
        return registre

    def test_le_modele_porte_sa_mission_com_et_ne_signale_rien(self):
        self.assertEqual(signaux(render_et_registre(self.registre)), [])
        self.assertIn("## Signaux\n\nAucun", render(self.registre)["plan.md"])

    def test_un_plan_qui_livre_sans_mission_com_le_dit(self):
        registre = self.sans("COM")
        plan = render(registre)["plan.md"]
        self.assertIn("le plan n'a pas de mission COM (kind « com »)", plan)
        self.assertLess(plan.index("## Signaux"), plan.index("## Liste de départ"))
        self.assertEqual(len(signaux(registre)), 1)

    def test_une_mission_com_abandonnee_ne_compte_pas(self):
        registre = copy.deepcopy(self.registre)
        next(m for m in registre["missions"] if m["id"] == "COM")["state"] = "abandonnée"
        self.assertIn("pas de mission COM", " ".join(signaux(render_et_registre(registre))))

    def test_un_chantier_qui_ne_livre_pas_n_en_demande_pas(self):
        self.assertEqual(signaux(render_et_registre(self.sans("COM", delivery=False))), [])

    def test_un_registre_muet_sur_la_livraison_le_dit(self):
        registre = self.sans("COM")
        del registre["delivery"]
        self.assertIn("ne dit pas si le chantier livre", " ".join(signaux(render_et_registre(registre))))

    def test_une_mission_sans_prevu_se_signale_par_son_id(self):
        registre = copy.deepcopy(self.registre)
        del registre["missions"][1]["estimate_min"]
        self.assertIn("Sans « Prévu » (estimate_min) : M2.", " ".join(signaux(render_et_registre(registre))))

    def test_un_chantier_clos_ne_signale_plus(self):
        self.assertEqual(signaux(render_et_registre(self.sans("COM", closed=True))), [])

    def test_une_nature_ou_une_reponse_mal_ecrite_est_refusee(self):
        registre = copy.deepcopy(self.registre)
        next(m for m in registre["missions"] if m["id"] == "COM")["kind"] = "COM"
        with self.assertRaises(ValueError):
            render(registre)
        with self.assertRaises(ValueError):
            render(dict(copy.deepcopy(self.registre), delivery="oui"))

    def test_la_ligne_de_commande_rend_les_signaux(self):
        with tempfile.TemporaryDirectory() as d:
            registre = Path(d) / "chantier.json"
            registre.write_text(json.dumps(self.sans("COM")), encoding="utf-8")
            r = subprocess.run([sys.executable, str(SCRIPT), str(registre), "--output", d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("pas de mission COM", json.loads(r.stdout)["signaux"][0])


def render_et_registre(registre):
    """Les signaux se lisent sur un registre validé, comme la ligne de commande les calcule après le rendu."""
    render(registre)
    return registre


if __name__ == "__main__":
    unittest.main()


class NiveauVise(unittest.TestCase):
    """Le modèle et l'effort que le plan vise pour chaque mission, face à ceux mesurés : sur les chantiers de novembre 2026,
    97 agents sur 103 étaient ouverts sans en demander, et tournaient tous au défaut du compte (épic 247 de KoA)."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))

    def test_le_vise_se_lit_face_au_mesure_et_un_effort_mesure_parmi_d_autres_n_est_pas_un_ecart(self):
        plan = render(self.registre, JOURNAL, COUTS)["plan.md"]
        self.assertIn("| M1 | claude-sonnet-5-5 | medium, high | 15 | 1,23 M | 12,5 k | 6,2 k | sonnet / high |", plan)
        self.assertIn("| M2 | — | — | — | — | — | — | sonnet / medium |", plan)

    def test_un_autre_modele_que_le_vise_est_un_ecart(self):
        self.registre["missions"][0]["model"] = "opus"
        rendu = render(self.registre, JOURNAL, COUTS)
        self.assertIn("| opus / high (écart) |", rendu["plan.md"])
        self.assertIn("| Missions à un niveau visé / hors du niveau visé | 5 / 1 (M1) |", rendu["bilan.md"])

    def test_un_sous_agent_moins_cher_n_est_pas_un_ecart(self):
        self.registre["missions"][0]["model"] = "opus"
        couts = copy.deepcopy(COUTS)
        couts["Missions"]["M1"]["Modeles"] = ["claude-haiku-5-5", "claude-opus-5-5"]
        self.assertIn("| opus / high |", render(self.registre, JOURNAL, couts)["plan.md"])

    def test_un_niveau_inconnu_se_refuse(self):
        for cle, valeur in (("model", "opus[1m]"), ("effort", "ultra")):
            registre = copy.deepcopy(self.registre)
            registre["missions"][0][cle] = valeur
            with self.assertRaises(ValueError):
                render(registre)

    def test_un_plan_sans_niveau_le_dit_et_la_page_porte_la_colonne(self):
        for m in self.registre["missions"]:
            m.pop("model"), m.pop("effort")
        rendu = render(self.registre, JOURNAL, COUTS)
        self.assertIn("| Missions au niveau visé | aucun niveau visé au plan |", rendu["bilan.md"])
        self.assertIn("<th>Visé</th>", rendu["suivi.html"])


# Le format exact que sérialise KoA (DocumentsChantier.PermissionChantier), heure locale avec son décalage.
PERMISSIONS = [
    {"Qui": "cluster-a-qa", "Nature": "règles demandées", "Titre": "Bash(npm test:*)",
     "Debut": "2026-11-01T10:10:05+01:00", "Fin": "2026-11-01T10:20:41+01:00", "Issue": "accordé par toi dans cluster-a-qa"},
    # La boîte que la table a déjà dite (n°23) : même agent, mêmes minutes, une seule attente.
    {"Qui": "cluster-a-tech", "Nature": "boîte du terminal", "Titre": "Claude needs your permission",
     "Debut": "2026-11-01T11:59:30+01:00", "Fin": "2026-11-01T13:59:10+01:00", "Issue": "réponse donnée dans le terminal"},
    # Le refus du classifieur accordé sept heures plus tard, au chantier c30.
    {"Qui": "cluster-a-devops", "Nature": "refus du classifieur", "Titre": "git push origin main",
     "Debut": "2026-11-01T11:28:00+01:00", "Fin": None, "Issue": None},
]


class PermissionsDuJournal(unittest.TestCase):
    """Issue #28 de KoA : « 0 permission » au REX pour quatre demandes que l'humain avait traitées."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))

    def test_les_demandes_du_journal_rejoignent_les_attentes(self):
        rex = render(self.registre, ATTENTES, COUTS, PERMISSIONS)["rex.md"]
        self.assertIn("| cluster-a-qa | — | permission | 01/11 10:10 | 01/11 10:20 | 0 h 10 | Journal : règles demandées |", rex)
        self.assertIn("| cluster-a-devops | — | permission | 01/11 11:28 | en cours | 3 h 02 | Journal : refus du classifieur |", rex)
        self.assertNotIn("Journal : boîte du terminal", rex)
        self.assertIn("| Attentes de l'humain : permissions / décisions | 4 / 1 |", rex)
        self.assertNotIn("n'ont pas été reçues", rex)

    def test_un_refus_du_classifieur_se_ferme_quand_l_agent_reprend(self):
        # Issue #33 de KoA : l'agent a contourné le refus et continué ; son message suivant clôt l'attente, qui ne court
        # plus jusqu'à la clôture du chantier.
        contourne = [dict(PERMISSIONS[2], Qui="cluster-a-tech", Debut="2026-11-01T13:00:00+01:00")]
        rex = render(self.registre, ATTENTES, COUTS, contourne)["rex.md"]
        self.assertIn("| cluster-a-tech | — | permission | 01/11 13:00 | 01/11 14:30 | 1 h 30 | Journal : refus du classifieur |", rex)
        # Accordé avant que l'agent ne reprenne, il garde sa propre fin.
        accorde = [dict(contourne[0], Fin="2026-11-01T13:10:00+01:00")]
        self.assertIn("| 01/11 13:00 | 01/11 13:10 | 0 h 10 | Journal : refus du classifieur |",
                      render(self.registre, ATTENTES, COUTS, accorde)["rex.md"])

    def test_une_boite_que_la_table_n_a_pas_dite_compte(self):
        seule = [dict(PERMISSIONS[1], Qui="cluster-a-qa")]
        self.assertIn("| cluster-a-qa | — | permission | 01/11 11:59 | 01/11 13:59 | 2 h 00 | Journal : boîte du terminal |",
                      render(self.registre, ATTENTES, COUTS, seule)["rex.md"])

    def test_le_poste_de_l_accord_est_dit(self):
        # Issue #35 de KoA : un accord ne vaut que pour les distros du poste où il a été tranché.
        seule = [dict(PERMISSIONS[0], Poste="POSTE-A")]
        self.assertIn("| 0 h 10 | Journal : règles demandées · poste POSTE-A |", render(self.registre, ATTENTES, COUTS, seule)["rex.md"])

    def test_sans_la_liste_du_journal_le_rex_le_dit(self):
        rex = render(self.registre, ATTENTES, COUTS)["rex.md"]
        self.assertIn("Les demandes de permission du Journal de KoA n'ont pas été reçues", rex)
        self.assertIn("| Attentes de l'humain : permissions / décisions | 2 / 1 |", rex)
        vide = render(self.registre, ATTENTES, COUTS, [])["rex.md"]
        self.assertNotIn("n'ont pas été reçues", vide)

    def test_une_date_illisible_se_refuse(self):
        with self.assertRaises(ValueError):
            render(self.registre, ATTENTES, COUTS, [{"Qui": "x", "Debut": "hier"}])
        with self.assertRaises(ValueError):
            render(self.registre, ATTENTES, COUTS, {"Qui": "x"})

    def test_la_ligne_de_commande_lit_les_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            chemins = {}
            for nom, contenu in (("chantier.json", self.registre), ("evenements.json", ATTENTES), ("permissions.json", PERMISSIONS)):
                chemins[nom] = Path(d) / nom
                chemins[nom].write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")
            sortie = Path(d) / "genere"
            r = subprocess.run([sys.executable, str(SCRIPT), str(chemins["chantier.json"]), "--output", str(sortie),
                                "--evenements", str(chemins["evenements.json"]), "--permissions", str(chemins["permissions.json"])],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(0, r.returncode, r.stdout + r.stderr)
            self.assertIn("Journal : règles demandées", (sortie / "rex.md").read_text(encoding="utf-8"))


class CoutsVentiles(unittest.TestCase):
    """Issue #30 de KoA : la part de l'orchestrateur dans le hors mission, et ce que les sous-agents font gagner."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))
        self.couts = copy.deepcopy(COUTS)
        self.couts["Missions"]["M1"]["ParModele"] = {
            "claude-haiku-5-5": {"Tours": 10, "Entree": 20, "CacheLu": 400_000, "CacheCree": 2_500, "Sortie": 1_200},
            "claude-sonnet-5-5": {"Tours": 5, "Entree": 10, "CacheLu": 830_000, "CacheCree": 10_000, "Sortie": 5_000},
        }
        self.couts["Missions"]["L1"]["ParModele"] = {
            "claude-haiku-5-5": {"Tours": 5, "Entree": 10, "CacheLu": 170_000, "CacheCree": 7_500, "Sortie": 3_800}}
        self.couts["Total"]["ParModele"] = {
            "claude-haiku-5-5": {"Tours": 15, "Entree": 30, "CacheLu": 570_000, "CacheCree": 10_000, "Sortie": 5_000},
            "claude-sonnet-5-5": {"Tours": 45, "Entree": 90, "CacheLu": 5_830_000, "CacheCree": 100_000, "Sortie": 35_000},
        }
        hors = {"Tours": 30, "Entree": 60, "CacheLu": 4_500_000, "CacheCree": 80_000, "Sortie": 25_000,
                "Modeles": ["claude-sonnet-5-5"], "Efforts": ["medium"]}
        self.couts["Agents"] = {
            "orchestrateur": {"Total": dict(hors, Tours=36, CacheLu=5_400_000), "HorsMission": hors},
            "cluster-a-tech": {"Total": {"Tours": 24, "CacheLu": 1_000_000, "Sortie": 15_000, "Modeles": ["claude-haiku-5-5", "claude-sonnet-5-5"]},
                               "HorsMission": {"Tours": 10}},
        }

    def test_chaque_agent_a_sa_part_et_son_contexte_relu_par_tour(self):
        plan = render(self.registre, JOURNAL, self.couts)["plan.md"]
        self.assertIn("### Par agent", plan)
        self.assertIn("| orchestrateur | claude-sonnet-5-5 | 36 | 60 % | 5,40 M | 25,0 k | 150,0 k | 30 |", plan)
        self.assertIn("| cluster-a-tech | claude-haiku-5-5, claude-sonnet-5-5 | 24 | 40 % | 1,00 M | 15,0 k | 41,7 k | 10 |", plan)

    def test_une_mission_a_plusieurs_modeles_dit_la_part_de_chacun(self):
        plan = render(self.registre, JOURNAL, self.couts)["plan.md"]
        self.assertIn("### Par modèle", plan)
        self.assertIn("| M1 | claude-haiku-5-5 | 10 | 67 % | 400,0 k | 2,5 k | 1,2 k | 40,0 k |", plan)
        self.assertIn("| M1 | claude-sonnet-5-5 | 5 | 33 % | 830,0 k | 10,0 k | 5,0 k | 166,0 k |", plan)
        self.assertIn("| total | claude-haiku-5-5 | 15 | 25 % |", plan)
        self.assertNotIn("| L1 | claude-haiku-5-5 | 5 |", plan)

    def test_des_couts_d_avant_la_ventilation_ne_l_inventent_pas(self):
        plan = render(self.registre, JOURNAL, COUTS)["plan.md"]
        self.assertNotIn("### Par agent", plan)
        self.assertNotIn("### Par modèle", plan)


class MotifTechnique(unittest.TestCase):
    """Suivi, REX et étude dans un seul motif, sombre et doré (11/12/2026), et les défauts relevés au suivi du c33."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))

    def test_le_suivi_et_le_rex_partagent_le_motif_sombre(self):
        from livrables import STYLE_TECH
        vues = render(self.registre, JOURNAL, COUTS)
        for nom in ("suivi.html", "rex.html"):
            self.assertIn(STYLE_TECH, vues[nom])
            self.assertIn("color-scheme: dark", vues[nom])
            self.assertNotIn("IBM Plex", vues[nom])
            self.assertIn('<nav class="sommaire"', vues[nom])
            self.assertIn('<footer class="pied">', vues[nom])

    def test_les_missions_hors_du_plan_tiennent_en_une_ligne(self):
        page = render(self.registre, JOURNAL, COUTS)["suivi.html"]
        self.assertIn('<td class="mono">hors du plan</td>', page)
        self.assertNotIn('<td class="mono">L1</td>', page)
        self.assertIn("« hors du plan » : L1", page)
        self.assertIn("| L1 |", render(self.registre, JOURNAL, COUTS)["plan.md"])   # le détail reste pour les agents

    def test_une_decision_sans_texte_ne_fait_pas_de_puce_vide(self):
        registre = copy.deepcopy(self.registre)
        registre["decisions"] += [{}, {"decision": "", "reason": ""}]
        page = render(registre, JOURNAL, COUTS)["suivi.html"]
        self.assertNotIn('<li><div class="note"></div></li>', page)
        self.assertNotIn("<li></li>", page)
        self.assertTrue(any("2 décision(s) sans texte" in s for s in signaux(registre)))

    def test_un_long_suivi_se_replie(self):
        registre = copy.deepcopy(self.registre)
        registre["follow_up"] = [f"point {i}" for i in range(12)]
        page = render(registre, JOURNAL, COUTS)["suivi.html"]
        self.assertIn("<details><summary>Voir les 4 autres</summary><ul><li>point 8</li>", page)

    def test_un_risque_encore_ouvert_au_bilan_se_dit_tel(self):
        self.assertIn('<td><span class="pill run">ouvert</span></td>', render(self.registre, JOURNAL, COUTS)["suivi.html"])
        registre = dict(copy.deepcopy(self.registre), closed=True)
        self.assertIn('<span class="pill todo">ouvert à la clôture</span>', render(registre, JOURNAL, COUTS)["suivi.html"])

    def test_une_attente_lue_au_journal_dit_sa_source_et_pas_un_numero_vide(self):
        page = render(self.registre, ATTENTES, COUTS, PERMISSIONS)["suivi.html"]
        self.assertIn('<span class="mono">(Journal : règles demandées)</span>', page)
        self.assertNotIn("(n°)", page)

    def test_chaque_page_cite_ses_freres_par_leur_reference(self):
        registre = dict(copy.deepcopy(self.registre), closed=True, rex_url="https://claude.ai/artifact/rex",
                        suivi_url="https://claude.ai/artifact/suivi")
        vues = render(registre, JOURNAL, COUTS)
        self.assertIn('<a href="https://claude.ai/artifact/rex">REX-socle de l&#x27;application</a>', vues["suivi.html"])
        self.assertIn("<b>LIV-socle de l&#x27;application</b>", vues["suivi.html"])        # livre, adresse pas encore connue
        self.assertIn('<a href="https://claude.ai/artifact/suivi">socle de l&#x27;application</a>', vues["rex.html"])
        en_cours = render(self.registre, JOURNAL, COUTS)["suivi.html"]
        self.assertNotIn("REX-", en_cours[:en_cours.index("<header>")])                      # pas de REX avant la clôture

    def test_le_rex_a_sa_page_ses_actions_d_abord_ses_observations_en_cartes(self):
        page = render(self.registre, JOURNAL, COUTS)["rex.html"]
        self.assertIn("<title>REX-socle de l&#x27;application — Retour d’expérience</title>", page)
        self.assertIn('<span class="ref">REX-socle de l&#x27;application</span>', page)
        self.assertLess(page.index("Actions à porter</h2>"), page.index("Observations</h2>"))
        self.assertIn('<article class="action roi3" id="A1"><div class="action-id"><b>A1</b><a href="#O1">issue de O1</a></div>', page)
        self.assertIn('<article class="carte" id="O1"><div class="carte-tete"><span class="id">O1</span>'
                      "<h3>M2 a attendu 40 min un secret de recette</h3>", page)
        self.assertIn('<dt>Preuve</dt><dd class="preuve">BLOCAGE n°57</dd>', page)
        self.assertIn("<span>Attente après lancement</span>", page)
        self.assertIn("Missions au plan / parties / acceptées", page)

    def test_le_rex_dit_ce_qu_il_n_a_pas_mesure_et_echappe_tout(self):
        registre = copy.deepcopy(self.registre)
        registre["observations"][0]["fact"] = "<script>alert(1)</script>"
        registre["rex_summary"] = "<b>retenu</b>"
        page = render(registre)["rex.html"]
        self.assertNotIn("<script>alert", page)
        self.assertIn('<p class="chapeau">&lt;b&gt;retenu&lt;/b&gt;</p>', page)
        self.assertIn("pas mesurées", page)

    def test_le_rex_est_deterministe(self):
        self.assertEqual(render(self.registre, JOURNAL, COUTS)["rex.html"],
                         render(copy.deepcopy(self.registre), copy.deepcopy(JOURNAL), copy.deepcopy(COUTS))["rex.html"])


class ActionsDuRex(unittest.TestCase):
    """Épic 266 de KoA (issue #39, CDC-REX-1, J1) : une carte par action, triée par ROI, et ce qu'elle coûte et rapporte."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))

    def ancien(self):
        """Un registre d'avant l'épic : une action à plat, sans identifiant ni estimation."""
        registre = copy.deepcopy(self.registre)
        registre["observations"] = [{"id": "O1", "fact": "attente d'un secret", "cost": "40 min", "scope": "N3",
                                     "action": "lister les secrets au plan"}]
        return registre

    def test_les_cartes_suivent_le_roi_puis_le_gain_puis_l_effort(self):
        page = render(self.registre)["rex.html"]
        ordre = [page.index(f'<article class="action {t}" id="{i}">') for t, i in (("roi4", "A2"), ("roi3", "A1"), ("roi1", "A3"))]
        self.assertEqual(ordre, sorted(ordre))
        self.assertIn("des estimations, pas des mesures", page)
        self.assertIn('<span class="pill roi4">très élevé</span>', page)                     # la légende des couleurs

    def test_un_roi_pose_l_emporte_sur_le_calcul_et_le_calcul_se_dit(self):
        page = render(self.registre)["rex.html"]
        self.assertIn('aria-label="ROI faible, 1 cran sur 4"', page)                         # A3 : 25 / 60, posé faible
        self.assertIn("<b>élevé (calculé)</b>", page)                                         # A1 : 40 / 10 = 4
        registre = copy.deepcopy(self.registre)
        registre["observations"][0]["roi"] = "faible"
        self.assertIn('aria-label="ROI faible, 1 cran sur 4"><i class="on"></i><i class=""></i><i class=""></i><i class=""></i><b>faible</b>',
                      render(registre)["rex.html"].split('id="A1"')[1])

    def test_la_table_de_l_ef5(self):
        from livrables import roi_calcule
        self.assertEqual([roi_calcule(g, e) for g, e in ((10, 0), (0, 0), (50, 10), (20, 10), (10, 10), (9, 10), (None, 10))],
                         ["très élevé", "faible", "très élevé", "élevé", "moyen", "faible", None])

    def test_les_barres_partagent_une_echelle(self):
        page = render(self.registre)["rex.html"]
        self.assertIn("1 h 00 au plus", page)
        self.assertIn('<i style="width:100%"></i></span><b class="num">1 h 00</b>', page)    # l'effort de A3, le plus grand
        self.assertIn('<i style="width:0%"></i></span><b class="num">nul</b>', page)         # zéro se dit « nul »

    def test_la_reference_se_lit_dans_les_deux_sens(self):
        page = render(self.registre)["rex.html"]
        self.assertIn('<a href="#O2">issue de O2</a>', page)
        self.assertIn('<a class="tk" href="#A2">A2</a> nommer le relecteur dans chaque MISSION<br><a class="tk" href="#A3">A3</a>', page)
        self.assertIn('<dt>ROI</dt><dd><span class="pill roi3">ROI élevé (calculé)</span></dd>', page)

    def test_un_registre_ancien_garde_son_tableau_et_recoit_des_identifiants_dits(self):
        vues = render(self.ancien())
        page = vues["rex.html"]
        self.assertNotIn('class="action ', page)
        self.assertIn('<td class="mono" id="A1">A1</td><td><a class="id" href="#O1">O1</a></td><td>lister les secrets au plan</td>', page)
        self.assertIn("Identifiants A1 posés par ce rendu : à recopier au registre", page)
        self.assertIn("| A1 | O1 | lister les secrets au plan | 40 min | — | — | non estimé |", vues["rex.md"])

    def test_un_identifiant_pose_ne_bouge_pas_et_les_autres_le_suivent(self):
        registre = copy.deepcopy(self.registre)
        registre["observations"][1]["actions"][0]["action_id"] = "A7"
        del registre["observations"][0]["action_id"], registre["observations"][1]["actions"][1]["action_id"]
        page = render(registre)["rex.html"]
        self.assertIn('id="A7"', page)
        # A7 reste à A7 ; les deux autres prennent la suite, dans l'ordre du tri : A1 (élevé) avant A3 (faible).
        self.assertLess(page.index('<b>A8</b><a href="#O1">'), page.index('<b>A9</b><a href="#O2">'))
        self.assertIn("Identifiants A8, A9 posés par ce rendu", page)

    def test_le_registre_refuse_ce_qui_trierait_de_travers(self):
        from livrables import lire_registre
        for retouche in (lambda o: o[0].update(roi="énorme"), lambda o: o[0].update(effort_min=-5),
                         lambda o: o[0].update(gain_min="beaucoup"), lambda o: o[0].update(action_id="X1"),
                         lambda o: o[1]["actions"][1].update(action_id="A1"),
                         lambda o: o[1].update(action="et aussi ça"), lambda o: o[1].update(actions="A2")):
            registre = copy.deepcopy(self.registre)
            retouche(registre["observations"])
            with self.assertRaises(ValueError):
                lire_registre(registre)

    def test_l_etat_des_actions_ef10(self):
        registre = copy.deepcopy(self.registre)
        registre["observations"][0]["action_state"] = "fait le 13/12 : règle 16"
        registre["observations"][1]["actions"][1]["action_state"] = "abandonné : le relais refuse déjà"
        vues = render(registre)
        page = vues["rex.html"]
        self.assertIn('<span class="pill ok">✓ fait le 13/12 : règle 16</span>', page)
        self.assertIn('<span class="pill off barre">abandonné : le relais refuse déjà</span>', page)
        self.assertIn("1 faite, 1 abandonnée, 1 à porter.", page)
        self.assertIn("<span>Actions faites</span><b>1/3</b>", page)
        self.assertIn("| A1 | O1 | lister les secrets au plan, avant la vague 1 | 40 min | 10 min — une ligne au gabarit du plan | "
                      "40 min — l'attente d'un secret au premier départ | élevé (calculé) | ✓ fait le 13/12 : règle 16 |", vues["rex.md"])
        self.assertNotIn("Actions faites", render(self.registre)["rex.html"])                 # sans état, ni pastille ni chiffre

    def test_rex_md_porte_le_tableau_trie(self):
        rex = render(self.registre)["rex.md"]
        self.assertLess(rex.index("## Actions à porter"), rex.index("## Observations"))
        self.assertLess(rex.index("| A2 | O2 |"), rex.index("| A1 | O1 |"))
        self.assertLess(rex.index("| A1 | O1 |"), rex.index("| A3 | O2 |"))
        self.assertIn("| A3 | O2 | refuser une seconde revue sur un SHA déjà relu | 25 min | 1 h 00 — un garde au relais | 25 min | faible |", rex)
        self.assertIn("| A1 — lister les secrets au plan, avant la vague 1 |", rex)

    def test_le_texte_d_une_action_est_echappe(self):
        registre = copy.deepcopy(self.registre)
        registre["observations"][0]["action"] = "<img src=x onerror=alert(1)>"
        self.assertNotIn("<img src=x", render(registre)["rex.html"])


def question(n, auteur, texte, quand, a="humain"):
    return {"MessageId": n, "Version": 1, "Table": "chantier", "Quand": quand, "Auteur": auteur, "Destinataire": a,
            "Type": "QUESTION" if a == "humain" else "RÉPONSE", "Mission": "COM", "Texte": texte}


# Un chantier complet, de 10:00 à 13:40 (220 min). M1 est refusée à 10:40 et ne rend qu'à 11:20 (40 min de reprise),
# et dépasse 1,5 fois son « Prévu » de 45 min à partir de 11:07 jusqu'à son acceptation à 11:30 : les deux se
# recouvrent, l'union fait 50 min. WSL redémarre de 11:45 à 12:05, la PO attend l'humain de 12:10 à 12:20, et O2
# déclare 25 min sans date : 50 + 20 + 10 + 25 = 105 min perdues, 115 utiles, 52 %.
COMPLET = [
    fait(1, "MISSION", "M1", "orchestrateur", "MISSION M1", "2026-11-01T10:00:00"),
    fait(2, "MISSION", "M2", "orchestrateur", "MISSION M2", "2026-11-01T10:00:00"),
    fait(3, "RÉSULTAT", "M2", "cluster-a-tech-2", "RÉSULTAT M2", "2026-11-01T10:20:00"),
    fait(4, "REVUE", "M2", "cluster-a-tech", f"REVUE M2 — ACCEPTÉ, sur {SHA_B}", "2026-11-01T10:25:00"),
    fait(5, "RÉSULTAT", "M1", "cluster-a-tech", "RÉSULTAT M1", "2026-11-01T10:30:00"),
    fait(6, "REVUE", "M1", "cluster-a-tech-2", f"REVUE M1 — REFUSÉ, sur {SHA_A}", "2026-11-01T10:40:00"),
    fait(7, "RÉSULTAT", "M1", "cluster-a-tech", "RÉSULTAT M1, repris", "2026-11-01T11:20:00"),
    fait(8, "REVUE", "M1", "cluster-a-tech-2", f"REVUE M1 — ACCEPTÉ, sur {SHA_A}", "2026-11-01T11:30:00"),
    fait(9, "MISSION", "I1", "orchestrateur", "MISSION I1", "2026-11-01T11:30:00"),
    fait(10, "RÉSULTAT", "I1", "cluster-a-tech-2", "RÉSULTAT I1", "2026-11-01T11:50:00"),
    fait(11, "REVUE", "I1", "cluster-a-tech", f"REVUE I1 — ACCEPTÉ, sur {SHA_A}", "2026-11-01T12:00:00"),
    question(12, "cluster-a-po", "QUESTION — le ton de la note ?", "2026-11-01T12:10:00"),
    question(13, "humain", "le vouvoiement", "2026-11-01T12:20:00", a="cluster-a-po"),
    fait(14, "MISSION", "COM", "orchestrateur", "MISSION COM", "2026-11-01T13:00:00"),
    fait(15, "RÉSULTAT", "COM", "cluster-a-po", "RÉSULTAT COM", "2026-11-01T13:30:00"),
    fait(16, "REVUE", "COM", "cluster-a-qa", f"REVUE COM — ACCEPTÉ, sur {SHA_A}", "2026-11-01T13:40:00"),
]
ARRETS = [{"Qui": "", "Nature": "WSL redémarré", "Debut": "2026-11-01T11:45:00", "Fin": "2026-11-01T12:05:00"}]


class IndicateursDuRex(unittest.TestCase):
    """Épic 266 de KoA (issue #39, CDC-REX-1, J2) : qualité, rapidité et coût en étoiles, et le quota au suivi (NF6)."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))
        self.registre["observations"][0]["defect_reached"] = "develop"

    def ancien(self):
        """Un registre d'avant la J2 : ni quota, ni défaut déclaré, ni temps perdu."""
        registre = copy.deepcopy(self.registre)
        del registre["quota_week"], registre["kpi_rex"]
        for o in registre["observations"]:
            o.pop("defect_reached", None), o.pop("lost_min", None)
        return registre

    def indicateurs(self, registre, *args):
        from livrables import CLES_KPI, indicateurs_rex, lire_arrets, lire_evenements, lire_registre, suivre
        registre = lire_registre(copy.deepcopy(registre))
        evenements = args[0] if args else None
        faits = lire_evenements(evenements) if evenements is not None else None
        suivi = suivre(registre["missions"], faits or [])
        from livrables import attentes_humain
        attentes = attentes_humain(faits) if faits else []
        borne = max(f["quand"] for f in faits) if faits else None
        retenues = [o for o in registre["observations"] if not o.get("duplicate_of")]
        kpis = indicateurs_rex(registre, retenues, registre["missions"], suivi, faits, borne,
                               args[1] if len(args) > 1 else None, attentes, lire_arrets(args[2] if len(args) > 2 else None))
        self.assertEqual([k["cle"] for k in kpis], list(CLES_KPI))
        return {k["cle"]: k for k in kpis}

    # --- Un registre complet ---

    def test_qualite_cinq_moins_les_retraits(self):
        q = self.indicateurs(self.registre)["qualite"]
        self.assertEqual(q["etoiles"], 4)                                   # develop cassé ; la porte ne retire rien
        self.assertEqual(q["valeur"], "1/1 critères · 0 défaut livré au métier")
        self.assertIn("develop cassé (O1) −1", q["detail"])
        self.assertIn("arrêtés à la porte : 1", q["detail"])
        registre = copy.deepcopy(self.registre)
        registre["observations"][1]["defect_reached"] = "metier"
        registre["acceptance"].append({"criterion": "le tableau de bord s'affiche", "state": "non réalisé"})
        q = self.indicateurs(registre)["qualite"]
        self.assertEqual((q["etoiles"], q["valeur"]), (1, "1/2 critères · 1 défaut livré au métier"))   # 5 − 1 − 2 − 1

    def test_rapidite_compte_une_seule_fois_chaque_minute_perdue(self):
        r = self.indicateurs(self.registre, COMPLET, None, ARRETS)["rapidite"]
        self.assertEqual(r["valeur"], "52 % du temps utile (1 h 55 / 3 h 40)")
        self.assertEqual(r["etoiles"], 2)
        # Les trois plus gros postes, chacun mesuré seul : la reprise et le dépassement se recouvrent, l'union ne le compte qu'une fois.
        self.assertIn("Perdus : reprise après refus (M1, REVUE n°6) 40 min; dérive O2 25 min; dépassement du Prévu (M1) 22 min.", r["detail"])
        self.assertNotIn("arrêt", r["detail"])                               # 20 min : le quatrième

    def test_une_fiche_mise_en_file_se_mesure_a_son_prevu_cumule(self):
        # Issue #48 de KoA : deux fiches à la même minute, 35 min chacune au registre ; la seconde attend son tour.
        self.registre["missions"] = [{"id": "M1", "estimate_min": 35}, {"id": "M2", "estimate_min": 35}]
        self.registre["observations"] = []
        faits = [dict(fait(1, "MISSION", "M1", "orch", "MISSION M1 — a", "2026-11-01T10:00:00"), PrevuMin=35),
                 dict(fait(2, "MISSION", "M2", "orch", "MISSION M2 — b", "2026-11-01T10:00:00"), PrevuMin=70),
                 fait(3, "REVUE", "M1", "qa", f"REVUE M1 — ACCEPTÉ, sur {SHA_A}", "2026-11-01T10:35:00"),
                 fait(4, "REVUE", "M2", "qa", f"REVUE M2 — ACCEPTÉ, sur {SHA_A}", "2026-11-01T11:10:00")]
        self.assertNotIn("dépassement", self.indicateurs(self.registre, faits, None, [])["rapidite"]["detail"])
        self.assertIn('<b class="duree ok">1 h 10</b>', render(self.registre, faits)["suivi.html"])
        # Sans « Prévu » dans la fiche, le registre fait foi : 70 − 1,5 × 35.
        nus = [{k: v for k, v in f.items() if k != "PrevuMin"} for f in faits]
        self.assertIn("dépassement du Prévu (M2) 17 min", self.indicateurs(self.registre, nus, None, [])["rapidite"]["detail"])

    def test_une_fiche_renvoyee_repart_de_son_envoi(self):
        from livrables import duree_attendue, lire_evenements
        faits = lire_evenements([dict(fait(1, "MISSION", "M1", "orch", "MISSION M1 — a", "2026-11-01T10:00:00"), PrevuMin=30),
                                 dict(fait(2, "MISSION", "M1", "orch", "MISSION M1 — a", "2026-11-01T11:00:00"), PrevuMin=15)])
        mission = {"id": "M1", "estimate_min": 40}
        self.assertEqual(duree_attendue(mission, suivre([mission], faits)["M1"]), 75)

    def test_une_reponse_relayee_ferme_l_attente_et_une_attente_ouverte_se_signale(self):
        # Issue #49 de KoA : KoA transmet le relais, quel que soit l'en-tête de son message.
        from livrables import attentes_humain, lire_evenements
        question = dict(fait(1, "QUESTION", None, "orch", "QUESTION — PLAN à valider", "2026-11-01T10:00:00"), Destinataire="humain")

        def relais(texte):
            return fait(2, "RELAIS", None, "orch", texte, "2026-11-01T11:30:00")

        def fin(*faits):
            return attentes_humain(lire_evenements(list(faits)))[0]["fin"]

        self.assertEqual(f"{fin(question, relais('validé par l’humain, départ vert')):%H:%M}", "11:30")
        self.assertEqual(f"{fin(question, relais('l’humain a tranché (reçue à 10:02) : lancé')):%H:%M}", "10:02")
        self.assertEqual(f"{fin(question, relais('l’humain a tranché (reçue à 99:02) : lancé')):%H:%M}", "11:30")
        # Plus tôt que la question : la fermeture ne remonte pas avant l'ouverture.
        self.assertEqual(f"{fin(question, relais('l’humain a tranché (reçue à 09:00) : lancé')):%H:%M}", "10:00")
        self.assertTrue(any("n°1 de @orch" in s for s in signaux(self.registre, lire_evenements([question]))))
        self.assertFalse(any("encore ouverte" in s for s in signaux(self.registre, lire_evenements([question, relais("l’humain a validé")]))))

    def test_rapidite_sans_les_arrets_le_dit(self):
        r = self.indicateurs(self.registre, COMPLET)["rapidite"]
        self.assertEqual(r["valeur"], "61 % du temps utile (2 h 15 / 3 h 40)")    # les 20 min de WSL ne sont pas reçues
        self.assertEqual(r["etoiles"], 3)
        self.assertIn("Arrêts du Journal de KoA non reçus", r["detail"])

    def test_une_derive_datee_entre_dans_l_union(self):
        registre = copy.deepcopy(self.registre)
        registre["observations"][1].update(lost_from="2026-11-01T11:50", lost_to="2026-11-01T12:15")   # couvre WSL et 5 min d'attente
        r = self.indicateurs(registre, COMPLET, None, ARRETS)["rapidite"]
        # 50 + (11:45 → 12:20, WSL, dérive et attente réunis) = 85 min perdues ; datée, la dérive ne s'ajoute plus à part.
        self.assertEqual(r["valeur"], "61 % du temps utile (2 h 15 / 3 h 40)")
        self.assertIn("dérive O2 25 min", r["detail"])

    def test_cout_relevé_au_lancement_et_a_la_cloture(self):
        c = self.indicateurs(self.registre)["cout"]
        self.assertEqual((c["etoiles"], c["valeur"], c["estimation"]), (4, "8 % du quota de la semaine", False))
        self.assertIn("52 % au lancement (01/11 09:30), 60 % à la clôture (01/11 14:00)", c["detail"])

    def test_la_page_porte_trois_cartes_avant_le_bandeau(self):
        page = render(self.registre, COMPLET, COUTS, None, ARRETS)["rex.html"]
        self.assertLess(page.index('<div class="indicateurs">'), page.index('<div class="bandeau">'))
        self.assertLess(page.index("</header>"), page.index('<div class="indicateurs">'))
        self.assertIn('<article class="indicateur note4" id="kpi-qualite"><span class="lbl">Qualité</span>'
                      '<div class="etoiles" role="img" aria-label="4 sur 5"><span aria-hidden="true">★★★★☆</span><b>4/5</b></div>', page)
        self.assertIn('id="kpi-rapidite"', page)
        self.assertIn('<details><summary>Barème</summary>', page)
        self.assertIn("Tours hors mission : 67 %.", page)                    # le détail du coût
        self.assertIn(".indicateur.note3 { --note: #e8d36a; }", page)
        self.assertIn("@media (max-width: 820px) { .indicateurs { grid-template-columns: 1fr; }", page)

    def test_rex_md_porte_les_trois_notes(self):
        rex = render(self.registre, COMPLET, None, None, ARRETS)["rex.md"]
        self.assertLess(rex.index("## Indicateurs"), rex.index("## Actions à porter"))
        self.assertIn("| Qualité | ★★★★☆ (4/5) | 1/1 critères · 0 défaut livré au métier |", rex)
        self.assertIn("| Rapidité | ★★☆☆☆ (2/5) | 52 % du temps utile (1 h 55 / 3 h 40) |", rex)
        self.assertIn("| Coût | ★★★★☆ (4/5) | 8 % du quota de la semaine |", rex)

    # --- Un registre ancien ---

    def test_un_registre_ancien_dit_non_mesure_sans_inventer_de_note(self):
        vues = render(self.ancien())
        page = vues["rex.html"]
        self.assertEqual(page.count('<b>non mesuré</b>'), 3)
        self.assertEqual(page.count('aria-label="non mesuré"'), 3)
        self.assertNotIn("/5</b>", page)
        self.assertIn("Aucun défaut déclaré (defect_reached des observations).", page)
        self.assertIn("| Qualité | non mesuré | non mesuré |", vues["rex.md"])
        self.assertNotIn("Quota", vues["suivi.html"])

    def test_un_registre_ancien_garde_le_reste_de_son_rex(self):
        from livrables import cartes_indicateurs
        avant = render(self.ancien())["rex.html"]
        self.assertIn('<td class="mono" id="A1">A1</td>', render(dict(self.ancien(), observations=[
            {"id": "O1", "fact": "f", "action": "a"}]))["rex.html"])
        self.assertIn(cartes_indicateurs([]), avant)

    # --- Le renouvellement du quota ---

    def quota(self, **q):
        registre = copy.deepcopy(self.registre)
        registre["quota_week"] = q
        return self.indicateurs(registre)["cout"]

    def test_un_renouvellement_releve_juste_avant_se_compte_exactement(self):
        c = self.quota(start={"at": "2026-11-03T10:00", "pct": 90, "resets_at": "2026-11-04T08:00"},
                       before_reset=[{"at": "2026-11-04T07:50", "pct": 97}],
                       end={"at": "2026-11-04T12:00", "pct": 6})
        self.assertEqual((c["valeur"], c["etoiles"], c["estimation"]), ("13 % du quota de la semaine", 3, False))

    def test_un_renouvellement_sans_releve_avant_s_estime_et_jamais_en_negatif(self):
        c = self.quota(start={"at": "2026-11-03T10:00", "pct": 90, "resets_at": "2026-11-04T08:00"},
                       end={"at": "2026-11-04T12:00", "pct": 6})
        # 6 % en 4 h après le renouvellement ; 22 h avant, au même rythme, mais pas plus que les 10 % qui restaient.
        self.assertEqual((c["valeur"], c["etoiles"], c["estimation"]), ("≈ 16 % du quota de la semaine", 3, True))
        c = self.quota(start={"at": "2026-11-03T10:00", "pct": 80}, end={"at": "2026-11-04T12:00", "pct": 5})
        self.assertEqual((c["valeur"], c["estimation"]), ("≈ 5 % du quota de la semaine", True))

    def test_sans_releve_au_lancement_le_prorata_des_jetons_ponderes(self):
        registre = copy.deepcopy(self.registre)
        registre["quota_week"] = {"end": {"at": "2026-11-01T14:00", "pct": 40}}
        couts = dict(COUTS, Semaine={"Entree": 480, "CacheLu": 25_600_000, "CacheCree": 440_000, "Sortie": 160_000})
        c = self.indicateurs(registre, None, couts)["cout"]
        self.assertEqual((c["valeur"], c["etoiles"], c["estimation"]), ("≈ 10 % du quota de la semaine", 4, True))
        self.assertIn("25 % des jetons pondérés de la semaine", c["detail"])
        page = render(registre, None, couts)["rex.html"]
        self.assertIn('<span class="pill todo">estimation</span>', page)
        self.assertEqual(self.indicateurs(registre, None, COUTS)["cout"]["etoiles"], None)   # sans la semaine, rien

    # --- Une note posée à la main contre une note calculée ---

    def test_une_note_posee_remplace_la_calculee_et_le_dit(self):
        registre = copy.deepcopy(self.registre)
        registre["kpi_rex"] = [{"cle": "qualite", "etoiles": 2, "valeur": "release refaite deux fois", "detail": "", "formule": ""}]
        q = self.indicateurs(registre)["qualite"]
        self.assertEqual((q["etoiles"], q["calculee"], q["posee"], q["valeur"]), (2, 4, True, "release refaite deux fois"))
        vues = render(registre)
        self.assertIn('<span class="pill run">note posée par l’orchestrateur</span>', vues["rex.html"])
        self.assertIn("Note calculée : 4/5.", vues["rex.html"])
        self.assertIn("| Qualité | ★★☆☆☆ (2/5, note posée par l'orchestrateur, calculée : 4/5) | release refaite deux fois |",
                      vues["rex.md"])

    def test_une_note_posee_sur_ce_qui_ne_se_mesure_pas(self):
        registre = copy.deepcopy(self.ancien())
        registre["kpi_rex"] = [{"cle": "rapidite", "etoiles": 3}]
        r = self.indicateurs(registre)["rapidite"]
        self.assertEqual((r["etoiles"], r["calculee"]), (3, None))
        self.assertIn("Le calcul ne la mesure pas.", render(registre)["rex.html"])

    # --- Le quota au bandeau du suivi (critère 7) ---

    def test_le_quota_parait_au_suivi_des_le_releve_du_lancement(self):
        registre = copy.deepcopy(self.registre)
        del registre["quota_week"]["end"]
        self.assertIn('<div class="kpi"><span>Quota de la semaine</span><b>52 %</b><small>relevé au lancement · consommé : au '
                      'prochain relevé</small></div>', render(registre)["suivi.html"])
        self.assertIn('<div class="kpi"><span>Quota consommé</span><b>8 %</b><small>de la semaine, depuis le lancement · 60 % au '
                      '01/11 14:00</small></div>', render(self.registre)["suivi.html"])
        c = self.indicateurs(registre)["cout"]
        self.assertEqual(c["etoiles"], None)
        self.assertIn("Relevé au lancement : 52 %.", c["detail"])

    # --- La forme ---

    def test_le_registre_refuse_ce_qui_noterait_de_travers(self):
        from livrables import lire_registre
        for retouche in (lambda r: r["quota_week"]["start"].update(pct=140), lambda r: r["quota_week"]["end"].update(at="hier"),
                         lambda r: r.update(quota_week=[52]), lambda r: r.update(kpi_rex=[{"cle": "qualite", "etoiles": 7}]),
                         lambda r: r.update(kpi_rex=[{"cle": "bonheur", "etoiles": 3}]),
                         lambda r: r.update(kpi_rex=[{"cle": "cout", "etoiles": 3}, {"cle": "cout", "etoiles": 4}]),
                         lambda r: r["observations"][0].update(defect_reached="prod"),
                         lambda r: r["observations"][0].update(lost_min=-1),
                         lambda r: r["observations"][0].update(lost_from="2026-11-01T10:00"),
                         lambda r: r["observations"][0].update(lost_from="2026-11-01T10:00", lost_to="2026-11-01T09:00")):
            registre = copy.deepcopy(self.registre)
            retouche(registre)
            with self.assertRaises(ValueError):
                lire_registre(registre)

    def test_memes_entrees_memes_octets(self):
        self.assertEqual(render(self.registre, COMPLET, COUTS, None, ARRETS), render(self.registre, COMPLET, COUTS, None, ARRETS))

    def test_la_ligne_de_commande_lit_les_arrets(self):
        with tempfile.TemporaryDirectory() as d:
            chemins = {}
            for nom, contenu in (("chantier.json", self.registre), ("evenements.json", COMPLET), ("arrets.json", ARRETS)):
                chemins[nom] = Path(d) / nom
                chemins[nom].write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")
            sortie = Path(d) / "genere"
            r = subprocess.run([sys.executable, str(SCRIPT), str(chemins["chantier.json"]), "--output", str(sortie),
                                "--evenements", str(chemins["evenements.json"]), "--arrets", str(chemins["arrets.json"])],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(0, r.returncode, r.stdout + r.stderr)
            self.assertIn("| Rapidité | ★★☆☆☆ (2/5) | 52 % du temps utile (1 h 55 / 3 h 40) |", (sortie / "rex.md").read_text(encoding="utf-8"))


class SignauxDuRex(unittest.TestCase):
    """Épic 266 de KoA (issue #39, CDC-REX-1, EF9, J3) : chantier_actualiser rappelle ce que le REX lira, au moment où
    l'orchestrateur peut encore le relever — et chaque signal se tait au registre, même quand l'humain ne répond pas."""

    def setUp(self):
        self.registre = json.loads(MODELE.read_text(encoding="utf-8"))

    def dits(self, registre, evenements=None):
        from livrables import lire_evenements
        render(registre, evenements)
        return " ".join(signaux(registre, lire_evenements(evenements) if evenements is not None else None))

    def test_le_modele_complet_ne_signale_rien_en_cours_ni_clos(self):
        self.assertEqual(self.dits(copy.deepcopy(self.registre), JOURNAL), "")
        self.assertEqual(self.dits(dict(copy.deepcopy(self.registre), closed=True), JOURNAL), "")

    def test_un_chantier_lance_sans_releve_le_reclame(self):
        registre = copy.deepcopy(self.registre)
        del registre["quota_week"]
        self.assertIn("Quota non relevé au lancement (quota_week.start)", self.dits(registre, JOURNAL))
        self.assertIn("KoA ne lit pas le compte", self.dits(copy.deepcopy(registre), JOURNAL))

    def test_avant_le_lancement_rien_ne_se_reclame(self):
        registre = copy.deepcopy(self.registre)
        del registre["quota_week"]
        self.assertNotIn("Quota", self.dits(copy.deepcopy(registre), []))
        self.assertNotIn("Quota", self.dits(copy.deepcopy(registre)))

    def test_sans_journal_une_mission_partie_au_registre_lance_le_chantier(self):
        registre = copy.deepcopy(self.registre)
        del registre["quota_week"]
        registre["missions"][0]["state"] = "en cours"
        self.assertIn("Quota non relevé au lancement", self.dits(registre))

    def test_un_releve_refuse_s_ecrit_null_et_se_tait(self):
        registre = copy.deepcopy(self.registre)
        registre["quota_week"] = {"start": None}
        self.assertEqual(self.dits(registre, JOURNAL), "")
        self.assertIn("non mesuré", render(registre, JOURNAL)["rex.md"])
        clos = dict(copy.deepcopy(registre), closed=True)
        self.assertIn("Quota non relevé à la clôture (quota_week.end)", self.dits(clos, JOURNAL))
        clos["quota_week"]["end"] = None
        self.assertEqual(self.dits(clos, JOURNAL), "")

    def test_une_action_sans_identifiant_donne_le_numero_a_recopier(self):
        registre = copy.deepcopy(self.registre)
        del registre["observations"][0]["action_id"]
        dit = self.dits(registre)
        self.assertIn("Action(s) sans identifiant (action_id) : O1 → A4.", dit)
        self.assertIn("A4", render(copy.deepcopy(registre))["rex.md"])

    def test_au_rex_une_action_sans_roi_se_signale(self):
        registre = dict(copy.deepcopy(self.registre), closed=True)
        del registre["observations"][0]["gain_min"]
        self.assertIn("Action(s) sans ROI : A1 (O1).", self.dits(registre))
        # En cours de chantier, le ROI ne se réclame pas encore : il s'estime au REX.
        self.assertNotIn("sans ROI", self.dits(dict(copy.deepcopy(registre), closed=False)))

    def test_au_rex_des_defauts_sans_niveau_d_atteinte_se_signalent(self):
        registre = dict(copy.deepcopy(self.registre), closed=True)
        for o in registre["observations"]:
            del o["defect_reached"]
        self.assertIn("niveau d'atteinte (defect_reached)", self.dits(copy.deepcopy(registre)))
        registre["kpi_rex"] = [{"cle": "qualite", "etoiles": 4}]
        self.assertNotIn("defect_reached", self.dits(registre))

    def test_un_registre_ancien_se_genere_et_ne_reclame_que_ce_qui_manque(self):
        registre = copy.deepcopy(self.registre)
        del registre["quota_week"], registre["kpi_rex"]
        for o in registre["observations"]:
            for cle in ("action_id", "effort", "effort_min", "gain", "gain_min", "roi", "action_state", "lost_min",
                        "defect_reached"):
                o.pop(cle, None)
            for a in o.get("actions", []):
                for cle in ("action_id", "effort", "effort_min", "gain_min", "roi"):
                    a.pop(cle, None)
        registre["closed"] = True
        dit = self.dits(registre, JOURNAL)
        for attendu in ("sans identifiant", "Quota non relevé à la clôture", "sans ROI", "defect_reached"):
            self.assertIn(attendu, dit)

    def test_la_ligne_de_commande_lit_le_lancement_au_journal(self):
        registre = copy.deepcopy(self.registre)
        del registre["quota_week"]
        with tempfile.TemporaryDirectory() as d:
            chemin, journal = Path(d) / "chantier.json", Path(d) / "evenements.json"
            chemin.write_text(json.dumps(registre), encoding="utf-8")
            journal.write_text(json.dumps(JOURNAL), encoding="utf-8")
            r = subprocess.run([sys.executable, str(SCRIPT), str(chemin), "--output", d, "--evenements", str(journal)],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("Quota non relevé au lancement", " ".join(json.loads(r.stdout)["signaux"]))
            sans = subprocess.run([sys.executable, str(SCRIPT), str(chemin), "--output", d], capture_output=True,
                                  text=True, encoding="utf-8")
            self.assertEqual(json.loads(sans.stdout)["signaux"], [])
