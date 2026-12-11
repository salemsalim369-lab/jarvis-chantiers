"""Une version de Jarvis PAR client, avec ses propres données, sans jamais rien mélanger.

Chaque client est un « profil » : un dossier à lui dans « Documents\\Jarvis\\<nom du client> » qui contient son fichier de réglages (reglages.yaml), ses chantiers,
ses devis et photos, ses contacts, ses employés, sa comptabilité et la mémoire de son Jarvis (« Former mon Jarvis »). Ses connexions Google et Calendly sont rangées
dans le coffre Windows sous SON nom (un jeton par client) : le Jarvis d'un client ne peut jamais lire ni écrire dans les données d'un autre.

Le profil est choisi au lancement (Jarvis.bat) ; la variable d'environnement JARVIS_PROFIL le transmet au reste du programme. Sans profil, Jarvis garde l'ancien
fonctionnement (reglages.yaml à côté du programme), ce qui ne change rien pour une installation existante.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

VARIABLE = "JARVIS_PROFIL"
VARIABLE_RACINE = "JARVIS_RACINE_PROFILS"  # surtout pour les tests
PROJET = Path(__file__).resolve().parent.parent
PORT_DE_BASE = 8080
_INTERDITS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def racine_profils() -> Path:
    return Path(os.environ.get(VARIABLE_RACINE) or (Path.home() / "Documents" / "Jarvis"))


def nom_sur(nom: str) -> str:
    """Nom de profil valable comme nom de dossier Windows."""
    propre = re.sub(r"\s+", " ", _INTERDITS.sub(" ", nom or "")).strip(" .")
    return propre[:40]


def profil_actif() -> str:
    return nom_sur(os.environ.get(VARIABLE, ""))


def suffixe_coffre() -> str:
    """Ajouté au nom des entrées du coffre Windows : un jeton Google par client."""
    p = profil_actif()
    return f"-{p}" if p else ""


def dossier_profil(nom: str) -> Path:
    return racine_profils() / nom_sur(nom)


def fichier_reglages(nom: str) -> Path:
    return dossier_profil(nom) / "reglages.yaml"


def lister() -> list[str]:
    r = racine_profils()
    if not r.is_dir():
        return []
    return sorted(p.name for p in r.iterdir() if p.is_dir() and (p / "reglages.yaml").exists())


def _port_libre() -> int:
    pris = set()
    for n in lister():
        m = re.search(r"(?m)^port_interface:\s*(\d+)", fichier_reglages(n).read_text(encoding="utf-8"))
        if m:
            pris.add(int(m.group(1)))
    port = PORT_DE_BASE
    while port in pris:
        port += 1
    return port


def creer(nom: str) -> str:
    """Crée le profil d'un client (dossier, réglages à lui, port à lui). Renvoie son nom. Ne touche à aucun profil existant."""
    propre = nom_sur(nom)
    if not propre:
        raise ValueError("Le nom du client est vide.")
    if propre.lower() in [n.lower() for n in lister()]:  # Windows ne distingue pas majuscules et minuscules : jamais d'écrasement d'un client existant
        raise ValueError(f"Le profil « {propre} » existe déjà.")
    dossier = dossier_profil(propre)
    dossier.mkdir(parents=True, exist_ok=True)
    modele = (PROJET / "reglages.yaml").read_text(encoding="utf-8")
    donnees = str(dossier / "Mes chantiers").replace("\\", "/")
    modele = re.sub(r"(?m)^dossier_des_chantiers:.*$", f'dossier_des_chantiers: "{donnees}"', modele)
    modele = re.sub(r"(?m)^port_interface:.*$", f"port_interface: {_port_libre()}", modele)
    (dossier / "reglages.yaml").write_text(modele, encoding="utf-8")
    return propre


def choisir_dans_la_console(entree=input, sortie=print) -> str:
    """Menu de lancement : choisit ou crée le profil du client. Renvoie son nom (jamais vide)."""
    existants = lister()
    while True:
        if existants:
            sortie("\n  Pour quel client veux-tu ouvrir Jarvis ?\n")
            for i, n in enumerate(existants, 1):
                sortie(f"    {i}. {n}")
            sortie(f"    {len(existants) + 1}. Ajouter un nouveau client")
            choix = entree("\n  Tape le numéro puis Entrée : ").strip()
            if choix.isdigit() and 1 <= int(choix) <= len(existants):
                return existants[int(choix) - 1]
            if choix != str(len(existants) + 1):
                sortie("  Je n'ai pas compris, essaie encore.")
                continue
        nom = entree("\n  Nom du client (ex. le nom de l'entreprise) : ")
        try:
            return creer(nom)
        except ValueError as e:
            sortie(f"  {e}")
            existants = lister()
