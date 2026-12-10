"""Essai réel (hors tests automatiques) : fabrique un faux devis en PDF et en photo, puis le relit avec docling et PaddleOCR.
Lancer : .venv\\Scripts\\python.exe tests\\essai_reel.py   (télécharge les modèles de lecture au premier usage)."""
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis_chantiers.extraction import champs_manquants, extraire_devis
from jarvis_chantiers.lecture import lire_document

LIGNES = [
    "SARL Toiture Exemple - SIRET 123 456 789 00012",
    "Tel : 01 23 45 67 89 - contact@toiture-exemple.fr",
    "",
    "DEVIS N° D-2026-0142",
    "Date du devis : 12/03/2026",
    "",
    "Client",
    "Mme Claire Dupont",
    "12 rue des Lilas",
    "75012 Paris",
    "",
    "Adresse du chantier",
    "8 chemin du Moulin",
    "33000 Bordeaux",
    "",
    "Renovation de toiture 1 250,00 EUR",
    "Total HT : 4 250,00 EUR",
    "TVA 10 % : 425,00 EUR",
    "Total TTC : 4 675,00 EUR",
]

dossier = Path(tempfile.mkdtemp(prefix="essai-jarvis-"))
pdf = dossier / "devis-essai.pdf"
c = canvas.Canvas(str(pdf), pagesize=A4)
y = 800
for ligne in LIGNES:
    c.drawString(60, y, ligne)
    y -= 22
c.save()

image = Image.new("RGB", (1100, 1100), "white")
d = ImageDraw.Draw(image)
try:
    police = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 34)
except Exception:
    police = ImageFont.load_default()
y = 40
for ligne in LIGNES:
    d.text((50, y), ligne, fill="black", font=police)
    y += 48
photo = dossier / "devis-essai.png"
image.save(photo)

for fichier in (pdf, photo):
    texte = lire_document(fichier)
    devis = extraire_devis(texte)
    print(f"== {fichier.name} : {len(texte)} caractères lus")
    print("   client:", devis.client, "| chantier:", devis.chantier_adresse, "| TTC:", devis.total_ttc, "| numéro:", devis.numero)
    print("   manquants:", champs_manquants(devis) or "aucun")
