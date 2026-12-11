"""Comptabilité simple de l'entreprise du client, sur son ordinateur (dossier « <dossier_des_chantiers>/Comptabilité/ »).

- Entrées et dépenses mois par mois, avec le solde du mois ;
- factures clients à payer (avec les retards) ; quand une facture est payée, une entrée est enregistrée ;
- TVA sur les achats : la TVA des dépenses (TTC, taux) est calculée, et seule la TVA des dépenses AVEC justificatif est comptée comme « récupérable » ;
- justificatifs : chaque dépense peut recevoir sa facture ou son ticket (copié dans « justificatifs/AAAA-MM/ », jamais supprimé). GARDE TOUS TES JUSTIFICATIFS
  (factures d'achat, tickets, relevés) : sans eux, tu ne peux pas justifier une dépense ni récupérer la TVA, et ils se conservent plusieurs années (en général 10 ans
  pour les pièces comptables : vérifie avec ton comptable).
Jarvis aide à organiser ; il ne remplace ni un comptable ni un expert-comptable. Les calculs sont indicatifs : fais-les valider. Rien n'est envoyé ailleurs.
"""
from __future__ import annotations

import datetime as dt
import secrets
import shutil
from pathlib import Path

from . import contacts
from .dossiers import nom_sur, racine
from .journal import noter

RAPPEL_JUSTIFICATIFS = (
    "Garde TOUS tes justificatifs (factures d'achat, tickets, relevés, devis signés) : sans eux, une dépense ne se justifie pas et la TVA ne se récupère pas. "
    "Conserve-les plusieurs années (en général 10 ans pour les pièces comptables : demande confirmation à ton comptable)."
)
SENS = ("entree", "depense")
TAUX_TVA = (0.0, 2.1, 5.5, 10.0, 20.0)


def _dossier(reglages: dict) -> Path:
    d = racine(reglages) / "Comptabilité"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _fichier(reglages: dict) -> Path:
    return _dossier(reglages) / "comptabilite.json"


def charger(reglages: dict) -> dict:
    d = contacts._lire(_fichier(reglages))
    d.setdefault("ecritures", [])
    d.setdefault("factures", [])
    d.setdefault("vehicules", [])
    return d


def sauver(reglages: dict, d: dict) -> None:
    contacts._ecrire(_fichier(reglages), d)


def tva_incluse(montant_ttc: float, taux: float) -> float:
    """TVA contenue dans un montant TTC."""
    return round(montant_ttc - montant_ttc / (1 + taux / 100), 2)


def _mois(date: str) -> str:
    return date[:7]


def ajouter_ecriture(reglages: dict, date: str, sens: str, libelle: str, montant_ttc: float, taux_tva: float = 20.0, categorie: str = "", tiers: str = "", chantier: str = "", vehicule: str = "", employe: str = "") -> dict:
    if sens not in SENS:
        raise ValueError("Le sens est « entree » ou « depense ».")
    if montant_ttc <= 0:
        raise ValueError("Le montant doit être supérieur à zéro.")
    dt.date.fromisoformat(date)  # date AAAA-MM-JJ valide, sinon erreur claire
    d = charger(reglages)
    e = {
        "id": secrets.token_hex(4), "date": date, "sens": sens, "libelle": libelle.strip(), "montant_ttc": round(montant_ttc, 2), "taux_tva": taux_tva,
        "tva": tva_incluse(montant_ttc, taux_tva), "categorie": categorie.strip(), "tiers": tiers.strip(), "chantier": chantier, "justificatif": "",
        "vehicule": vehicule.strip(), "employe": employe.strip(),
    }
    d["ecritures"].append(e)
    sauver(reglages, d)
    noter(reglages, "ecriture_ajoutee", sens=sens)
    return e


def ajouter_justificatif(reglages: dict, ecriture_id: str, fichier: str | Path) -> Path:
    """Copie la facture ou le ticket dans « justificatifs/AAAA-MM/ » (jamais d'écrasement, l'original n'est pas touché) et le relie à l'écriture."""
    d = charger(reglages)
    e = next((x for x in d["ecritures"] if x["id"] == ecriture_id), None)
    if e is None:
        raise KeyError(ecriture_id)
    source = Path(fichier)
    cible_dossier = _dossier(reglages) / "justificatifs" / _mois(e["date"])
    cible_dossier.mkdir(parents=True, exist_ok=True)
    dest = cible_dossier / nom_sur(source.name, 120)
    k = 2
    while dest.exists():
        dest = cible_dossier / f"{dest.stem} ({k}){dest.suffix}"
        k += 1
    shutil.copy2(source, dest)
    e["justificatif"] = str(dest.relative_to(_dossier(reglages))).replace("\\", "/")
    sauver(reglages, d)
    noter(reglages, "justificatif_ajoute")
    return dest


