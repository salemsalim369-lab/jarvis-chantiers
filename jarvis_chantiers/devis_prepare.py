"""Préparer un devis (brouillon que TU vérifies) : lignes, TVA, totaux, PDF, et message WhatsApp prêt à envoyer par toi.

Rien n'est envoyé par Jarvis : le bouton WhatsApp ouvre WhatsApp avec le message déjà écrit, c'est toi qui appuies sur « envoyer ».
Ce n'est pas un conseil comptable ni juridique : les mentions obligatoires (SIRET, assurance, délais…) sont à vérifier avec ton comptable.
"""
from __future__ import annotations

import datetime as dt
import re
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from .dossiers import nom_role, nom_sur
from .journal import noter


@dataclass
class Ligne:
    designation: str
    quantite: float = 1.0
    prix_unitaire_ht: float = 0.0
    tva: float = 20.0

    @property
    def total_ht(self) -> float:
        return round(self.quantite * self.prix_unitaire_ht, 2)

    @property
    def total_tva(self) -> float:
        return round(self.total_ht * self.tva / 100, 2)


@dataclass
class DevisPrepare:
    client: str
    lignes: list[Ligne] = field(default_factory=list)
    adresse_client: str = ""
    adresse_chantier: str = ""
    numero: str = ""
    date: str = field(default_factory=lambda: dt.date.today().isoformat())
    validite_jours: int = 30
    notes: str = ""
    contact_client: str = ""
    conditions: str = ""

    @property
    def total_ht(self) -> float:
        return round(sum(l.total_ht for l in self.lignes), 2)

    @property
    def total_tva(self) -> float:
        return round(sum(l.total_tva for l in self.lignes), 2)

    @property
    def total_ttc(self) -> float:
        return round(self.total_ht + self.total_tva, 2)


