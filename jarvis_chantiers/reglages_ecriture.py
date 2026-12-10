"""Écriture ciblée dans reglages.yaml : on ne modifie que la ligne ou le bloc demandé, tout le reste (commentaires compris) est conservé.

Sert à l'interface : les noms des dossiers (zone « Rangement ») et l'option de rangement automatique sont gardés dans le fichier de réglages.
Aucun mot de passe ni jeton n'est jamais écrit ici.
"""
from __future__ import annotations

import re
from pathlib import Path

from .reglages import FICHIER_REGLAGES


def _guillemets(valeur: str) -> str:
    return '"' + valeur.replace("\\", "\\\\").replace('"', '\\"') + '"'


def ecrire_liste(cle: str, valeurs: list[str], chemin: Path | None = None) -> None:
    """Remplace le bloc « cle: » (liste) par la nouvelle liste, ou l'ajoute à la fin du fichier."""
    fichier = chemin or FICHIER_REGLAGES
    texte = fichier.read_text(encoding="utf-8") if fichier.exists() else ""
    bloc = f"{cle}:\n" + "".join(f"  - {_guillemets(v)}\n" for v in valeurs)
    motif = re.compile(rf"(?m)^{re.escape(cle)}:[ \t]*\r?\n(?:[ \t]+-[^\n]*\r?\n?)+")
    if motif.search(texte):
        texte = motif.sub(lambda _m: bloc, texte, count=1)
    else:
        texte = texte.rstrip("\n") + "\n\n" + bloc
    fichier.write_text(texte, encoding="utf-8")


def ecrire_valeur(cle: str, valeur: bool | str | int, chemin: Path | None = None) -> None:
    """Remplace la ligne « cle: valeur » (ou l'ajoute à la fin)."""
    fichier = chemin or FICHIER_REGLAGES
    texte = fichier.read_text(encoding="utf-8") if fichier.exists() else ""
    if isinstance(valeur, bool):
        v = "true" if valeur else "false"
    elif isinstance(valeur, int):
        v = str(valeur)
    else:
        v = _guillemets(valeur)
    ligne = f"{cle}: {v}\n"
    motif = re.compile(rf"(?m)^{re.escape(cle)}:[^\n]*\n?")
    if motif.search(texte):
        texte = motif.sub(lambda _m: ligne, texte, count=1)
    else:
        texte = texte.rstrip("\n") + "\n\n" + ligne
    fichier.write_text(texte, encoding="utf-8")
