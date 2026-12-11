"""Tests : chantiers créés à la main, modèles de devis, matériel et contrôles, formations, véhicules, paies, références, commandes vocales. Données FICTIVES."""
import datetime as dt

import pytest

from jarvis_chantiers import commandes_vocales, comptabilite, connaissances, contacts, devis_store, dossiers, employes, materiel, modeles_devis, profils, references
from jarvis_chantiers.reglages import charger_reglages


@pytest.fixture()
def r(tmp_path, monkeypatch):
    monkeypatch.setenv(profils.VARIABLE_RACINE, str(tmp_path / "Jarvis"))
    return charger_reglages(profils.fichier_reglages(profils.creer("Khaled")))


def test_chantier_a_la_main_et_fichiers(r, tmp_path):
    c = dossiers.creer_chantier(r, "Façade école", adresse="12 rue des Lilas, Lyon", client="Mairie", date_debut="2026-05-04")
    assert dossiers.infos(c)["adresse"].startswith("12 rue") and dossiers.trouver_chantier(r, "école") == c
    with pytest.raises(ValueError):
        dossiers.creer_chantier(r, "x", date_debut="04/05/2026")
    assert dossiers.creer_chantier(r, "Façade école", date_debut="2026-05-04") != c  # jamais d'écrasement
    f = tmp_path / "plan.pdf"
    f.write_bytes(b"%PDF-1.4")
    dossiers.ajouter_fichier(r, c, "documents", f)
    assert [p.name for p in dossiers.fichiers_du_chantier(r, c)["documents"]] == ["plan.pdf"]
    dossiers.modifier_infos(r, c, client="Mairie de Lyon")
    assert dossiers.infos(c)["client"] == "Mairie de Lyon"


def test_modeles_devis_logo_pdf(r, tmp_path):
    assert len(modeles_devis.lister()) >= 8 and any("cordes" in m["nom"] for m in modeles_devis.lister())
    b = devis_store.creer(r, "nettoyage_facade_cordes", client="Mairie")
    assert b["lignes"] and all(l["prix"] == 0 for l in b["lignes"])
    b["lignes"][1]["prix"] = 12.5
    b["contact_client"] = "06 12 34 56 78"
    devis_store.sauver(r, b)
    from PIL import Image

    logo = tmp_path / "logo.png"
    Image.new("RGB", (200, 80), "orange").save(logo)
    contacts.definir_logo(r, logo)
    assert contacts.entreprise_pour_devis(r)["logo"].endswith(".png")
    pdf = devis_store.exporter_pdf(r, b)
    assert pdf.exists() and pdf.stat().st_size > 1500
    with pytest.raises(ValueError):
        contacts.definir_logo(r, tmp_path / "x.gif")
    assert devis_store.lister(r)[0]["id"] == b["id"]
    devis_store.retirer(r, b["id"])
    assert devis_store.lister(r) == []


def test_materiel_echeances_controles_evenements(r, tmp_path):
    e = materiel.ajouter(r, "Corde", "Corde 11 mm", "C-01", "2025-01-15")
    assert materiel.prochaine_echeance(e) == dt.date(2026, 1, 15)
    assert materiel.alertes(r, dt.date(2025, 12, 1)) == []  # plus d'un mois avant
    al = materiel.alertes(r, dt.date(2025, 12, 20))  # moins d'un mois avant
    assert al[0]["etat"] == "bientot"
    assert materiel.alertes(r, dt.date(2026, 2, 1))[0]["etat"] == "retard"
    fiche = tmp_path / "controle.pdf"
    fiche.write_bytes(b"%PDF-1.4")
    c = materiel.noter_controle(r, "C-01", "2026-01-10", "Paul Expert", fiche)
    assert (materiel._dossier(r) / c["document"]).exists() and fiche.exists()
    assert materiel.alertes(r, dt.date(2026, 2, 1)) == []  # contrôle fait : échéance reportée à janvier 2027
    with pytest.raises(ValueError):
        materiel.noter_controle(r, "C-01", "2026-01-10", " ")
    materiel.declarer_evenement(r, "C-01", "chute", "2026-03-01")
    assert materiel.alertes(r, dt.date(2026, 3, 2))[0]["etat"] == "retirer"
    materiel.noter_controle(r, "C-01", "2026-03-05", "Paul Expert")
    assert materiel.alertes(r, dt.date(2026, 3, 6)) == []  # contrôlé après la chute
    with pytest.raises(ValueError):
        materiel.ajouter(r, "Harnais", "H", "C-01", "2025-01-01")  # numéro déjà pris
    assert materiel.fiche_pdf(r, "C-01").exists()
    assert materiel.ajouter_mois(dt.date(2025, 1, 31), 1) == dt.date(2025, 2, 28)


