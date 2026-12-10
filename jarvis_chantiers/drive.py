"""Rangement des dossiers de chantier dans TON Google Drive, dans UN SEUL dossier créé par Jarvis (droit « drive.file »).

Avec ce droit, Jarvis ne peut ni lire ni modifier le reste de ton Drive. Rien n'est envoyé sans ta validation (confirmation.valider),
rien n'est supprimé ni partagé : Jarvis crée le dossier « Jarvis Chantiers » (nom modifiable dans reglages.yaml) et y ajoute des fichiers.
"""
from __future__ import annotations

from pathlib import Path

from . import drives
from .google_acces import identifiants
from .journal import noter


def _service(drive_id: str = "drive"):
    from googleapiclient.discovery import build  # chargement différé

    return build("drive", "v3", credentials=identifiants(drive_id), cache_discovery=False)


def _dossier_jarvis(service, nom: str) -> str:
    """Retrouve (ou crée) le dossier racine de Jarvis dans le Drive ; avec drive.file, seuls les dossiers créés par Jarvis sont visibles."""
    requete = f"name = '{nom}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    trouves = service.files().list(q=requete, fields="files(id)", pageSize=1).execute().get("files", [])
    if trouves:
        return trouves[0]["id"]
    return service.files().create(body={"name": nom, "mimeType": "application/vnd.google-apps.folder"}, fields="id").execute()["id"]


def envoyer_dossier(reglages: dict, dossier: Path) -> int:
    """Copie le dossier du chantier (fichiers seulement) dans le Drive de l'utilisateur. À appeler APRÈS validation. Renvoie le nombre de fichiers."""
    from googleapiclient.http import MediaFileUpload

    taille = sum(f.stat().st_size for f in dossier.rglob("*") if f.is_file())
    did = drives.placer(reglages, dossier, taille)  # le Drive choisi pour ce chantier, ou le suivant s'il est plein
    service = _service(did)
    racine_id = _dossier_jarvis(service, reglages["nom_dossier_drive"])
    chantier_id = service.files().create(body={"name": dossier.name, "mimeType": "application/vnd.google-apps.folder", "parents": [racine_id]}, fields="id").execute()["id"]
    ids = {Path("."): chantier_id}
    envoyes = 0
    for chemin in sorted(dossier.rglob("*")):
        relatif = chemin.relative_to(dossier)
        parent = ids[relatif.parent]
        if chemin.is_dir():
            ids[relatif] = service.files().create(body={"name": chemin.name, "mimeType": "application/vnd.google-apps.folder", "parents": [parent]}, fields="id").execute()["id"]
        else:
            service.files().create(body={"name": chemin.name, "parents": [parent]}, media_body=MediaFileUpload(str(chemin), resumable=False), fields="id").execute()
            envoyes += 1
    noter(reglages, "drive_dossier_envoye", fichiers=envoyes)
    return envoyes


def _sous_dossier_drive(service, nom: str, parent: str) -> str:
    """Retrouve ou crée un dossier (créé par Jarvis) dans un dossier parent du Drive."""
    nom_sur_requete = nom.replace("\\", "\\\\").replace("'", "\\'")  # échappe les apostrophes du nom pour la requête Drive
    requete = f"name = '{nom_sur_requete}' and '{parent}' in parents and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    trouves = service.files().list(q=requete, fields="files(id)", pageSize=1).execute().get("files", [])
    if trouves:
        return trouves[0]["id"]
    return service.files().create(body={"name": nom, "mimeType": "application/vnd.google-apps.folder", "parents": [parent]}, fields="id").execute()["id"]


def envoyer_fichier(reglages: dict, chantier: Path, sous_dossier: str, fichier: Path) -> None:
    """Ajoute UN fichier au dossier du chantier dans le Drive (rangement automatique, seulement si l'utilisateur l'a activé)."""
    from googleapiclient.http import MediaFileUpload

    did = drives.placer(reglages, chantier, fichier.stat().st_size)
    service = _service(did)
    racine_id = _dossier_jarvis(service, reglages["nom_dossier_drive"])
    chantier_id = _sous_dossier_drive(service, chantier.name, racine_id)
    parent_id = _sous_dossier_drive(service, sous_dossier, chantier_id)
    service.files().create(body={"name": fichier.name, "parents": [parent_id]}, media_body=MediaFileUpload(str(fichier), resumable=False), fields="id").execute()
    noter(reglages, "drive_fichier_envoye", octets=fichier.stat().st_size)
