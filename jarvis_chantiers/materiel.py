"""Matériel de sécurité (cordes, harnais, longes, antichutes, casques…) : une fiche par équipement, contrôle approfondi tous les 12 mois, événements exceptionnels.

- Chaque équipement a un numéro, une date d'achat, la date de son dernier contrôle approfondi par une personne compétente (nom du contrôleur + fiche de contrôle conservée).
- Jarvis prévient UN MOIS AVANT les 12 mois, et signale un équipement en retard.
- Après un événement exceptionnel (chute, choc…), l'équipement est marqué « à retirer du service » jusqu'à ce qu'un contrôle soit noté APRÈS l'événement.
- Données sur ton ordinateur, dans « <dossier_des_chantiers>/Matériel/ ». Les fiches de contrôle sont COPIÉES et jamais supprimées.
Jarvis t'aide à suivre les dates : il ne remplace ni le fabricant, ni la personne compétente, ni ta réglementation. En cas de doute sur un équipement, ne l'utilise pas.
"""
from __future__ import annotations

import calendar
import datetime as dt
import secrets
import shutil
from pathlib import Path

from . import contacts
from .dossiers import nom_sur, racine
from .journal import noter

TYPES = ["Corde", "Harnais", "Longe", "Antichute", "Casque", "Descendeur", "Mousqueton / connecteur", "Poulie", "Sangle / anneau", "Autre"]
EVENEMENTS = {"chute": "Chute", "choc": "Choc", "contact_produit": "Contact avec un produit chimique", "autre": "Autre événement"}
MOIS_ENTRE_CONTROLES = 12
JOURS_AVANT = 30


def _dossier(reglages: dict) -> Path:
    d = racine(reglages) / "Matériel"
    d.mkdir(parents=True, exist_ok=True)
    return d


def charger(reglages: dict) -> dict:
    d = contacts._lire(_dossier(reglages) / "materiel.json")
    d.setdefault("equipements", [])
    return d


def sauver(reglages: dict, d: dict) -> None:
    contacts._ecrire(_dossier(reglages) / "materiel.json", d)


def ajouter_mois(date: dt.date, mois: int) -> dt.date:
    m = date.month - 1 + mois
    annee, mois_ = date.year + m // 12, m % 12 + 1
    return dt.date(annee, mois_, min(date.day, calendar.monthrange(annee, mois_)[1]))


def ajouter(reglages: dict, type_: str, designation: str, numero: str, date_achat: str, date_dernier_controle: str = "", controleur: str = "") -> dict:
    """Crée la fiche d'un équipement. Si l'équipement a déjà été contrôlé, donne la date (et le nom du contrôleur) du dernier contrôle."""
    if not designation.strip() and not numero.strip():
        raise ValueError("Donne au moins le nom ou le numéro de l'équipement.")
    dt.date.fromisoformat(date_achat)
    d = charger(reglages)
    if numero.strip() and numero.strip().lower() in [e["numero"].lower() for e in d["equipements"] if e["numero"]]:
        raise ValueError(f"Le numéro {numero} existe déjà.")
    fiche = {"id": secrets.token_hex(4), "type": type_, "designation": designation.strip(), "numero": numero.strip(), "date_achat": date_achat, "controles": [], "evenements": []}
    d["equipements"].append(fiche)
    sauver(reglages, d)
    if date_dernier_controle:
        noter_controle(reglages, fiche["id"], date_dernier_controle, controleur or "(non noté)")
    noter(reglages, "materiel_ajoute")
    return charger(reglages)["equipements"][-1]


def trouver(d: dict, ident: str) -> dict:
    """Retrouve un équipement par son identifiant interne ou son numéro."""
    for e in d["equipements"]:
        if e["id"] == ident or (e["numero"] and e["numero"].lower() == str(ident).lower()):
            return e
    raise KeyError(ident)


