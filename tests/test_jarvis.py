"""Tests de Jarvis Chantiers (lancer : python -m pytest tests). Les devis ci-dessous sont des textes FICTIFS écrits pour les tests."""
from pathlib import Path

import pytest

from jarvis_chantiers import dossiers, marche
from jarvis_chantiers.extraction import champs_manquants, extraire_devis
from jarvis_chantiers.journal import noter
from jarvis_chantiers.reglages import charger_reglages

DEVIS_1 = """
SARL Toiture Exemple - SIRET 123 456 789 00012
Tel : 01 23 45 67 89 - contact@toiture-exemple.fr

DEVIS N° D-2026-0142
Date du devis : 12/03/2026
Validité : 12 avril 2026

Client
Mme Claire Dupont
12 rue des Lilas
75012 Paris

Adresse du chantier
8 chemin du Moulin
33000 Bordeaux

Début des travaux : 04/05/2026

Rénovation de toiture                    1 250,00 €
Total HT : 4 250,00 €
TVA 10 % : 425,00 €
Total TTC : 4 675,00 €
"""


def test_extraction_devis_complet():
    d = extraire_devis(DEVIS_1)
    assert d.numero == "D-2026-0142"
    assert d.date_devis == "2026-03-12"
    assert d.date_validite == "2026-04-12"
    assert d.date_debut_travaux == "2026-05-04"
    assert d.client == "Mme Claire Dupont"
    assert "rue des Lilas" in (d.client_adresse or "")
    assert d.chantier_code_postal == "33000" and d.chantier_ville == "Bordeaux"
    assert "contact@toiture-exemple.fr" in d.emails
    assert "0123456789" in d.telephones
    assert d.entreprise_siret == "12345678900012"
    assert (d.total_ht, d.tva, d.total_ttc) == (4250.0, 425.0, 4675.0)
    assert champs_manquants(d) == []


def test_extraction_ne_devine_pas():
    d = extraire_devis("Bonjour, voici un texte sans devis.")
    assert d.total_ttc is None and d.client is None
    assert "total TTC" in champs_manquants(d)


def test_ttc_calcule_si_manquant():
    d = extraire_devis("Total HT : 1 000,00 €\nTVA 20 % : 200,00 €")
    assert d.total_ttc == 1200.0


@pytest.fixture()
def reglages(tmp_path):
    r = charger_reglages()
    r["dossier_des_chantiers"] = str(tmp_path / "Mes chantiers")
    return r


def test_dossier_suivi_photos(reglages, tmp_path):
    devis = tmp_path / "devis.pdf"
    devis.write_bytes(b"%PDF-1.4 test")
    photo = tmp_path / "fin.jpg"
    photo.write_bytes(b"jpg")
    d = dossiers.creer_dossier(reglages, extraire_devis(DEVIS_1), devis)
    assert (d / "devis" / "devis.pdf").exists() and (d / "photos après").is_dir() and (d / "photos avant").is_dir()
    assert dossiers.lire_suivi(d)["etape"] == "devis reçu"
    assert dossiers.avancer(reglages, d) == "chantier en cours"
    assert dossiers.avancer(reglages, d) == "terminé"
    with pytest.raises(ValueError):
        dossiers.avancer(reglages, d)
    assert dossiers.ajouter_photos(reglages, d, [photo, photo]) == 2
    assert dossiers.ajouter_photos(reglages, d, [photo], "avant") == 1 and len(list((d / "photos avant").iterdir())) == 1
    assert photo.exists()  # l'original n'est pas touché
    d2 = dossiers.creer_dossier(reglages, extraire_devis(DEVIS_1))
    assert d2 != d  # jamais d'écrasement


def test_marche(reglages):
    for total in ("3 800,00", "4 675,00", "5 400,00"):
        dossiers.creer_dossier(reglages, extraire_devis(DEVIS_1.replace("4 675,00", total)))
    res = marche.comparer(marche.collecter(dossiers.lister_chantiers(reglages)))
    assert res["nombre"] == 3 and res["minimum"] == 3800.0 and res["maximum"] == 5400.0
    with pytest.raises(ValueError):
        marche.comparer([("seul", 100.0)])


