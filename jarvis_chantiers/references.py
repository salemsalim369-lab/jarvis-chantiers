"""Documents de référence pour former Jarvis sur la TVA, les charges et l'embauche.

Jarvis fournit trois fiches de repères (indicatives) et tu peux ajouter tes propres PDF (guides de l'URSSAF, du fisc, de ta fédération, de ton comptable…).
Ils sont rangés dans « <dossier_des_chantiers>/Références » et appris par la mémoire de Jarvis (étiquette « [Réf] ») : il peut alors répondre en citant la source.
Aucun fichier n'est téléchargé sur internet par Jarvis ; seuls les fichiers que tu ajoutes toi-même sont lus.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from . import connaissances
from .dossiers import nom_sur, racine

FOURNIES = Path(__file__).resolve().parent / "references_fournies"
THEMES = {"tva": "TVA", "charges": "Charges", "embauche": "Embauche", "autre": "Autre"}
PREFIXE = "[Réf"


def _dossier(reglages: dict) -> Path:
    d = racine(reglages) / "Références"
    d.mkdir(parents=True, exist_ok=True)
    return d


def charger_fournies(reglages: dict) -> list[str]:
    """Ajoute à la mémoire les trois fiches fournies (TVA, charges, embauche) si elles n'y sont pas déjà. Renvoie les noms ajoutés."""
    deja = {d["nom"] for d in connaissances.lister(reglages)}
    ajoutes = []
    for source in sorted(FOURNIES.glob("*.txt")):
        theme = {"TVA": "TVA", "CHARGES": "Charges", "EMBAUCHE": "Embauche"}.get(source.stem, source.stem.title())
        nom = f"{PREFIXE} {theme}] repères fournis.txt"
        if nom in deja:
            continue
        cible = _dossier(reglages) / nom
        shutil.copy2(source, cible)
        connaissances.ajouter(reglages, cible)
        ajoutes.append(nom)
    return ajoutes


def ajouter_pdf(reglages: dict, fichier: str | Path, theme: str = "autre") -> str:
    """Copie un PDF (ou texte) de référence et l'apprend. L'original n'est pas touché."""
    source = Path(fichier)
    if source.suffix.lower() not in (".pdf", ".txt", ".md"):
        raise ValueError("Ajoute un fichier PDF ou texte.")
    nom = f"{PREFIXE} {THEMES.get(theme, 'Autre')}] {nom_sur(source.name, 100)}"
    cible = _dossier(reglages) / nom
    k = 2
    while cible.exists():
        cible = _dossier(reglages) / f"{PREFIXE} {THEMES.get(theme, 'Autre')}] ({k}) {nom_sur(source.name, 100)}"
        k += 1
    shutil.copy2(source, cible)
    connaissances.ajouter(reglages, cible)
    return cible.name


def lister(reglages: dict) -> list[str]:
    return [d["nom"] for d in connaissances.lister(reglages) if d["nom"].startswith(PREFIXE)]