def noter_controle(reglages: dict, ident: str, date: str, controleur: str, fiche_controle: str | Path | None = None, remarque: str = "") -> dict:
    """Note un contrôle approfondi fait (date, nom du contrôleur, document de la fiche de contrôle copié dans « Matériel/controles »)."""
    dt.date.fromisoformat(date)
    if not controleur.strip():
        raise ValueError("Écris le nom de la personne qui a fait le contrôle.")
    d = charger(reglages)
    e = trouver(d, ident)
    document = ""
    if fiche_controle:
        source = Path(fiche_controle)
        cible_dossier = _dossier(reglages) / "controles" / nom_sur(e["numero"] or e["id"])
        cible_dossier.mkdir(parents=True, exist_ok=True)
        cible = cible_dossier / f"{date} {nom_sur(source.name, 80)}"
        k = 2
        while cible.exists():
            cible = cible_dossier / f"{date} ({k}) {nom_sur(source.name, 80)}"
            k += 1
        shutil.copy2(source, cible)
        document = str(cible.relative_to(_dossier(reglages))).replace("\\", "/")
    c = {"id": secrets.token_hex(3), "date": date, "controleur": controleur.strip(), "document": document, "remarque": remarque.strip()}
    e["controles"].append(c)
    sauver(reglages, d)
    noter(reglages, "controle_note")
    return c


def declarer_evenement(reglages: dict, ident: str, type_: str = "chute", date: str | None = None, note: str = "") -> dict:
    """Déclare un événement exceptionnel (chute, choc…) : l'équipement est à retirer du service jusqu'à un contrôle fait après cette date."""
    if type_ not in EVENEMENTS:
        raise ValueError(f"Type d'événement inconnu : {', '.join(EVENEMENTS)}")
    jour = date or dt.date.today().isoformat()
    dt.date.fromisoformat(jour)
    d = charger(reglages)
    e = trouver(d, ident)
    ev = {"id": secrets.token_hex(3), "date": jour, "type": type_, "note": note.strip()}
    e["evenements"].append(ev)
    sauver(reglages, d)
    noter(reglages, "evenement_materiel", type=type_)
    return ev


def retirer(reglages: dict, ident: str) -> None:
    """Retire la fiche de la liste (les fiches de contrôle restent sur le disque)."""
    d = charger(reglages)
    e = trouver(d, ident)
    d["equipements"] = [x for x in d["equipements"] if x["id"] != e["id"]]
    sauver(reglages, d)


def dernier_controle(e: dict) -> dict | None:
    return max(e["controles"], key=lambda c: c["date"]) if e["controles"] else None


def prochaine_echeance(e: dict) -> dt.date:
    """Date limite du prochain contrôle : 12 mois après le dernier contrôle (ou après l'achat s'il n'y en a pas eu)."""
    c = dernier_controle(e)
    base = dt.date.fromisoformat(c["date"] if c else e["date_achat"])
    return ajouter_mois(base, MOIS_ENTRE_CONTROLES)


def evenement_non_controle(e: dict) -> dict | None:
    """Dernier événement exceptionnel qui n'a pas été suivi d'un contrôle (ou None)."""
    c = dernier_controle(e)
    en_attente = [ev for ev in e["evenements"] if not c or c["date"] < ev["date"]]
    return max(en_attente, key=lambda ev: ev["date"]) if en_attente else None


def statut(e: dict, aujourdhui: dt.date | None = None) -> dict:
    jour = aujourdhui or dt.date.today()
    ech = prochaine_echeance(e)
    reste = (ech - jour).days
    ev = evenement_non_controle(e)
    if ev:
        etat, message = "retirer", f"{EVENEMENTS[ev['type']]} le {ev['date']} : à retirer du service jusqu'à un contrôle par une personne compétente"
    elif reste < 0:
        etat, message = "retard", f"contrôle en retard de {-reste} jours (échéance le {ech.isoformat()})"
    elif reste <= JOURS_AVANT:
        etat, message = "bientot", f"contrôle à faire avant le {ech.isoformat()} (dans {reste} jours)"
    else:
        etat, message = "ok", f"prochain contrôle avant le {ech.isoformat()}"
    return {"etat": etat, "message": message, "echeance": ech.isoformat(), "jours_restants": reste}


