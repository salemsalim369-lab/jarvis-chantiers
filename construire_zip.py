"""Fabrique le zip propre à partager (sans .venv, sans journaux, sans secrets) : python construire_zip.py"""
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent
SORTIE = RACINE / "dist" / "jarvis-chantiers.zip"
EXCLUS_DOSSIERS = {".venv", "__pycache__", "dist", ".git", ".pytest_cache", "Mes chantiers", "Base Jarvis", "Contacts", "Devis préparés"}
EXCLUS_FICHIERS = {"installation.log", "essai-reel.log", "essai-interface.log", "journal.txt", "drives.json"}
SORTIE.parent.mkdir(exist_ok=True)
n = 0
with zipfile.ZipFile(SORTIE, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for chemin in sorted(RACINE.rglob("*")):
        relatif = chemin.relative_to(RACINE)
        if any(p in EXCLUS_DOSSIERS for p in relatif.parts) or chemin.name in EXCLUS_FICHIERS or chemin.suffix in {".pyc", ".token"} or "client_secret" in chemin.name or chemin.name == "client_google.json":
            continue
        if chemin.is_file():
            z.write(chemin, "jarvis-chantiers/" + str(relatif).replace("\\", "/"))
            n += 1
print(n, "fichiers ->", SORTIE, SORTIE.stat().st_size // 1024, "Ko")