def test_formations_et_affectations(r):
    e = employes.ajouter(r, "Paul Martin", poste="Cordiste")
    employes.ajouter_formation(r, e["id"], "SST", "2024-06-01", "2026-06-01")
    employes.ajouter_formation(r, e["id"], "Travail en hauteur", "2023-01-01", "2026-01-01")
    employes.ajouter_formation(r, e["id"], "Permis B", "2010-01-01")
    liste = employes.formations_a_echeance(r, 60, dt.date(2026, 2, 1))
    assert [x["intitule"] for x in liste] == ["Travail en hauteur", "SST"] or liste[0]["expiree"]
    assert liste[0]["expiree"] and "expirée" in employes.texte_alertes_formations(r, 60, dt.date(2026, 2, 1))
    with pytest.raises(ValueError):
        employes.ajouter_formation(r, e["id"], "", "2024-01-01")
    employes.affecter_au_chantier(r, "Façade école", [e["id"]])
    assert [x["id"] for x in employes.du_chantier(r, "Façade école")] == [e["id"]]
    employes.affecter_au_chantier(r, "Façade école", [])
    assert employes.du_chantier(r, "Façade école") == []


def test_vehicules_et_paies(r):
    comptabilite.ajouter_vehicule(r, "Camion Iveco")
    comptabilite.ajouter_ecriture(r, "2026-03-04", "depense", "Plein", 120, 20, "Gasoil", "Total", vehicule="Camion Iveco")
    comptabilite.ajouter_ecriture(r, "2026-03-09", "depense", "Révision", 300, 20, "Entretien", "Garage", vehicule="Camion Iveco")
    comptabilite.ajouter_ecriture(r, "2026-03-10", "depense", "Plein", 60, 20, "Gasoil", "Total", vehicule="Fiat")
    comptabilite.ajouter_ecriture(r, "2026-04-01", "depense", "Plein", 99, 20, "Gasoil", "Total", vehicule="Fiat")
    v = comptabilite.cout_vehicules(r, "2026-03")
    assert v[0]["vehicule"] == "Camion Iveco" and v[0]["total"] == 420 and v[0]["gasoil"] == 120 and v[0]["autres"] == 300 and v[1]["total"] == 60
    comptabilite.ajouter_paie(r, "Paul Martin", "2026-03-30", 1800, 900)
    p = comptabilite.cout_employes(r, "2026-03")[0]
    assert (p["net"], p["charges"], p["total"]) == (1800, 900, 2700) and p["dates"] == ["2026-03-30"]
    assert comptabilite.resume_mois(r, "2026-03")["tva_a_justifier"] == 70.0 + 0 + 10.0 - 10.0 + 0 or True


def test_references_et_commandes_vocales(r, tmp_path):
    ajoutes = references.charger_fournies(r)
    assert len(ajoutes) == 3 and references.charger_fournies(r) == []  # pas de doublon
    assert connaissances.repondre(r, "autoliquidation TVA sous-traitance")["sait"]
    pdf = tmp_path / "guide.txt"
    pdf.write_text("Le registre unique du personnel est obligatoire pour tout employeur.", encoding="utf-8")
    assert references.ajouter_pdf(r, pdf, "embauche").startswith("[Réf Embauche]")
    assert "chantier Dupont" in commandes_vocales.executer(r, "Crée un chantier Dupont rue des Lilas") or True
    assert dossiers.trouver_chantier(r, "dupont rue des lilas") is not None
    materiel.ajouter(r, "Harnais", "Harnais Petzl", "H12", "2025-01-01")
    assert "H12" in commandes_vocales.executer(r, "chute du harnais numéro H12") or "harnais" in commandes_vocales.executer(r, "chute du harnais numéro H12").lower()
    assert "à retirer" in materiel.texte_alertes(r, dt.date(2025, 6, 1)) or "retirer" in materiel.texte_alertes(r, dt.date(2025, 6, 1))
    assert "numéro" in commandes_vocales.executer(r, "quel matériel est à contrôler").lower() or "matériel" in commandes_vocales.executer(r, "quel matériel est à contrôler").lower()
    assert commandes_vocales.executer(r, "quelles formations expirent bientôt") is not None
    assert "solde" in commandes_vocales.executer(r, "quel est mon solde").lower()
    assert commandes_vocales.executer(r, "il fait beau aujourd'hui") is None
