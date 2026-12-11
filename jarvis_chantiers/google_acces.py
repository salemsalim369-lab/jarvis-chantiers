"""Connexion à TON compte Google avec l'autorisation officielle Google (OAuth), faite par toi-même.

Principes :
- Jarvis n'utilise JAMAIS les accès de NAHNAH : tu crées ton propre « identifiant OAuth » dans ton propre projet Google Cloud
  (voir GUIDE-INSTALLATION.md), tu le gardes dans un fichier à toi, hors du projet, et c'est toi qui cliques « Autoriser ».
- Droits minimum, par service : lecture de ton Gmail (gmail.readonly), lecture de ton agenda (calendar.readonly) et écriture seulement dans les
  fichiers/dossiers créés par Jarvis dans ton Drive (drive.file : Jarvis ne voit pas le reste de ton Drive).
- Le jeton d'accès est stocké dans le coffre sécurisé de Windows (Gestionnaire d'identifiants) via « keyring », jamais dans un fichier du projet,
  et se supprime en un clic avec la commande « deconnecter » (ou deconnecter.bat). Tu peux aussi retirer l'accès sur myaccount.google.com/permissions.
- Aucun mot de passe n'est demandé ni stocké : la connexion se passe dans la page officielle de Google, dans ton navigateur.
"""
from __future__ import annotations

import json
from pathlib import Path

import keyring

from . import profils

SERVICE = "jarvis-chantiers" + profils.suffixe_coffre()  # un coffre par client : les jetons ne se mélangent jamais
# Un jeton par service : tu connectes (et déconnectes) Gmail, Drive et l'agenda séparément, chacun avec son droit minimum.
PORTEES_PAR_SERVICE = {
    "gmail": ["https://www.googleapis.com/auth/gmail.readonly"],  # lire les mails et pièces jointes (aucun envoi, aucune suppression)
    "drive": ["https://www.googleapis.com/auth/drive.file"],  # écrire seulement dans les fichiers créés par Jarvis
    "agenda": ["https://www.googleapis.com/auth/calendar.readonly"],  # lire ton agenda (aucune création, aucune modification)
}
SERVICES = tuple(PORTEES_PAR_SERVICE)
PORTEES = [p for liste in PORTEES_PAR_SERVICE.values() for p in liste]


def _base(service: str) -> str:
    """« drive:ab12cd » (un Drive ajouté) a les mêmes droits que « drive »."""
    return service.split(":")[0]


def _utilisateur(service: str) -> str:
    if _base(service) not in PORTEES_PAR_SERVICE:
        raise ValueError(f"Service inconnu : {service}. Choix : {', '.join(SERVICES)}")
    return f"jeton-google-{service}"


def jeton_present(service: str | None = None) -> bool:
    """True si le service demandé (ou, sans précision, au moins un service) est connecté."""
    services = [service] if service else SERVICES
    return any(keyring.get_password(SERVICE, _utilisateur(sv)) is not None for sv in services)


def connecter(reglages: dict, service: str = "drive") -> None:
    """Ouvre la page officielle Google dans le navigateur ; après ton accord, range le jeton dans le coffre Windows."""
    from google_auth_oauthlib.flow import InstalledAppFlow  # chargement différé

    fichier = Path(reglages["fichier_client_google"])
    if not fichier.exists():
        raise FileNotFoundError(
            f"Fichier d'identifiant OAuth introuvable : {fichier}\nSuis le guide (GUIDE-INSTALLATION.md, étape « Connecter Google ») pour créer le tien."
        )
    flux = InstalledAppFlow.from_client_secrets_file(str(fichier), PORTEES_PAR_SERVICE[_base(service)])
    ident = flux.run_local_server(port=0, open_browser=True, prompt="consent")
    keyring.set_password(SERVICE, _utilisateur(service), ident.to_json())


def identifiants(service: str = "drive"):
    """Identifiants Google valides (rafraîchis si besoin), ou une erreur claire si la connexion n'a pas été faite."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    brut = keyring.get_password(SERVICE, _utilisateur(service))
    if brut is None:
        raise RuntimeError(f"Google ({service}) n'est pas connecté. Lance d'abord : connecter {service}")
    ident = Credentials.from_authorized_user_info(json.loads(brut), PORTEES_PAR_SERVICE[_base(service)])
    if not ident.valid and ident.refresh_token:
        ident.refresh(Request())
        keyring.set_password(SERVICE, _utilisateur(service), ident.to_json())
    return ident


def deconnecter(service: str | None = None) -> bool:
    """Supprime le jeton du coffre Windows (un service, ou tous). Renvoie True s'il y avait au moins un jeton."""
    supprime = False
    for sv in [service] if service else SERVICES:
        try:
            keyring.delete_password(SERVICE, _utilisateur(sv))
            supprime = True
        except keyring.errors.PasswordDeleteError:
            pass
    return supprime
