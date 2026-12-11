"""Base de données des employés de l'entreprise du client (sur son ordinateur, dans « <dossier_des_chantiers>/Employés/employes.json »).

Chaque fiche : nom, poste, téléphone, e-mail, adresse, date d'arrivée, notes, plus autant de cases personnalisées que tu veux (renommables), et les chantiers où
la personne travaille. Rien n'est envoyé ailleurs. Supprimer une fiche est une action que l'interface fait confirmer. Données personnelles : à toi de les protéger
(RGPD) ; Jarvis ne les partage jamais.
"""
from __future__ import annotations

import datetime as dt
import secrets

from . import contacts
from .dossiers import racine
from .journal import noter

LIBELLES = {"nom": "Nom", "poste": "Poste", "telephone": "Téléphone", "email": "E-mail", "adresse": "Adresse", "date_arrivee": "Date d'arrivée", "notes": "Notes"}


def _fichier(reglages: dict):
    d = racine(reglages) / "Employés"
    d.mkdir(parents=True, exist_ok=True)
    return d / "employes.json"


def charger(reglages: dict) -> dict:
    d = contacts._lire(_fichier(reglages))
    d.setdefault("libelles", dict(LIBELLES))
    d.setdefault("employes", [])
    for cle, val in LIBELLES.items():
        d["libelles"].setdefault(cle, val)
    return d


def sauver(reglages: dict, d: dict) -> None:
    contacts._ecrire(_fichier(reglages), d)


def ajouter(reglages: dict, nom: str, **valeurs: str) -> dict:
    d = charger(reglages)
    fiche = {"id": secrets.token_hex(4), "valeurs": {"nom": nom, **valeurs}, "extras": {}, "chantiers": []}
    d["employes"].append(fiche)
    sauver(reglages, d)
    noter(reglages, "employe_ajoute")
    return fiche


def trouver(d: dict, employe_id: str) -> dict:
    for e in d["employes"]:
        if e["id"] == employe_id:
            return e
    raise KeyError(employe_id)


def retirer(reglages: dict, employe_id: str) -> None:
    d = charger(reglages)
    d["employes"] = [e for e in d["employes"] if e["id"] != employe_id]
    sauver(reglages, d)
    noter(reglages, "employe_retire")


def du_chantier(reglages: dict, nom_chantier: str) -> list[dict]:
    return [e for e in charger(reglages)["employes"] if nom_chantier in e.get("chantiers", [])]


FORMATIONS_COURANTES = [
    "Travail en hauteur / accès sur cordes", "Certificat cordiste (CQP, IRATA ou autre)", "Sauveteur secouriste du travail (SST)", "Sauvetage en hauteur",
    "Habilitation électrique", "CACES nacelle (R486)", "CACES chariot", "Visite médicale (aptitude)", "Port du harnais / EPI antichute",
]


def ajouter_formation(reglages: dict, employe_id: str, intitule: str, date_obtention: str, date_expiration: str = "", organisme: str = "") -> dict:
    """Ajoute une formation ou un certificat à un ouvrier, avec sa date d'expiration (vide = ne périme pas)."""
    if not intitule.strip():
        raise ValueError("L'intitulé de la formation est vide.")
    dt.date.fromisoformat(date_obtention)
    if date_expiration:
        dt.date.fromisoformat(date_expiration)
    d = charger(reglages)
    e = trouver(d, employe_id)
    f = {"id": secrets.token_hex(3), "intitule": intitule.strip(), "date_obtention": date_obtention, "date_expiration": date_expiration, "organisme": organisme.strip()}
    e.setdefault("formations", []).append(f)
    sauver(reglages, d)
    noter(reglages, "formation_ajoutee")
    return f


def retirer_formation(reglages: dict, employe_id: str, formation_id: str) -> None:
    d = charger(reglages)
    e = trouver(d, employe_id)
    e["formations"] = [f for f in e.get("formations", []) if f["id"] != formation_id]
    sauver(reglages, d)


def formations_a_echeance(reglages: dict, jours: int = 60, aujourdhui: dt.date | None = None) -> list[dict]:
    """Formations expirées ou qui expirent dans les `jours` prochains jours, les plus urgentes d'abord."""
    jour = aujourdhui or dt.date.today()
    sortie = []
    for e in charger(reglages)["employes"]:
        for f in e.get("formations", []):
            if not f.get("date_expiration"):
                continue
            reste = (dt.date.fromisoformat(f["date_expiration"]) - jour).days
            if reste <= jours:
                sortie.append({"employe": e["valeurs"].get("nom", "?"), "employe_id": e["id"], "intitule": f["intitule"], "date_expiration": f["date_expiration"], "jours_restants": reste, "expiree": reste < 0})
    return sorted(sortie, key=lambda x: x["jours_restants"])


def texte_alertes_formations(reglages: dict, jours: int = 60, aujourdhui: dt.date | None = None) -> str:
    liste = formations_a_echeance(reglages, jours, aujourdhui)
    if not liste:
        return "Aucune formation n'arrive à échéance dans les deux prochains mois."
    morceaux = []
    for x in liste:
        quand = f"est expirée depuis {-x['jours_restants']} jours" if x["expiree"] else f"expire dans {x['jours_restants']} jours"
        morceaux.append(f"{x['intitule']} de {x['employe']} {quand}")
    return "Attention : " + " ; ".join(morceaux) + "."


def affecter_au_chantier(reglages: dict, nom_chantier: str, employes_ids: list[str]) -> None:
    """Remplace la liste des ouvriers affectés à ce chantier."""
    d = charger(reglages)
    for e in d["employes"]:
        presents = set(e.get("chantiers", []))
        if e["id"] in employes_ids:
            presents.add(nom_chantier)
        else:
            presents.discard(nom_chantier)
        e["chantiers"] = sorted(presents)
    sauver(reglages, d)
