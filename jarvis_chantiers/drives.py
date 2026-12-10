"""Plusieurs Drive Google : tu ajoutes autant de Drive que tu veux (un compte Google chacun), tu choisis dans lequel ranger chaque chantier,
et Jarvis passe au Drive suivant quand le premier est plein.

Chaque Drive a son propre jeton, dans le coffre sécurisé de Windows (jamais dans un fichier). Le fichier « drives.json » ne contient que
des noms et des numéros (aucun secret). Droit demandé : drive.file seulement (Jarvis ne voit que ce qu'il a lui-même créé). Rien n'est supprimé.
"""
from __future__ import annotations

import json
import secrets
from pathlib import Path

from . import dossiers, google_acces
from .journal import noter

MARGE_OCTETS = 20 * 1024 * 1024  # on passe au Drive suivant s'il reste moins de 20 Mo


def _fichier(reglages: dict) -> Path:
    return dossiers.racine(reglages) / "drives.json"


def lister(reglages: dict) -> list[dict]:
    """[{"id", "nom", "connecte"}] : le Drive principal (« drive ») puis ceux que tu as ajoutés."""
    f = _fichier(reglages)
    enregistres = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    if not any(d["id"] == "drive" for d in enregistres):
        enregistres.insert(0, {"id": "drive", "nom": "Mon Drive"})
    return [{**d, "connecte": google_acces.jeton_present(d["id"])} for d in enregistres]


def _sauver(reglages: dict, liste: list[dict]) -> None:
    _fichier(reglages).write_text(json.dumps([{"id": d["id"], "nom": d["nom"]} for d in liste], ensure_ascii=False, indent=2), encoding="utf-8")


def ajouter(reglages: dict, nom: str) -> str:
    """Prépare un nouveau Drive (à connecter ensuite avec google_acces.connecter(reglages, id)). Renvoie son identifiant."""
    liste = lister(reglages)
    did = "drive:" + secrets.token_hex(3)
    liste.append({"id": did, "nom": nom.strip() or f"Drive {len(liste) + 1}"})
    _sauver(reglages, liste)
    noter(reglages, "drive_ajoute")
    return did


def renommer(reglages: dict, did: str, nom: str) -> None:
    liste = lister(reglages)
    for d in liste:
        if d["id"] == did and nom.strip():
            d["nom"] = nom.strip()
    _sauver(reglages, liste)


def retirer(reglages: dict, did: str) -> None:
    """Retire ce Drive de Jarvis (supprime son jeton local). Aucun fichier n'est supprimé dans le Drive lui-même."""
    google_acces.deconnecter(did)
    _sauver(reglages, [d for d in lister(reglages) if d["id"] != did])
    noter(reglages, "drive_retire")


def espace_libre(did: str) -> int | None:
    """Octets libres du Drive (None si Google ne donne pas de limite, c'est-à-dire illimité)."""
    from googleapiclient.discovery import build

    q = build("drive", "v3", credentials=google_acces.identifiants(did), cache_discovery=False).about().get(fields="storageQuota").execute()["storageQuota"]
    return None if "limit" not in q else int(q["limit"]) - int(q.get("usage", 0))


def ordre_de_preference(reglages: dict, chantier: Path) -> list[str]:
    """Le Drive choisi pour ce chantier d'abord, puis les autres Drive connectés dans l'ordre de ta liste."""
    connectes = [d["id"] for d in lister(reglages) if d["connecte"]]
    choisi = dossiers.lire_suivi(chantier).get("drive")
    return ([choisi] if choisi in connectes else []) + [d for d in connectes if d != choisi]


def choisir_pour_chantier(reglages: dict, chantier: Path, did: str) -> None:
    suivi = dossiers.lire_suivi(chantier)
    suivi["drive"] = did
    dossiers.ecrire_suivi(chantier, suivi)


def placer(reglages: dict, chantier: Path, octets: int, libre=espace_libre) -> str:
    """Renvoie le premier Drive (dans l'ordre de préférence) qui a la place pour `octets`. Lève une erreur claire si tous sont pleins."""
    candidats = ordre_de_preference(reglages, chantier)
    if not candidats:
        raise RuntimeError("Aucun Drive n'est connecté.")
    for did in candidats:
        try:
            place = libre(did)
        except Exception:
            continue  # ce Drive ne répond pas : on essaie le suivant
        if place is None or place >= octets + MARGE_OCTETS:
            return did
    raise RuntimeError("Tous tes Drive sont pleins ou injoignables. Ajoute un Drive (onglet Accueil) ou libère de la place.")
