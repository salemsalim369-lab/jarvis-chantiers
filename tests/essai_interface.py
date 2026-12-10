"""Essai réel de l'interface : démarre le serveur sur le port 8099 (sans ouvrir le navigateur). Arrêt : Ctrl+C."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nicegui import app, ui

from jarvis_chantiers import interface  # noqa: F401  (enregistre la page « / »)

interface.enregistrer_pages()
app.add_static_files("/static", str(interface.STATIQUE))
ui.run(host="127.0.0.1", port=8099, show=False, reload=False, storage_secret="essai", title="Jarvis Chantiers", language="fr")