def retirer_ecriture(reglages: dict, ecriture_id: str) -> None:
    """Retire l'écriture de la liste (le fichier justificatif reste sur le disque)."""
    d = charger(reglages)
    d["ecritures"] = [x for x in d["ecritures"] if x["id"] != ecriture_id]
    sauver(reglages, d)
    noter(reglages, "ecriture_retiree")


def ecritures_du_mois(reglages: dict, mois: str) -> list[dict]:
    return sorted((e for e in charger(reglages)["ecritures"] if _mois(e["date"]) == mois), key=lambda e: e["date"])


def resume_mois(reglages: dict, mois: str) -> dict:
    """Entrées, dépenses, solde, TVA collectée et TVA récupérable du mois (seulement celle des dépenses justifiées), dépenses sans justificatif."""
    ec = ecritures_du_mois(reglages, mois)
    entrees = round(sum(e["montant_ttc"] for e in ec if e["sens"] == "entree"), 2)
    depenses = round(sum(e["montant_ttc"] for e in ec if e["sens"] == "depense"), 2)
    dep = [e for e in ec if e["sens"] == "depense"]
    return {
        "mois": mois,
        "entrees": entrees,
        "depenses": depenses,
        "solde": round(entrees - depenses, 2),
        "tva_collectee": round(sum(e["tva"] for e in ec if e["sens"] == "entree"), 2),
        "tva_recuperable": round(sum(e["tva"] for e in dep if e["justificatif"]), 2),
        "tva_a_justifier": round(sum(e["tva"] for e in dep if not e["justificatif"]), 2),
        "sans_justificatif": [e["id"] for e in dep if not e["justificatif"]],
    }


def solde_total(reglages: dict) -> float:
    ec = charger(reglages)["ecritures"]
    return round(sum(e["montant_ttc"] if e["sens"] == "entree" else -e["montant_ttc"] for e in ec), 2)


# ───── factures clients à payer ─────
def ajouter_facture(reglages: dict, client: str, numero: str, montant_ttc: float, date: str, echeance: str, chantier: str = "") -> dict:
    dt.date.fromisoformat(date)
    dt.date.fromisoformat(echeance)
    if montant_ttc <= 0:
        raise ValueError("Le montant doit être supérieur à zéro.")
    d = charger(reglages)
    f = {"id": secrets.token_hex(4), "client": client.strip(), "numero": numero.strip(), "montant_ttc": round(montant_ttc, 2), "date": date, "echeance": echeance, "chantier": chantier, "statut": "a_payer", "date_paiement": ""}
    d["factures"].append(f)
    sauver(reglages, d)
    noter(reglages, "facture_ajoutee")
    return f


def a_payer(reglages: dict, aujourdhui: dt.date | None = None) -> list[dict]:
    """Factures clients non payées, les plus en retard d'abord, avec le nombre de jours de retard (0 si pas encore échue)."""
    jour = aujourdhui or dt.date.today()
    liste = []
    for f in charger(reglages)["factures"]:
        if f["statut"] == "a_payer":
            retard = max(0, (jour - dt.date.fromisoformat(f["echeance"])).days)
            liste.append({**f, "retard_jours": retard})
    return sorted(liste, key=lambda f: (-f["retard_jours"], f["echeance"]))


def marquer_payee(reglages: dict, facture_id: str, date_paiement: str | None = None) -> dict:
    """La facture est payée : elle passe à « payee » et l'entrée correspondante est enregistrée (à appeler APRÈS la validation de l'utilisateur)."""
    jour = date_paiement or dt.date.today().isoformat()
    d = charger(reglages)
    f = next((x for x in d["factures"] if x["id"] == facture_id), None)
    if f is None:
        raise KeyError(facture_id)
    if f["statut"] == "payee":
        return f
    f["statut"], f["date_paiement"] = "payee", jour
    sauver(reglages, d)
    ajouter_ecriture(reglages, jour, "entree", f"Facture {f['numero']} payée", f["montant_ttc"], 20.0, "Ventes", f["client"], f["chantier"])
    noter(reglages, "facture_payee")
    return f


