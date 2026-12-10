"""Extraction des informations d'un devis à partir de son texte : client, adresse du chantier, coordonnées, montants, dates.

Règles simples (expressions régulières) pensées pour les devis français : elles ne devinent rien. Un champ introuvable reste vide
(None) et c'est à l'utilisateur de le compléter ou de le corriger avant de créer le dossier. Aucun texte n'est conservé ni journalisé ici.
"""
from __future__ import annotations

import datetime as dt
import re
import statistics
from dataclasses import asdict, dataclass, field
from typing import Optional

MOIS = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
    "août": 8, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}

RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
RE_TELEPHONE = re.compile(r"(?<!\d)(?:\+33\s?|0)[1-9](?:[\s.\-]?\d{2}){4}(?!\d)")
RE_SIRET = re.compile(r"(?<!\d)\d{3}\s?\d{3}\s?\d{3}\s?\d{5}(?!\d)")
RE_CODE_POSTAL_VILLE = re.compile(r"(?<!\d)(\d{5})\s+([A-ZÀ-Ÿ][\wÀ-ÿ'’\- ]{1,40})")
RE_DATE_NUM = re.compile(r"(?<!\d)(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})(?!\d)")
RE_DATE_LETTRES = re.compile(r"(?<!\d)(\d{1,2})(?:er)?\s+(" + "|".join(MOIS) + r")\s+(\d{4})", re.IGNORECASE)
RE_NUMERO = re.compile(r"(?:devis|facture)\s*(?:n°|no|num[ée]ro|#)?\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/_.]{2,24})", re.IGNORECASE)
RE_MONTANT = r"(-?\d{1,3}(?:[\s  .]\d{3})*(?:[.,]\d{1,2})?|-?\d+(?:[.,]\d{1,2})?)\s*(?:€|eur|euros?)?"


def _nombre(texte: str) -> Optional[float]:
    """Convertit « 1 234,56 » ou « 1.234,56 » ou « 1234.56 » en nombre ; None si impossible."""
    t = texte.replace(" ", "").replace(" ", "").replace(" ", "")
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".")
    elif "," in t:
        t = t.replace(",", ".")
    elif t.count(".") > 1:
        t = t.replace(".", "")
    try:
        return round(float(t), 2)
    except ValueError:
        return None


def _montant_apres(libelles: list[str], texte: str) -> Optional[float]:
    """Premier montant qui suit l'un des libellés (« Total TTC », « Net à payer »…), sur la même ligne ou la suivante."""
    for lib in libelles:
        m = re.search(rf"{lib}[^\d\n-]{{0,40}}?{RE_MONTANT}", texte, re.IGNORECASE)
        if m:
            valeur = _nombre(m.group(1))
            if valeur is not None:
                return valeur
        m = re.search(rf"{lib}[^\n]*\n[^\d\n-]{{0,20}}{RE_MONTANT}", texte, re.IGNORECASE)
        if m:
            valeur = _nombre(m.group(1))
            if valeur is not None:
                return valeur
    return None


def _date(m: re.Match, lettres: bool) -> Optional[str]:
    try:
        if lettres:
            return dt.date(int(m.group(3)), MOIS[m.group(2).lower()], int(m.group(1))).isoformat()
        annee = int(m.group(3))
        if annee < 100:
            annee += 2000
        return dt.date(annee, int(m.group(2)), int(m.group(1))).isoformat()
    except (ValueError, KeyError):
        return None


def _date_apres(libelles: list[str], texte: str) -> Optional[str]:
    for lib in libelles:
        for m in re.finditer(lib, texte, re.IGNORECASE):
            morceau = texte[m.end(): m.end() + 60]
            n = RE_DATE_NUM.search(morceau)
            l = RE_DATE_LETTRES.search(morceau)
            candidats = [(x.start(), _date(x, lettres)) for x, lettres in ((n, False), (l, True)) if x]
            candidats = [c for c in candidats if c[1]]
            if candidats:
                return min(candidats)[1]
    return None


def _lignes_apres(libelles: list[str], texte: str, nombre: int = 3) -> list[str]:
    """Lignes non vides qui suivent un libellé (« Client », « Adresse du chantier »…), jusqu'à une ligne vide."""
    lignes = texte.splitlines()
    for i, ligne in enumerate(lignes):
        for lib in libelles:
            m = re.search(rf"^\W*{lib}\b\W*(.*)$", ligne.strip(), re.IGNORECASE)
            if m:
                recueillies = [m.group(1).strip()] if m.group(1).strip() else []
                for suivante in lignes[i + 1:]:
                    s = suivante.strip().strip("|").strip()
                    if not s:
                        if recueillies:
                            break
                        continue
                    recueillies.append(s)
                    if len(recueillies) >= nombre:
                        break
                return recueillies
    return []


