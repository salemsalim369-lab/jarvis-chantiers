"""Journal local SANS contenu : on note seulement ce qui s'est passé (type d'action, nombre de pages, réussite),
jamais le texte d'un devis, ni un nom de client, ni une adresse, ni le contenu ou l'objet d'un mail.
Le journal reste sur ton ordinateur (dossier des chantiers, journal.txt).
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path


def noter(reglages: dict, evenement: str, **details: int | bool | str) -> None:
    """Ajoute une ligne au journal. Seuls des nombres, des booléens et de courts mots-clés sont acceptés."""
    racine = Path(reglages["dossier_des_chantiers"])
    racine.mkdir(parents=True, exist_ok=True)
    parties = []
    for cle, valeur in details.items():
        if isinstance(valeur, str) and (len(valeur) > 30 or " " in valeur):
            continue  # une phrase ou un nom : ne jamais écrire de contenu dans le journal
        parties.append(f"{cle}={valeur}")
    ligne = f"{_dt.datetime.now().isoformat(timespec='seconds')} {evenement} {' '.join(parties)}".rstrip()
    with open(racine / "journal.txt", "a", encoding="utf-8") as f:
        f.write(ligne + "\n")