def texte_resume(reglages: dict, mois: str) -> str:
    r = resume_mois(reglages, mois)
    return (
        f"Comptabilité {mois} : entrées {r['entrees']} €, dépenses {r['depenses']} €, solde du mois {r['solde']} €. "
        f"TVA récupérable sur les achats justifiés : {r['tva_recuperable']} € ; TVA à justifier (dépenses sans justificatif) : {r['tva_a_justifier']} €. "
        f"Solde total : {solde_total(reglages)} €."
    )


# ───── véhicules (gasoil, entretien, assurance…) ─────
CATEGORIES_VEHICULE = ("Gasoil", "Entretien", "Assurance", "Péage / parking", "Réparation", "Autre")


def ajouter_vehicule(reglages: dict, nom: str) -> None:
    nom = nom.strip()
    if not nom:
        raise ValueError("Le nom du véhicule est vide.")
    d = charger(reglages)
    if nom.lower() not in [v.lower() for v in d["vehicules"]]:
        d["vehicules"].append(nom)
        sauver(reglages, d)


def cout_vehicules(reglages: dict, mois: str) -> list[dict]:
    """Ce que coûte chaque véhicule ce mois-ci : total, gasoil, autres frais (TTC), du plus coûteux au moins coûteux."""
    d = charger(reglages)
    par: dict[str, dict] = {v: {"vehicule": v, "total": 0.0, "gasoil": 0.0, "autres": 0.0} for v in d["vehicules"]}
    for e in d["ecritures"]:
        if e["sens"] != "depense" or not e.get("vehicule") or _mois(e["date"]) != mois:
            continue
        ligne = par.setdefault(e["vehicule"], {"vehicule": e["vehicule"], "total": 0.0, "gasoil": 0.0, "autres": 0.0})
        ligne["total"] += e["montant_ttc"]
        if e.get("categorie", "").lower() in ("gasoil", "carburant"):
            ligne["gasoil"] += e["montant_ttc"]
        else:
            ligne["autres"] += e["montant_ttc"]
    for l in par.values():
        for k in ("total", "gasoil", "autres"):
            l[k] = round(l[k], 2)
    return sorted(par.values(), key=lambda l: -l["total"])


# ───── coût des employés ─────
def ajouter_paie(reglages: dict, employe: str, date: str, net: float, charges: float = 0.0, taux_tva: float = 0.0) -> list[dict]:
    """Enregistre ce que tu paies à un employé : salaire net et charges (cotisations), à la date où tu paies. Sans TVA."""
    if net <= 0:
        raise ValueError("Le salaire doit être supérieur à zéro.")
    lignes = [ajouter_ecriture(reglages, date, "depense", f"Salaire net {employe}", net, 0.0, "Salaire", employe, employe=employe)]
    if charges > 0:
        lignes.append(ajouter_ecriture(reglages, date, "depense", f"Charges {employe}", charges, 0.0, "Charges sociales", "URSSAF et caisses", employe=employe))
    noter(reglages, "paie_ajoutee")
    return lignes


def cout_employes(reglages: dict, mois: str) -> list[dict]:
    """Par employé : salaire net, charges, coût total payé ce mois-ci, avec les dates de paiement."""
    par: dict[str, dict] = {}
    for e in charger(reglages)["ecritures"]:
        if e["sens"] != "depense" or not e.get("employe") or _mois(e["date"]) != mois:
            continue
        l = par.setdefault(e["employe"], {"employe": e["employe"], "net": 0.0, "charges": 0.0, "total": 0.0, "dates": []})
        cle = "net" if e["categorie"] == "Salaire" else "charges"
        l[cle] += e["montant_ttc"]
        l["total"] += e["montant_ttc"]
        l["dates"].append(e["date"])
    for l in par.values():
        for k in ("net", "charges", "total"):
            l[k] = round(l[k], 2)
        l["dates"] = sorted(set(l["dates"]))
    return sorted(par.values(), key=lambda l: -l["total"])
