"""Lecture du fichier de réglages en français (reglages.yaml).

Le client adapte Jarvis lui-même en modifiant ce fichier : noms des dossiers, étapes du suivi, modèles de messages.
Aucun mot de passe ni clé secrète n'est jamais écrit dans ce fichier.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from . import profils

RACINE_PROJET = Path(__file__).resolve().parent.parent
# Profil du client (variable JARVIS_PROFIL, posée par Jarvis.bat) : son fichier de réglages à lui ; sans profil, l'ancien fonctionnement (reglages.yaml du programme)
_PROFIL = profils.profil_actif()
FICHIER_REGLAGES = profils.fichier_reglages(_PROFIL) if _PROFIL else RACINE_PROJET / "reglages.yaml"

# Valeurs par défaut : utilisées si une ligne manque dans reglages.yaml
PAR_DEFAUT: dict[str, Any] = {
    "dossier_des_chantiers": str(Path.home() / "Documents" / "Mes chantiers"),
    "nom_dossier_drive": "Jarvis Chantiers",
    "etapes_du_suivi": ["devis reçu", "chantier en cours", "terminé"],
    "sous_dossiers": ["devis", "photos avant", "photos après", "factures", "documents"],
    "recherche_gmail": "has:attachment (devis OR facture) newer_than:365d",
    "extensions_lues": ["pdf", "jpg", "jpeg", "png"],
    "nombre_maximum_de_mails": 25,
    "langue_ocr": "fr",
    "fichier_client_google": str(Path.home() / "jarvis-chantiers-secrets" / (_PROFIL or ".") / "client_google.json"),
    "modeles_de_messages": {
        "demande_de_devis": "Bonjour,\n\nJe souhaiterais recevoir un devis pour les travaux suivants : {travaux}.\nLe chantier se situe : {adresse}.\n\nMerci d'avance,\n{signature}",
        "relance": "Bonjour,\n\nJe me permets de revenir vers vous au sujet du devis {numero}. Pouvez-vous me confirmer vos disponibilités ?\n\nCordialement,\n{signature}",
        "remerciement": "Bonjour,\n\nMerci pour la réalisation du chantier {chantier}. Je vous souhaite une bonne continuation.\n\nCordialement,\n{signature}",
    },
    "signature": "",
    "rangement_automatique_drive": False,
    "acces_telephone": False,
    "port_interface": 8080,
    "indicatif_pays": "33",
    "entreprise": {"nom": "", "adresse": "", "siret": "", "telephone": "", "email": "", "mentions": ""},
}


def charger_reglages(chemin: Path | None = None) -> dict[str, Any]:
    """Charge reglages.yaml par-dessus les valeurs par défaut (une ligne absente garde sa valeur par défaut)."""
    fichier = chemin or FICHIER_REGLAGES
    reglages = {k: (dict(v) if isinstance(v, dict) else v) for k, v in PAR_DEFAUT.items()}
    if fichier.exists():
        lus = yaml.safe_load(fichier.read_text(encoding="utf-8")) or {}
        for cle, valeur in lus.items():
            if isinstance(valeur, dict) and isinstance(reglages.get(cle), dict):
                reglages[cle].update(valeur)
            else:
                reglages[cle] = valeur
    reglages["dossier_des_chantiers"] = str(Path(str(reglages["dossier_des_chantiers"])).expanduser())
    return reglages
