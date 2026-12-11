"""Tests : une version par client (profils isolés), employés, comptabilité, mémoire de Jarvis alimentée par les données du client. Données FICTIVES."""
import datetime as dt

import pytest

from jarvis_chantiers import comptabilite, connaissances, contacts, dossiers, employes, profils, synchro_memoire
from jarvis_chantiers.extraction import extraire_devis
from jarvis_chantiers.reglages import charger_reglages


@pytest.fixture()
def deux_clients(tmp_path, monkeypatch):
    monkeypatch.setenv(profils.VARIABLE_RACINE, str(tmp_path / "Jarvis"))
    a, b = profils.creer("Client A"), profils.creer("Client B")
    return a, b, charger_reglages(profils.fichier_reglages(a)), charger_reglages(profils.fichier_reglages(b))


def test_profils_isoles_donnees_et_ports(deux_clients):
    a, b, ra, rb = deux_clients
    assert profils.lister() == ["Client A", "Client B"]
    assert ra["dossier_des_chantiers"] != rb["dossier_des_chantiers"] and "Client A" in ra["dossier_des_chantiers"]
    assert ra["port_interface"] != rb["port_interface"]  # deux Jarvis peuvent tourner en même temps
    with pytest.raises(ValueError):
        profils.creer("client a")  # même nom à la casse près : refusé, le client existant n'est jamais écrasé
    dossiers.creer_dossier(ra, extraire_devis("Client\nMme Claire Dupont\n\nTotal TTC : 1 000,00 €"))
    contacts.ajouter_contact(ra, "client", "Claire Dupont")
    employes.ajouter(ra, "Paul Martin", poste="Couvreur")
    comptabilite.ajouter_ecriture(ra, "2026-03-05", "entree", "Acompte", 500)
    assert dossiers.lister_chantiers(rb) == [] and contacts.charger_contacts(rb)["contacts"] == []
    assert employes.charger(rb)["employes"] == [] and comptabilite.charger(rb)["ecritures"] == []
    connaissances.ajouter(ra, __file__ and _fichier_texte(ra), texte="Tarif secret du client A : 85 euros le metre carre de tuiles.")
    assert not connaissances.repondre(rb, "tarif tuiles metre carre")["sait"]  # la mémoire de B ne voit pas celle de A


def _fichier_texte(reglages):
    from pathlib import Path

    f = Path(reglages["dossier_des_chantiers"]).parent / "tarifs.txt"
    f.write_text("x", encoding="utf-8")
    return f


def test_comptabilite_mois_solde_tva_justificatifs_factures(deux_clients, tmp_path):
    ra = deux_clients[2]
    comptabilite.ajouter_ecriture(ra, "2026-03-05", "entree", "Acompte Dupont", 1200, 20)
    d1 = comptabilite.ajouter_ecriture(ra, "2026-03-10", "depense", "Tuiles", 600, 20)
    comptabilite.ajouter_ecriture(ra, "2026-03-12", "depense", "Essence", 60, 20)
    comptabilite.ajouter_ecriture(ra, "2026-04-01", "depense", "Autre mois", 100, 20)
    r = comptabilite.resume_mois(ra, "2026-03")
    assert (r["entrees"], r["depenses"], r["solde"]) == (1200.0, 660.0, 540.0)
    assert r["tva_recuperable"] == 0 and r["tva_a_justifier"] == 110.0 and len(r["sans_justificatif"]) == 2  # pas de justificatif : TVA non comptée
    ticket = tmp_path / "ticket.pdf"
    ticket.write_bytes(b"%PDF-1.4 test")
    dest = comptabilite.ajouter_justificatif(ra, d1["id"], ticket)
    assert dest.exists() and ticket.exists() and "2026-03" in str(dest)
    r = comptabilite.resume_mois(ra, "2026-03")
    assert r["tva_recuperable"] == 100.0 and r["tva_a_justifier"] == 10.0
    f = comptabilite.ajouter_facture(ra, "Mme Dupont", "F-1", 2400, "2026-03-01", "2026-03-31")
    late = comptabilite.a_payer(ra, dt.date(2026, 4, 10))
    assert late[0]["retard_jours"] == 10
    comptabilite.marquer_payee(ra, f["id"], "2026-04-12")
    assert comptabilite.a_payer(ra) == [] and comptabilite.resume_mois(ra, "2026-04")["entrees"] == 2400.0
    assert "justificatifs" in comptabilite.RAPPEL_JUSTIFICATIFS
    with pytest.raises(ValueError):
        comptabilite.ajouter_ecriture(ra, "2026-13-01", "depense", "x", 5)


def test_employes_et_memoire_de_jarvis(deux_clients):
    ra = deux_clients[2]
    e = employes.ajouter(ra, "Paul Martin", poste="Couvreur", telephone="0611223344")
    d = employes.charger(ra)
    contacts.ajouter_case(employes.trouver(d, e["id"]), "Permis", "B")
    employes.sauver(ra, d)
    contacts.ajouter_contact(ra, "entreprise_cliente", "SARL Toitures Exemple")
    comptabilite.ajouter_ecriture(ra, "2026-03-10", "depense", "Tuiles", 600, 20)
    resultat = synchro_memoire.synchroniser(ra)
    assert resultat["Employés"] >= 1 and resultat["Clients et entreprises"] >= 1 and resultat["Comptabilité"] >= 1 and resultat["Fiche entreprise"] == 0
    rep = connaissances.repondre(ra, "Quel est le poste de Paul Martin ?")
    assert rep["sait"] and "Couvreur" in rep["reponse"] and rep["sources"][0]["document"].startswith(synchro_memoire.PREFIXE)
    employes.ajouter(ra, "Léa Durand", poste="Plombier")
    synchro_memoire.synchroniser(ra)  # remplace, ne double pas
    assert len([x for x in connaissances.lister(ra) if x["nom"] == f"{synchro_memoire.PREFIXE}Employés.txt"]) == 1
    assert connaissances.repondre(ra, "Léa Durand plombier")["sait"]
