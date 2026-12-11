"""Brouillons de devis : créés à partir d'un modèle en un clic, modifiables (client, lignes, quantités, prix, TVA, conditions), puis exportés en PDF.

Chaque brouillon est un petit fichier dans « <dossier_des_chantiers>/Devis préparés/brouillons ». Rien n'est envoyé. Un brouillon n'est supprimé que si tu le demandes.
"""
from __future__ import annotations

import datetime as dt
import json
import secrets
from pathlib import Path

from . import contacts, modeles_devis
from .devis_prepare import DevisPrepare, Ligne
from .dossiers import racine
from .journal import noter


def _dossier(reglages: dict) -> Path:
    d = racine(reglages) / "Devis préparés" / "brouillons"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _numero(reglages: dict) -> str:
    jour = dt.date.today().strftime("%Y%m%d")
    n = 1
    existants = {b.get("numero") for b in lister(reglages)}
    while f"D-{jour}-{n}" in existants:
        n += 1
    return f"D-{jour}-{n}"


def creer(reglages: dict, modele_id: str = "libre", client: str = "", chantier: str = "") -> dict:
    """Crée un brouillon à partir d'un modèle (récupéré en un clic)."""
    if modele_id not in modeles_devis.MODELES:
        raise ValueError("Modèle inconnu.")
    m = modeles_devis.MODELES[modele_id]
    b = {
        "id": secrets.token_hex(4), "titre": m["nom"], "modele": modele_id, "client": client, "adresse_client": "", "contact_client": "", "telephone": "",
        "adresse_chantier": "", "chantier": chantier, "numero": _numero(reglages), "date": dt.date.today().isoformat(), "validite_jours": 30,
        "lignes": modeles_devis.lignes_du_modele(modele_id), "conditions": m["conditions"], "notes": "",
    }
    sauver(reglages, b)
    noter(reglages, "devis_cree", modele=modele_id)
    return b


def sauver(reglages: dict, b: dict) -> None:
    contacts._ecrire(_dossier(reglages) / f"{b['id']}.json", b)


def lister(reglages: dict) -> list[dict]:
    sortie = []
    for f in sorted(_dossier(reglages).glob("*.json")):
        try:
            sortie.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue  # un fichier abîmé n'empêche pas d'afficher les autres
    return sorted(sortie, key=lambda b: b.get("date", ""), reverse=True)


def retirer(reglages: dict, ident: str) -> None:
    f = _dossier(reglages) / f"{ident}.json"
    if f.exists():
        f.unlink()
        noter(reglages, "devis_brouillon_retire")


def en_devis_prepare(b: dict) -> DevisPrepare:
    return DevisPrepare(
        client=b.get("client", ""), adresse_client=b.get("adresse_client", ""), adresse_chantier=b.get("adresse_chantier", ""), numero=b.get("numero", ""), date=b.get("date", ""),
        validite_jours=int(b.get("validite_jours", 30)), notes=b.get("notes", ""), contact_client=b.get("contact_client", ""), conditions=b.get("conditions", ""),
        lignes=[Ligne(l["designation"] or "", float(l["quantite"] or 0), float(l["prix"] or 0), float(l["tva"] or 0)) for l in b["lignes"]],
    )


def exporter_pdf(reglages: dict, b: dict, chantier: Path | None = None) -> Path:
    """Crée le PDF du brouillon (avec le logo de l'entreprise si ajouté), dans le chantier choisi ou dans « Devis préparés »."""
    from . import devis_prepare

    reglages_pdf = {**reglages, "entreprise": contacts.entreprise_pour_devis(reglages)}
    return devis_prepare.creer_pdf(reglages_pdf, en_devis_prepare(b), chantier)
