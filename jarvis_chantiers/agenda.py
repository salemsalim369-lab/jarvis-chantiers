"""Agenda Google (lecture seule, droit « calendar.readonly ») et Calendly (lecture seule, jeton personnel gardé dans le coffre Windows).

Jarvis ne crée, ne modifie ni n'annule aucun rendez-vous. Le jeton Calendly se colle dans l'interface, il va dans le coffre sécurisé
de Windows (keyring), jamais dans un fichier du projet, et se supprime en un clic.
"""
from __future__ import annotations

import datetime as dt
import json
import urllib.request

import keyring

from .google_acces import identifiants

from . import profils

SERVICE = "jarvis-chantiers" + profils.suffixe_coffre()  # un coffre par client : les jetons ne se mélangent jamais
UTILISATEUR_CALENDLY = "jeton-calendly"


def evenements_google(nombre: int = 8) -> list[dict]:
    """Prochains événements de l'agenda principal : [{"debut", "titre"}]."""
    from googleapiclient.discovery import build

    service = build("calendar", "v3", credentials=identifiants("agenda"), cache_discovery=False)
    maintenant = dt.datetime.now(dt.timezone.utc).isoformat()
    res = service.events().list(calendarId="primary", timeMin=maintenant, maxResults=nombre, singleEvents=True, orderBy="startTime").execute()
    return [{"debut": e["start"].get("dateTime", e["start"].get("date", "")), "titre": e.get("summary", "(sans titre)")} for e in res.get("items", [])]


def calendly_present() -> bool:
    return keyring.get_password(SERVICE, UTILISATEUR_CALENDLY) is not None


def calendly_enregistrer(jeton: str) -> None:
    if len(jeton.strip()) < 20:
        raise ValueError("Ce jeton paraît trop court. Copie-le en entier depuis Calendly (Intégrations > API et webhooks).")
    keyring.set_password(SERVICE, UTILISATEUR_CALENDLY, jeton.strip())


def calendly_retirer() -> bool:
    try:
        keyring.delete_password(SERVICE, UTILISATEUR_CALENDLY)
        return True
    except keyring.errors.PasswordDeleteError:
        return False


def _calendly(chemin: str) -> dict:
    jeton = keyring.get_password(SERVICE, UTILISATEUR_CALENDLY)
    if jeton is None:
        raise RuntimeError("Calendly n'est pas connecté.")
    req = urllib.request.Request("https://api.calendly.com" + chemin, headers={"Authorization": f"Bearer {jeton}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def rendez_vous_calendly(nombre: int = 8) -> list[dict]:
    """Prochains rendez-vous Calendly : [{"debut", "titre"}] (lecture seule)."""
    moi = _calendly("/users/me")["resource"]["uri"]
    debut = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000000Z")
    res = _calendly(f"/scheduled_events?user={moi}&status=active&min_start_time={debut}&count={nombre}&sort=start_time:asc")
    return [{"debut": e.get("start_time", ""), "titre": e.get("name", "(sans titre)")} for e in res.get("collection", [])]
