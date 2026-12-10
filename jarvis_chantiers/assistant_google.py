"""Assistant de connexion Google : des étapes très courtes, avec un bouton qui ouvre la bonne page de Google.

Aucune clé n'est dans l'application ni sur GitHub : chaque client crée SA propre clé (gratuite) en suivant l'assistant, puis la dépose.
Le fichier déposé est rangé tout seul à l'endroit prévu (réglage « fichier_client_google »), hors du projet, et n'est jamais affiché ni copié ailleurs.
Les textes évitent le jargon : l'interface ne dit jamais « OAuth » ni « API ».
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

CONSOLE = "https://console.cloud.google.com"
PAGE_SERVICE = {
    "gmail": (f"{CONSOLE}/apis/library/gmail.googleapis.com", "Gmail"),
    "drive": (f"{CONSOLE}/apis/library/drive.googleapis.com", "Google Drive"),
    "agenda": (f"{CONSOLE}/apis/library/calendar-json.googleapis.com", "Agenda Google"),
}


def etapes(service: str, fichier_present: bool, service_deja_active: bool) -> list[dict]:
    """Étapes à suivre. Chaque étape : titre, texte court, bouton « Ouvrir Google » (url), ou un dépôt de fichier, ou la connexion finale.

    - Première fois : créer le projet, activer le service, préparer la page d'accueil, la publier, créer le fichier, le déposer, se connecter.
    - Déjà un fichier : seulement activer le service, puis se connecter.
    - Un service déjà connecté (ex. un 2e Drive) : on va directement à la connexion.
    """
    base = service.split(":")[0]
    url_service, nom = PAGE_SERVICE[base]
    liste: list[dict] = []
    if not fichier_present:
        liste += [
            {"titre": "Crée ton espace Google", "texte": "Clique sur « Ouvrir Google ». Écris « Jarvis » comme nom. Clique sur « Créer ».", "url": f"{CONSOLE}/projectcreate"},
        ]
    if not service_deja_active:
        liste.append({"titre": f"Active {nom}", "texte": f"Clique sur « Ouvrir Google ». Vérifie que « Jarvis » est choisi en haut. Clique sur « Activer ».", "url": url_service})
    if not fichier_present:
        liste += [
            {"titre": "Présente Jarvis à Google", "texte": "Clique sur « Ouvrir Google », puis « Commencer ». Nom : Jarvis. Mail : le tien. Public : « Externe ». Continue jusqu'à « Créer ».", "url": f"{CONSOLE}/auth/overview"},
            {"titre": "Garde ta connexion pour toujours", "texte": "Clique sur « Ouvrir Google », puis « Publier l'application » et confirme. Sans ça, Google coupe ta connexion au bout de 7 jours.", "url": f"{CONSOLE}/auth/audience"},
            {"titre": "Crée ton fichier", "texte": "Clique sur « Ouvrir Google ». Type : « Application de bureau ». Nom : Jarvis. Clique sur « Créer », puis sur « Télécharger ».", "url": f"{CONSOLE}/auth/clients/create"},
            {"titre": "Dépose ton fichier", "texte": "Clique sur « Chercher mon fichier » : Jarvis le trouve tout seul. Sinon, dépose-le ici.", "depot": True},
        ]
    liste.append({"titre": f"Connecte {nom}", "texte": "Clique sur « Connecter ». Choisis ton compte. Si Google dit « application non validée », clique sur « Paramètres avancés », puis « Accéder à Jarvis ». Puis clique sur « Autoriser ».", "connecter": True})
    return liste


def fichier_valide(chemin: Path) -> bool:
    """Vrai si le fichier ressemble bien à celui d'une « Application de bureau » Google (sans jamais lire ni afficher les valeurs)."""
    try:
        d = json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    inst = d.get("installed") if isinstance(d, dict) else None
    return isinstance(inst, dict) and bool(inst.get("client_id")) and bool(inst.get("client_secret")) and bool(inst.get("redirect_uris"))


def ranger_fichier(reglages: dict, source: Path) -> Path:
    """Copie le fichier déposé à la bonne place. Lève une erreur en français simple si ce n'est pas le bon fichier."""
    source = Path(source)
    if not fichier_valide(source):
        raise ValueError("Ce n'est pas le bon fichier. Reprends l'étape « Crée ton fichier » et choisis « Application de bureau ».")
    destination = Path(reglages["fichier_client_google"])
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return destination


def chercher_dans_telechargements(dossier: Path | None = None) -> Path | None:
    """Le fichier Google le plus récent dans « Téléchargements » (nom qui commence par client_secret), s'il est valide."""
    d = dossier or (Path.home() / "Downloads")
    if not d.is_dir():
        return None
    candidats = sorted(d.glob("client_secret*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return next((c for c in candidats if fichier_valide(c)), None)