def alertes(reglages: dict, aujourdhui: dt.date | None = None) -> list[dict]:
    """Équipements à retirer, en retard ou à contrôler dans le mois, les plus urgents d'abord."""
    ordre = {"retirer": 0, "retard": 1, "bientot": 2}
    sortie = []
    for e in charger(reglages)["equipements"]:
        s = statut(e, aujourdhui)
        if s["etat"] != "ok":
            sortie.append({"id": e["id"], "nom": e["designation"] or e["type"], "numero": e["numero"], **s})
    return sorted(sortie, key=lambda a: (ordre[a["etat"]], a["jours_restants"]))


def texte_alertes(reglages: dict, aujourdhui: dt.date | None = None) -> str:
    liste = alertes(reglages, aujourdhui)
    if not liste:
        return "Tout ton matériel est à jour : aucun contrôle à faire dans le mois."
    return "Attention matériel : " + " ; ".join(f"{a['nom']}{' numéro ' + a['numero'] if a['numero'] else ''} : {a['message']}" for a in liste) + "."


def fiche_pdf(reglages: dict, ident: str) -> Path:
    """Fiche PDF de l'équipement (avec le logo de l'entreprise s'il est ajouté) : identité, contrôles, événements."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Image as ImagePdf
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib import colors

    e = trouver(charger(reglages), ident)
    dossier = _dossier(reglages) / "fiches"
    dossier.mkdir(parents=True, exist_ok=True)
    base = nom_sur(f"Fiche {e['type']} {e['numero'] or e['id']}", 80)
    chemin = dossier / f"{base}.pdf"
    k = 2
    while chemin.exists():
        chemin = dossier / f"{base} ({k}).pdf"
        k += 1
    st = getSampleStyleSheet()
    el = []
    logo = contacts.logo_entreprise(reglages)
    if logo:
        try:
            im = ImagePdf(str(logo))
            ratio = im.imageWidth / im.imageHeight if im.imageHeight else 1
            im.drawWidth = min(22 * mm * ratio, 60 * mm)
            im.drawHeight = im.drawWidth / ratio
            im.hAlign = "LEFT"
            el.append(im)
        except Exception:
            pass
    nom_entreprise = contacts.entreprise_pour_devis(reglages).get("nom") or ""
    if nom_entreprise:
        el.append(Paragraph(f"<b>{nom_entreprise}</b>", st["Heading3"]))
    el.append(Paragraph(f"Fiche de suivi de matériel : {e['designation'] or e['type']}", st["Title"]))
    s = statut(e)
    el.append(Paragraph(f"Type : {e['type']}<br/>Numéro : {e['numero'] or '—'}<br/>Date d'achat : {e['date_achat']}<br/>État du suivi : {s['message']}", st["Normal"]))
    el.append(Spacer(1, 10))
    lignes = [["Date du contrôle", "Contrôleur", "Fiche de contrôle", "Remarque"]] + [[c["date"], c["controleur"], c["document"] or "—", c["remarque"] or ""] for c in sorted(e["controles"], key=lambda c: c["date"])]
    t = Table(lignes, colWidths=[35 * mm, 50 * mm, 55 * mm, 35 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0"))]))
    el.append(Paragraph("<b>Contrôles approfondis</b>", st["Heading3"]))
    el.append(t if e["controles"] else Paragraph("Aucun contrôle noté.", st["Normal"]))
    el.append(Spacer(1, 10))
    el.append(Paragraph("<b>Événements exceptionnels</b>", st["Heading3"]))
    if e["evenements"]:
        for ev in sorted(e["evenements"], key=lambda x: x["date"]):
            el.append(Paragraph(f"{ev['date']} · {EVENEMENTS.get(ev['type'], ev['type'])} {('— ' + ev['note']) if ev['note'] else ''}", st["Normal"]))
    else:
        el.append(Paragraph("Aucun.", st["Normal"]))
    SimpleDocTemplate(str(chemin), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title="Fiche matériel").build(el)
    return chemin