def test_journal_sans_contenu(reglages):
    noter(reglages, "essai", nombre=3, client="Claire Dupont", etape="terminé")
    texte = (Path(reglages["dossier_des_chantiers"]) / "journal.txt").read_text(encoding="utf-8")
    assert "nombre=3" in texte and "Dupont" not in texte


def test_nom_et_adresse_sur_une_ligne():
    d = extraire_devis("Client\nMme Claire Dupont 12 rue des Lilas 75012 Paris\n\nTotal HT : 100,00 €")
    assert d.client == "Mme Claire Dupont" and "12 rue des Lilas" in (d.client_adresse or "")


def test_ecriture_reglages_et_sous_dossiers(tmp_path, reglages):
    from jarvis_chantiers.reglages_ecriture import ecrire_liste, ecrire_valeur

    f = tmp_path / "reglages.yaml"
    f.write_text("# commentaire à garder\nsous_dossiers:\n  - \"devis\"\n  - \"photos\"\nsignature: \"X\"\n", encoding="utf-8")
    ecrire_liste("sous_dossiers", ["devis", "mes photos", "Artisans"], f)
    ecrire_valeur("rangement_automatique_drive", True, f)
    texte = f.read_text(encoding="utf-8")
    assert "# commentaire à garder" in texte and '"Artisans"' in texte and "signature" in texte and "rangement_automatique_drive: true" in texte
    assert charger_reglages(f)["sous_dossiers"] == ["devis", "mes photos", "Artisans"]


def test_renommer_et_ajouter_sous_dossier(reglages):
    d = dossiers.creer_dossier(reglages, extraire_devis(DEVIS_1))
    assert dossiers.renommer_sous_dossier(reglages, "factures", "Factures payées") == 1
    assert (d / "Factures payées").is_dir() and not (d / "factures").exists()
    assert dossiers.ajouter_sous_dossier(reglages, "Contrats") == 1
    assert (d / "Contrats").is_dir()


def test_base_de_connaissances_cite_et_avoue_ne_pas_savoir(reglages, tmp_path):
    from jarvis_chantiers import connaissances

    f = tmp_path / "tarifs.txt"
    f.write_text("Tarifs 2026\n\nPose de tuiles : 85 euros le metre carre, main d oeuvre comprise.\n\nPeinture facade : 32 euros le metre carre.", encoding="utf-8")
    assert connaissances.ajouter(reglages, f) >= 1
    ok = connaissances.repondre(reglages, "Quel est le prix de la pose de tuiles ?")
    assert ok["sait"] and "85 euros" in ok["reponse"] and ok["sources"][0]["document"] == "tarifs.txt"
    non = connaissances.repondre(reglages, "Combien coute une piscine enterree ?")
    assert not non["sait"] and "Je ne sais pas" in non["reponse"]
    doc = connaissances.lister(reglages)[0]
    assert connaissances.retirer(reglages, doc["id"]) and f.exists()  # l'original n'est jamais touché
    assert not connaissances.repondre(reglages, "pose de tuiles")["sait"]


def test_devis_prepare_totaux_pdf_whatsapp(reglages):
    from urllib.parse import unquote

    from jarvis_chantiers import devis_prepare as dp

    d = dp.DevisPrepare(client="Mme Dupont", numero="D-1", lignes=[dp.Ligne("Toiture", 2, 1000, 10), dp.Ligne("Gouttières", 1, 300, 20)])
    assert (d.total_ht, d.total_tva, d.total_ttc) == (2300.0, 260.0, 2560.0)
    assert dp.verifier(dp.DevisPrepare(client="")) != []
    pdf = dp.creer_pdf(reglages, d)
    assert pdf.read_bytes().startswith(b"%PDF") and dp.creer_pdf(reglages, d) != pdf  # jamais d'écrasement
    assert dp.numero_whatsapp("06 12 34 56 78") == "33612345678" and dp.numero_whatsapp("abc") == ""
    lien = dp.lien_whatsapp(reglages, d, "0612345678")
    assert lien.startswith("https://wa.me/33612345678?text=") and "2 560,00" in unquote(lien)


