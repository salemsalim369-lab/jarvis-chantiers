"""Contacts (clients, collaborateurs, autres) et fiche Entreprise : tout reste sur ton ordinateur, dans « <dossier_des_chantiers>/Contacts/ ».

- Chaque fiche a des champs de base (nom, téléphone, e-mail, adresse, notes) dont tu peux RENOMMER le libellé (petit crayon),
  et autant de cases personnalisées que tu veux (chacune renommable).
- Les contacts se relient à des chantiers (par le nom du dossier du chantier).
- Rien n'est envoyé ailleurs. Supprimer une case ou une fiche est une action que l'interface fait confirmer.
"""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path

from .dossiers import racine
from .journal import noter

LIBELLES_CONTACT = {"nom": "Nom", "telephone": "Téléphone", "email": "E-mail", "adresse": "Adresse", "notes": "Notes"}
LIBELLES_ENTREPRISE = {"nom": "Nom de l'entreprise", "adresse": "Adresse", "siret": "SIRET", "tva": "N° de TVA", "telephone": "Téléphone", "email": "E-mail"}
TYPES = {"client": "Clients", "entreprise_cliente": "Entreprises clientes", "collaborateur": "Collaborateurs", "autre": "Autres contacts"}


def _fichier(reglages: dict, nom: str) -> Path:
    d = racine(reglages) / "Contacts"
    d.mkdir(parents=True, exist_ok=True)
    return d / nom


def _lire(f: Path) -> dict:
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _ecrire(f: Path, data: dict) -> None:
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, f)  # écriture complète ou rien : jamais de fichier à moitié écrit


def charger_contacts(reglages: dict) -> dict:
    d = _lire(_fichier(reglages, "contacts.json"))
    d.setdefault("libelles", dict(LIBELLES_CONTACT))
    d.setdefault("types", dict(TYPES))
    d.setdefault("contacts", [])
    for cle, val in LIBELLES_CONTACT.items():
        d["libelles"].setdefault(cle, val)
    for cle, val in TYPES.items():
        d["types"].setdefault(cle, val)
    return d


def sauver_contacts(reglages: dict, d: dict) -> None:
    _ecrire(_fichier(reglages, "contacts.json"), d)


def charger_entreprise(reglages: dict) -> dict:
    d = _lire(_fichier(reglages, "entreprise.json"))
    d.setdefault("libelles", dict(LIBELLES_ENTREPRISE))
    d.setdefault("valeurs", {})
    d.setdefault("extras", {})
    for cle, val in LIBELLES_ENTREPRISE.items():
        d["libelles"].setdefault(cle, val)
    return d


def sauver_entreprise(reglages: dict, d: dict) -> None:
    _ecrire(_fichier(reglages, "entreprise.json"), d)


# ───── cases personnalisées (valables pour un contact comme pour l'entreprise) ─────
def ajouter_case(fiche: dict, libelle: str, valeur: str = "") -> str:
    cid = secrets.token_hex(3)
    fiche.setdefault("extras", {})[cid] = {"libelle": libelle.strip() or "Nouvelle case", "valeur": valeur}
    return cid


def renommer_case(fiche: dict, cid: str, libelle: str) -> None:
    fiche["extras"][cid]["libelle"] = libelle.strip() or fiche["extras"][cid]["libelle"]


def retirer_case(fiche: dict, cid: str) -> None:
    fiche["extras"].pop(cid, None)


def renommer_libelle(donnees: dict, cle: str, libelle: str) -> None:
    """Renomme un champ de base pour toutes les fiches (ex. « Téléphone » → « Mobile »)."""
    if cle in donnees["libelles"] and libelle.strip():
        donnees["libelles"][cle] = libelle.strip()


# ───── contacts ─────
def ajouter_contact(reglages: dict, type_: str, nom: str, **valeurs: str) -> dict:
    d = charger_contacts(reglages)
    if type_ not in d["types"]:
        raise ValueError(f"Type inconnu : {type_}")
    fiche = {"id": secrets.token_hex(4), "type": type_, "valeurs": {"nom": nom, **valeurs}, "extras": {}, "chantiers": []}
    d["contacts"].append(fiche)
    sauver_contacts(reglages, d)
    noter(reglages, "contact_ajoute", type=type_)
    return fiche


def trouver(d: dict, contact_id: str) -> dict:
    for c in d["contacts"]:
        if c["id"] == contact_id:
            return c
    raise KeyError(contact_id)


def retirer_contact(reglages: dict, contact_id: str) -> None:
    d = charger_contacts(reglages)
    d["contacts"] = [c for c in d["contacts"] if c["id"] != contact_id]
    sauver_contacts(reglages, d)
    noter(reglages, "contact_retire")


def contacts_du_chantier(reglages: dict, nom_chantier: str) -> list[dict]:
    return [c for c in charger_contacts(reglages)["contacts"] if nom_chantier in c.get("chantiers", [])]


def rechercher(d: dict, texte: str) -> list[dict]:
    t = texte.lower().strip()
    if not t:
        return d["contacts"]
    return [c for c in d["contacts"] if t in json.dumps(c["valeurs"], ensure_ascii=False).lower() or any(t in e["valeur"].lower() for e in c["extras"].values())]


LOGO_EXTENSIONS = (".png", ".jpg", ".jpeg")


def logo_entreprise(reglages: dict) -> Path | None:
    """Logo de l'entreprise (copié dans « Contacts/logo.* »), ou None."""
    for ext in LOGO_EXTENSIONS:
        f = _fichier(reglages, "logo" + ext)
        if f.is_file():
            return f
    return None


def definir_logo(reglages: dict, source: str | Path) -> Path:
    """Copie le logo choisi (png ou jpg) ; l'original n'est pas touché, l'ancien logo est remplacé."""
    import shutil

    source = Path(source)
    ext = source.suffix.lower()
    if ext not in LOGO_EXTENSIONS:
        raise ValueError("Le logo doit être une image PNG ou JPG.")
    for e in LOGO_EXTENSIONS:
        ancien = _fichier(reglages, "logo" + e)
        if ancien.is_file():
            ancien.unlink()
    cible = _fichier(reglages, "logo" + ext)
    shutil.copy2(source, cible)
    noter(reglages, "logo_defini")
    return cible


def entreprise_pour_devis(reglages: dict) -> dict:
    """Coordonnées de l'entreprise au format attendu par devis_prepare (la fiche Entreprise prime sur reglages.yaml)."""
    base = dict(reglages.get("entreprise") or {})
    v = charger_entreprise(reglages)["valeurs"]
    for cle in ("nom", "adresse", "telephone", "email"):
        if v.get(cle):
            base[cle] = v[cle]
    if v.get("siret"):
        base["siret"] = v["siret"]
    logo = logo_entreprise(reglages)
    if logo:
        base["logo"] = str(logo)
    if v.get("tva"):
        base["mentions"] = (base.get("mentions", "") + f"\nN° de TVA : {v['tva']}").strip()
    return base
