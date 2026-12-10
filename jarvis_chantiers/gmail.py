"""Lecture des pièces jointes de devis dans TON Gmail (droit « lecture seule » : Jarvis ne peut ni envoyer, ni supprimer, ni modifier un mail).

L'expéditeur et l'objet des mails ne servent qu'à te les montrer à l'écran pour que tu choisisses : ils ne sont jamais écrits dans le journal.
Les pièces jointes choisies sont téléchargées dans un dossier temporaire de ton ordinateur, relues en local (docling / PaddleOCR),
puis rangées dans le dossier du chantier si tu valides.
"""
from __future__ import annotations

import base64
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .google_acces import identifiants
from .journal import noter


@dataclass
class PieceJointe:
    id_message: str
    id_piece: str
    nom: str
    taille: int
    expediteur: str  # affiché à l'écran seulement
    objet: str  # affiché à l'écran seulement
    date: str


def _service():
    from googleapiclient.discovery import build  # chargement différé

    return build("gmail", "v1", credentials=identifiants("gmail"), cache_discovery=False)


def chercher_devis(reglages: dict) -> list[PieceJointe]:
    """Liste les pièces jointes (PDF, photos) des mails qui correspondent à la recherche des réglages (« recherche_gmail »)."""
    service = _service()
    extensions = {"." + e.lower().lstrip(".") for e in reglages["extensions_lues"]}
    reponse = service.users().messages().list(userId="me", q=reglages["recherche_gmail"], maxResults=int(reglages["nombre_maximum_de_mails"])).execute()
    trouvees: list[PieceJointe] = []
    for ref in reponse.get("messages", []):
        message = service.users().messages().get(userId="me", id=ref["id"], format="full").execute()
        entetes = {h["name"].lower(): h["value"] for h in message["payload"].get("headers", [])}
        pile = list(message["payload"].get("parts", []))
        while pile:
            partie = pile.pop()
            pile.extend(partie.get("parts", []))
            nom = partie.get("filename") or ""
            corps = partie.get("body", {})
            if nom and corps.get("attachmentId") and Path(nom).suffix.lower() in extensions:
                trouvees.append(PieceJointe(ref["id"], corps["attachmentId"], nom, int(corps.get("size", 0)), entetes.get("from", "?"), entetes.get("subject", "?"), entetes.get("date", "?")))
    noter(reglages, "gmail_recherche", pieces=len(trouvees))
    return trouvees


def telecharger(reglages: dict, piece: PieceJointe) -> Path:
    """Télécharge UNE pièce jointe dans un dossier temporaire local et renvoie son chemin."""
    service = _service()
    donnees = service.users().messages().attachments().get(userId="me", messageId=piece.id_message, id=piece.id_piece).execute()
    octets = base64.urlsafe_b64decode(donnees["data"])
    dossier = Path(tempfile.mkdtemp(prefix="jarvis-chantiers-"))
    chemin = dossier / Path(piece.nom).name
    chemin.write_bytes(octets)
    noter(reglages, "gmail_piece_telechargee", octets=len(octets))
    return chemin
