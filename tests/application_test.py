# Fichier principal utilisé par le simulateur NiceGUI : déclare la page de Jarvis.
from nicegui import app, ui

from jarvis_chantiers import interface

interface.enregistrer_pages()
app.add_static_files("/static", str(interface.STATIQUE))
ui.run(storage_secret="essai", reload=False)
