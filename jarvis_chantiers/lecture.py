"""Lecture locale des documents : docling (PDF) et PaddleOCR (photos et scans).

- docling (licence MIT, https://github.com/docling-project/docling) lit les devis et factures en PDF.
- PaddleOCR (licence Apache 2.0, https://github.com/PaddlePaddle/PaddleOCR) lit les devis pris en photo ou scannés.
Tout est traité sur ton ordinateur : le texte lu reste en mémoire, il n'est ni envoyé nulle part ni écrit dans le journal.
Les bibliothèques sont chargées seulement au moment de s'en servir (démarrage rapide, installation partielle possible).
"""
from __future__ import annotations

from pathlib import Path

EXTENSIONS_PDF = {".pdf"}
EXTENSIONS_IMAGES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}

_ocr = None  # moteur PaddleOCR, créé une seule fois (le chargement des modèles est long)


def lire_pdf(chemin: Path) -> str:
    """Texte d'un PDF avec docling. Un PDF scanné (sans texte) est relu page par page avec docling puis, si besoin, par l'OCR."""
    from docling.document_converter import DocumentConverter  # chargement différé

    resultat = DocumentConverter().convert(str(chemin))
    return resultat.document.export_to_markdown()


def _moteur_ocr(langue: str):
    global _ocr
    if _ocr is None:
        from paddleocr import PaddleOCR  # chargement différé

        # PaddleOCR 3.x : lecture du texte avec les modèles par défaut de la langue demandée
        # enable_mkldnn=False : évite un plantage connu de PaddlePaddle 3.x sur processeur Windows (erreur « ConvertPirAttribute2RuntimeAttribute »)
        _ocr = PaddleOCR(lang=langue, use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False, enable_mkldnn=False)
    return _ocr


def lire_image(chemin: Path, langue: str = "fr") -> str:
    """Texte d'une photo ou d'un scan avec PaddleOCR."""
    moteur = _moteur_ocr(langue)
    resultats = moteur.predict(str(chemin))
    lignes: list[str] = []
    for page in resultats:
        textes = page["rec_texts"] if isinstance(page, dict) else getattr(page, "rec_texts", [])
        lignes.extend(str(t) for t in textes)
    return "\n".join(lignes)


def lire_document(chemin: str | Path, langue: str = "fr") -> str:
    """Choisit automatiquement docling (PDF) ou PaddleOCR (image) selon l'extension du fichier."""
    chemin = Path(chemin)
    extension = chemin.suffix.lower()
    if extension in EXTENSIONS_PDF:
        return lire_pdf(chemin)
    if extension in EXTENSIONS_IMAGES:
        return lire_image(chemin, langue)
    raise ValueError(f"Type de fichier non pris en charge : {extension or '(sans extension)'}")