def test_contacts_cases_perso_renommer_et_chantier(reglages):
    from jarvis_chantiers import contacts

    f = contacts.ajouter_contact(reglages, "client", "Claire Dupont", telephone="0612345678")
    d = contacts.charger_contacts(reglages)
    fiche = contacts.trouver(d, f["id"])
    cid = contacts.ajouter_case(fiche, "Code portail", "1234")
    contacts.renommer_case(fiche, cid, "Digicode")
    contacts.renommer_libelle(d, "telephone", "Mobile")
    fiche["chantiers"] = ["2026-03-12 Dupont"]
    contacts.sauver_contacts(reglages, d)
    d2 = contacts.charger_contacts(reglages)
    assert d2["libelles"]["telephone"] == "Mobile" and contacts.trouver(d2, f["id"])["extras"][cid]["libelle"] == "Digicode"
    assert len(contacts.contacts_du_chantier(reglages, "2026-03-12 Dupont")) == 1 and contacts.rechercher(d2, "1234")
    e = contacts.charger_entreprise(reglages)
    e["valeurs"].update(nom="Toiture Exemple", siret="123", tva="FR12345")
    contacts.sauver_entreprise(reglages, e)
    assert contacts.entreprise_pour_devis(reglages)["nom"] == "Toiture Exemple"
    contacts.retirer_contact(reglages, f["id"])
    assert contacts.charger_contacts(reglages)["contacts"] == []


def test_plusieurs_drive_passe_au_suivant_quand_plein(reglages, monkeypatch):
    from jarvis_chantiers import drives, google_acces

    d = dossiers.creer_dossier(reglages, extraire_devis(DEVIS_1))
    second = drives.ajouter(reglages, "Drive du bureau")
    monkeypatch.setattr(google_acces, "jeton_present", lambda s=None: True)
    assert [x["id"] for x in drives.lister(reglages)] == ["drive", second]
    espace = {"drive": 5 * 1024 * 1024, second: None}  # le premier est presque plein, le second illimité
    assert drives.placer(reglages, d, 1000, libre=lambda did: espace[did]) == second
    drives.choisir_pour_chantier(reglages, d, second)
    assert drives.ordre_de_preference(reglages, d)[0] == second
    espace["drive"] = 10**12
    espace[second] = 0
    assert drives.placer(reglages, d, 1000, libre=lambda did: espace[did]) == "drive"
    with pytest.raises(RuntimeError):
        drives.placer(reglages, d, 1000, libre=lambda did: 0)


def test_assistant_google_etapes_et_depot_du_fichier(reglages, tmp_path):
    import json

    from jarvis_chantiers import assistant_google as ag

    premiere = ag.etapes("gmail", False, False)
    assert [e["titre"] for e in premiere][0].startswith("Crée") and premiere[-1].get("connecter") and any(e.get("depot") for e in premiere)
    assert all(e["url"].startswith("https://console.cloud.google.com/") for e in premiere if e.get("url"))
    assert len(ag.etapes("agenda", True, False)) == 2 and len(ag.etapes("drive:ab12", True, True)) == 1
    texte = json.dumps([e["texte"] + e["titre"] for e in premiere])
    assert "OAuth" not in texte and "API" not in texte  # jamais de jargon pour le client
    bon = tmp_path / "Downloads" / "client_secret_123.apps.googleusercontent.com.json"
    bon.parent.mkdir()
    bon.write_text(json.dumps({"installed": {"client_id": "x", "client_secret": "y", "redirect_uris": ["http://localhost"]}}), encoding="utf-8")
    (tmp_path / "Downloads" / "client_secret_autre.json").write_text("{}", encoding="utf-8")
    assert ag.chercher_dans_telechargements(bon.parent) == bon
    reglages["fichier_client_google"] = str(tmp_path / "secrets" / "client_google.json")
    assert ag.ranger_fichier(reglages, bon).exists() and bon.exists()
    with pytest.raises(ValueError):
        ag.ranger_fichier(reglages, tmp_path / "Downloads" / "client_secret_autre.json")
