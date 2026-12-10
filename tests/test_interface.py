"""Tests de l'interface (simulateur d'utilisateur NiceGUI) : la page s'affiche, les onglets, le rangement (renommer / ajouter) et les confirmations."""
import pytest
from nicegui.testing import User

from jarvis_chantiers import interface, reglages as module_reglages, reglages_ecriture


@pytest.fixture()
def reglages_isoles(tmp_path, monkeypatch):
    fichier = tmp_path / "reglages.yaml"
    fichier.write_text(
        'dossier_des_chantiers: "' + str(tmp_path / "chantiers").replace("\\", "/") + '"\nsous_dossiers:\n  - "devis"\n  - "photos de fin de chantier"\n  - "factures"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(module_reglages, "FICHIER_REGLAGES", fichier)
    monkeypatch.setattr(reglages_ecriture, "FICHIER_REGLAGES", fichier)
    original = module_reglages.charger_reglages
    monkeypatch.setattr(interface, "charger_reglages", lambda chemin=None: original(fichier))
    return fichier


async def test_page_et_onglets(user: User, reglages_isoles):
    await user.open("/")
    await user.should_see("Jarvis Chantiers")
    await user.should_see("Installer sur l'écran d'accueil")
    await user.should_see("Connexions")
    await user.should_see("Ajouter un Drive")
    await user.should_see("Calendly")
    user.find("Chantiers").click()
    await user.should_see("Déposer un devis ou une facture")
    await user.should_see("Aucun chantier pour le moment")
    user.find("Rangement").click()
    await user.should_see("factures")
    await user.should_see("Ajouter un dossier")


async def test_ajouter_un_dossier(user: User, reglages_isoles):
    await user.open("/")
    user.find("Rangement").click()
    user.find("Ajouter un dossier").click()
    await user.should_see("Nom du dossier")
    user.find("Nom du dossier").type("Contrats")
    user.find(marker="valider").click()
    await __import__("asyncio").sleep(0.5)
    assert '"Contrats"' in reglages_isoles.read_text(encoding="utf-8")


async def test_onglets_contacts_entreprise_formation_devis(user: User, reglages_isoles):
    await user.open("/")
    user.find("Contacts").click()
    await user.should_see("Ajouter un contact")
    await user.should_see("Clients")
    user.find("Entreprise").click()
    await user.should_see("Mon entreprise")
    await user.should_see("SIRET")
    await user.should_see("Ajouter une case")
    user.find("Former mon Jarvis").click()
    await user.should_see("Aucun document pour le moment")
    user.find("Devis").click()
    await user.should_see("Préparer le devis (PDF)")


async def test_question_sans_document_repond_je_ne_sais_pas(user: User, reglages_isoles):
    await user.open("/")
    user.find(kind=__import__("nicegui").ui.input).type("combien coute une toiture").trigger("keydown.enter")
    await user.should_see("Je ne sais pas")


async def test_connecter_gmail_ouvre_l_assistant(user: User, reglages_isoles, monkeypatch):
    from jarvis_chantiers import google_acces

    monkeypatch.setattr(google_acces, "jeton_present", lambda s=None: False)
    await user.open("/")
    user.find("Connecter").click()
    await user.should_see("Étape 1 sur")
    await user.should_see("Ouvrir Google")
    await user.should_see("Suivant")