def eur(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ").replace(".", ",") + " €"


def verifier(d: DevisPrepare) -> list[str]:
    """Liste de points à vérifier avant d'envoyer (vide = rien à signaler)."""
    pb = []
    if not d.client.strip():
        pb.append("le nom du client est vide")
    if not d.lignes:
        pb.append("aucune ligne de travaux")
    for i, l in enumerate(d.lignes, 1):
        if not l.designation.strip():
            pb.append(f"ligne {i} : désignation vide")
        if l.quantite <= 0:
            pb.append(f"ligne {i} : quantité à vérifier")
        if l.prix_unitaire_ht <= 0:
            pb.append(f"ligne {i} : prix à renseigner")
    return pb


def creer_pdf(reglages: dict, d: DevisPrepare, chantier: Path | None = None) -> Path:
    """Écrit le PDF du devis (dans le dossier « devis » du chantier si donné, sinon dans « Devis préparés »). Ne remplace jamais un fichier."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    dossier = (chantier / nom_role(reglages, "devis")) if chantier else (Path(reglages["dossier_des_chantiers"]) / "Devis préparés")
    dossier.mkdir(parents=True, exist_ok=True)
    base = nom_sur(f"Devis {d.numero or d.date} {d.client}", 90)
    chemin = dossier / f"{base}.pdf"
    k = 2
    while chemin.exists():
        chemin = dossier / f"{base} ({k}).pdf"
        k += 1
    st = getSampleStyleSheet()
    e = reglages.get("entreprise") or {}
    doc = SimpleDocTemplate(str(chemin), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title=f"Devis {d.numero}")
    el = []
    logo = e.get("logo")
    if logo and Path(logo).is_file():
        try:
            from reportlab.platypus import Image as ImagePdf

            image = ImagePdf(str(logo))
            ratio = image.imageWidth / image.imageHeight if image.imageHeight else 1
            image.drawWidth = min(22 * mm * ratio, 60 * mm)
            image.drawHeight = image.drawWidth / ratio
            image.hAlign = "LEFT"
            el.append(image)
        except Exception:
            pass  # un logo illisible n'empêche jamais de créer le document
    el.append(Paragraph(f"<b>{e.get('nom') or 'Mon entreprise'}</b>", st["Title"]))
    coord = " · ".join(x for x in (e.get("adresse"), f"SIRET {e['siret']}" if e.get("siret") else "", e.get("telephone"), e.get("email")) if x)
    if coord:
        el.append(Paragraph(coord, st["Normal"]))
    el += [Spacer(1, 8), Paragraph(f"<b>DEVIS {d.numero}</b> — {d.date} (valable {d.validite_jours} jours)", st["Heading2"])]
    el.append(Paragraph(f"Client : <b>{d.client}</b><br/>{d.adresse_client}" + (f"<br/>{d.contact_client}" if d.contact_client else ""), st["Normal"]))
    if d.adresse_chantier:
        el.append(Paragraph(f"Adresse du chantier : {d.adresse_chantier}", st["Normal"]))
    el.append(Spacer(1, 10))
    donnees = [["Désignation", "Qté", "PU HT", "TVA", "Total HT"]]
    for l in d.lignes:
        donnees.append([Paragraph(l.designation, st["Normal"]), f"{l.quantite:g}", eur(l.prix_unitaire_ht), f"{l.tva:g} %", eur(l.total_ht)])
    n = len(donnees)
    donnees += [["", "", "", "Total HT", eur(d.total_ht)], ["", "", "", "TVA", eur(d.total_tva)], ["", "", "", "Total TTC", eur(d.total_ttc)]]
    t = Table(donnees, colWidths=[85 * mm, 15 * mm, 28 * mm, 22 * mm, 28 * mm])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, n - 1), 0.4, colors.grey),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("FONTNAME", (3, n), (-1, -1), "Helvetica-Bold"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    el.append(t)
    if d.conditions:
        el += [Spacer(1, 10), Paragraph("<b>Conditions</b><br/>" + d.conditions.replace("\n", "<br/>"), st["Normal"])]
    if d.notes:
        el += [Spacer(1, 10), Paragraph(d.notes.replace("\n", "<br/>"), st["Normal"])]
    if e.get("mentions"):
        el += [Spacer(1, 14), Paragraph(e["mentions"].replace("\n", "<br/>"), st["Italic"])]
    el += [Spacer(1, 18), Paragraph("Bon pour accord — date et signature du client :", st["Normal"])]
    doc.build(el)
    noter(reglages, "devis_pdf_cree", lignes=len(d.lignes))
    return chemin


def numero_whatsapp(telephone: str, indicatif: str = "33") -> str:
    """Numéro au format international sans « + » (06 12 34 56 78 → 33612345678). Renvoie '' si le numéro est inutilisable."""
    brut = (telephone or "").strip()
    chiffres = re.sub(r"\D", "", brut)
    if brut.startswith("+"):
        pass
    elif chiffres.startswith("00"):
        chiffres = chiffres[2:]
    elif chiffres.startswith("0"):
        chiffres = indicatif + chiffres[1:]
    return chiffres if 8 <= len(chiffres) <= 15 else ""


def message_devis(reglages: dict, d: DevisPrepare) -> str:
    signature = reglages.get("signature") or ((reglages.get("entreprise") or {}).get("nom") or "")
    return (
        f"Bonjour {d.client},\n\nVoici votre devis {d.numero} d'un montant de {eur(d.total_ttc)} TTC "
        f"({eur(d.total_ht)} HT), valable {d.validite_jours} jours. Je vous l'envoie en pièce jointe.\n\n"
        f"N'hésitez pas à me poser vos questions.\n{signature}"
    ).strip()


def lien_whatsapp(reglages: dict, d: DevisPrepare, telephone: str = "") -> str:
    """Lien qui ouvre WhatsApp avec le message prêt (toi seul appuies sur « envoyer » ; le PDF se joint à la main). Seulement WhatsApp."""
    num = numero_whatsapp(telephone, reglages.get("indicatif_pays", "33"))
    base = f"https://wa.me/{num}" if num else "https://wa.me/"
    return f"{base}?text={urllib.parse.quote(message_devis(reglages, d))}"


def lien_whatsapp_texte(reglages: dict, texte: str, telephone: str = "") -> str:
    """Lien WhatsApp avec un texte prêt. Jarvis n'envoie rien : tu appuies sur « envoyer » et tu joins le fichier."""
    num = numero_whatsapp(telephone, reglages.get("indicatif_pays", "33"))
    base = f"https://wa.me/{num}" if num else "https://wa.me/"
    return f"{base}?text={urllib.parse.quote(texte)}"