@dataclass
class Devis:
    """Informations lues sur un devis. Un champ None veut dire « introuvable » : à compléter par l'utilisateur."""

    numero: Optional[str] = None
    date_devis: Optional[str] = None
    date_validite: Optional[str] = None
    date_debut_travaux: Optional[str] = None
    entreprise_siret: Optional[str] = None
    client: Optional[str] = None
    client_adresse: Optional[str] = None
    chantier_adresse: Optional[str] = None
    chantier_code_postal: Optional[str] = None
    chantier_ville: Optional[str] = None
    emails: list[str] = field(default_factory=list)
    telephones: list[str] = field(default_factory=list)
    total_ht: Optional[float] = None
    tva: Optional[float] = None
    total_ttc: Optional[float] = None

    def en_dictionnaire(self) -> dict:
        return asdict(self)


def extraire_devis(texte: str) -> Devis:
    """Lit le texte d'un devis (issu de docling ou de l'OCR) et renvoie ce qui a pu être trouvé."""
    d = Devis()
    m = RE_NUMERO.search(texte)
    if m:
        d.numero = m.group(1).strip(".-/_")
    d.date_devis = _date_apres([r"date\s+du\s+devis", r"date\s+d['’]?[ée]mission", r"\bdate\b\s*:"], texte)
    d.date_validite = _date_apres([r"validit[ée]", r"valable\s+jusqu"], texte)
    d.date_debut_travaux = _date_apres([r"d[ée]but\s+(?:des\s+)?travaux", r"d[ée]but\s+du\s+chantier", r"d[ée]marrage"], texte)
    m = RE_SIRET.search(texte)
    if m:
        d.entreprise_siret = re.sub(r"\s", "", m.group(0))

    client = _lignes_apres([r"client", r"destinataire", r"adress[ée]\s+[àa]", r"maître\s+d['’]ouvrage"], texte, 3)
    if client:
        d.client = client[0]
        d.client_adresse = ", ".join(client[1:]) or None
        # docling regroupe parfois nom et adresse sur une seule ligne : on coupe au premier numéro de rue
        coupe = re.search(r"\s(?=\d{1,3}\s|\d{1,3}\s?(?:bis|ter)?\s)", d.client)
        if coupe and not d.client_adresse:
            d.client, d.client_adresse = d.client[: coupe.start()].strip(), d.client[coupe.start():].strip()
    chantier = _lignes_apres([r"adresse\s+du\s+chantier", r"lieu\s+des\s+travaux", r"adresse\s+des\s+travaux", r"chantier"], texte, 2)
    if chantier:
        d.chantier_adresse = ", ".join(chantier)
        cp = RE_CODE_POSTAL_VILLE.search(d.chantier_adresse)
        if cp:
            d.chantier_code_postal, d.chantier_ville = cp.group(1), cp.group(2).strip()
    elif d.client_adresse:
        cp = RE_CODE_POSTAL_VILLE.search(d.client_adresse)
        if cp:
            d.chantier_code_postal, d.chantier_ville = cp.group(1), cp.group(2).strip()

    d.emails = sorted(set(RE_EMAIL.findall(texte)))
    d.telephones = sorted({re.sub(r"[\s.\-]", "", t) for t in RE_TELEPHONE.findall(texte)})
    d.total_ht = _montant_apres([r"total\s+h\.?t\.?(?:\s+net)?", r"montant\s+h\.?t\.?", r"sous[- ]total\s+h\.?t\.?"], texte)
    d.tva = _montant_apres([r"(?:total\s+)?t\.?v\.?a\.?(?:\s+\d{1,2}(?:[.,]\d+)?\s*%)?", r"montant\s+tva"], texte)
    d.total_ttc = _montant_apres([r"total\s+t\.?t\.?c\.?", r"net\s+[àa]\s+payer", r"montant\s+t\.?t\.?c\.?"], texte)
    # Cohérence : si le TTC manque mais HT et TVA sont là (ou l'inverse), on le calcule (jamais inventé sinon)
    if d.total_ttc is None and d.total_ht is not None and d.tva is not None:
        d.total_ttc = round(d.total_ht + d.tva, 2)
    if d.total_ht is None and d.total_ttc is not None and d.tva is not None:
        d.total_ht = round(d.total_ttc - d.tva, 2)
    return d


def champs_manquants(d: Devis) -> list[str]:
    """Liste des informations importantes que la lecture n'a pas trouvées."""
    attendus = {
        "client": d.client, "adresse du chantier": d.chantier_adresse, "numéro du devis": d.numero,
        "date du devis": d.date_devis, "total HT": d.total_ht, "total TTC": d.total_ttc,
    }
    return [nom for nom, valeur in attendus.items() if valeur in (None, "")]


def mediane(valeurs: list[float]) -> float:
    return statistics.median(valeurs)
