"""Tests de l'interface pour Khaled : ajouter un chantier, devis sur modèle, matériel, formations, véhicules, gros micro, bouton Télécharger."""
import asyncio

import pytest
from nicegui.testing import User

from jarvis_chantiers import interface, reglages as module_reglages, reglages_ecriture, zones


@pytest.fixture()
def reglages_isoles(tmp_path, monkeypatch):
    fichier = tmp_path / "reglages.yaml"
    fichier.write_text('dossier_des_chantiers: "' + str(tmp_path / "chantiers").replace("\\", "/") + '"\n', encoding="utf-8")
    monkeypatch.setattr(module_reglages, "FICHIER_REGLAGES", fichier)
    monkeypatch.setattr(reglages_ecriture, "FICHIER_REGLAGES", fichier)
    original = module_reglages.charger_reglages
    monkeypatch.setattr(interface, "charger_reglages", lambda chemin=None: original(fichier))
    return fichier


async def test_accueil_micro_et_telechargement(user: User, reglages_isoles):
    await user.open("/")
    await user.should_see("Télécharger l'application")
    await user.should_see("Démarrer la conversation vocale")
    await user.should_see("Télécharger l'application sur mon téléphone")
    user.find(marker="telecharger-appli").click()
    await user.should_see("Installer maintenant")
    await user.should_see("iPhone")


async def test_ajouter_un_chantier(user: User, reglages_isoles, tmp_path):
    await user.open("/")
    user.find("Chantiers").click()
    await user.should_see("Ajouter un chantier")
    user.find(marker="ajouter-chantier").click()
    await user.should_see("Nom du chantier")
    user.find("Nom du chantier").type("Façade école")
    user.find("Adresse du chantier").type("12 rue des Lilas")
    user.find(marker="creer-chantier").click()
    await asyncio.sleep(0.6)
    assert any("Façade école" in p.name for p in (tmp_path / "chantiers").iterdir())
    await user.should_see("Façade école")


async def test_devis_modele_materiel_equipe(user: User, reglages_isoles):
    await user.open("/")
    user.find("Devis").click()
    await user.should_see("Utiliser ce modèle")
    await user.should_see("Ajouter mon logo")
    user.find(marker="utiliser-modele").click()
    await asyncio.sleep(0.6)
    await user.should_see("Créer le PDF")
    await user.should_see("Partager par WhatsApp")
    user.find("Matériel").click()
    await user.should_see("Ajouter un équipement")
    user.find("Équipe").click()
    await user.should_see("Ajouter un ouvrier")
    user.find("Dépenses et entrées").click()
    await user.should_see("Ajouter un véhicule")
    await user.should_see("Paie d'un employé")
    user.find("Former mon Jarvis").click()
    await user.should_see("Apprendre les repères fournis")
