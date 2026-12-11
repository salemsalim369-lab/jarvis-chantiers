"""Commandes de Jarvis Chantiers (tout en français).

Exemples :
    python -m jarvis_chantiers lire devis.pdf          # lit un devis et montre ce qui a été trouvé (rien n'est créé)
    python -m jarvis_chantiers nouveau devis.pdf       # relit le devis, te laisse corriger, puis crée le dossier du chantier
    python -m jarvis_chantiers suivi                   # liste les chantiers et leur étape
    python -m jarvis_chantiers avancer "Dupont"        # passe le chantier à l'étape suivante
    python -m jarvis_chantiers photos "Dupont" a.jpg b.jpg
    python -m jarvis_chantiers marche                  # compare les prix des devis enregistrés
    python -m jarvis_chantiers interface               # ouvre l'interface dans le navigateur (le plus simple)
    python -m jarvis_chantiers connecter gmail         # connecte TON compte Google, service par service (gmail, drive, agenda)
    python -m jarvis_chantiers gmail                   # propose les devis reçus par mail (lecture seule)
    python -m jarvis_chantiers drive "Dupont"          # range le dossier dans TON Drive (après ta validation)
    python -m jarvis_chantiers deconnecter             # supprime le jeton Google de cet ordinateur
    python -m jarvis_chantiers message relance         # affiche un modèle de message à copier (rien n'est envoyé)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import dossiers, marche
from .confirmation import valider
from .extraction import Devis, champs_manquants, extraire_devis
from .reglages import charger_reglages


def _afficher_devis(d: Devis) -> None:
    for cle, valeur in d.en_dictionnaire().items():
        print(f"  {cle.replace('_', ' ')} : {valeur if valeur not in (None, [], '') else '(introuvable)'}")
    manque = champs_manquants(d)
    if manque:
        print("À vérifier ou compléter : " + ", ".join(manque))


def _corriger(d: Devis) -> Devis:
    """Laisse l'utilisateur corriger un champ (Entrée = garder la valeur lue). Les montants se saisissent avec une virgule ou un point."""
    print("Appuie sur Entrée pour garder la valeur lue, ou tape la bonne valeur.")
    for cle in ("numero", "date_devis", "client", "client_adresse", "chantier_adresse", "total_ht", "tva", "total_ttc"):
        actuel = getattr(d, cle)
        saisie = input(f"  {cle.replace('_', ' ')} [{actuel if actuel is not None else ''}] : ").strip()
        if saisie:
            if cle in ("total_ht", "tva", "total_ttc"):
                try:
                    setattr(d, cle, float(saisie.replace(",", ".").replace(" ", "")))
                except ValueError:
                    print("   (montant non reconnu, valeur gardée)")
            else:
                setattr(d, cle, saisie)
    return d


def _trouver_chantier(reglages: dict, motif: str) -> Path:
    candidats = [p for p in dossiers.lister_chantiers(reglages) if motif.lower() in p.name.lower()]
    if not candidats:
        raise SystemExit(f"Aucun chantier ne correspond à « {motif} ». Lance « suivi » pour voir la liste.")
    if len(candidats) > 1:
        print("Plusieurs chantiers correspondent :")
        for i, p in enumerate(candidats, 1):
            print(f"  {i}. {p.name}")
        n = input("Numéro du chantier : ").strip()
        return candidats[int(n) - 1] if n.isdigit() and 1 <= int(n) <= len(candidats) else sys.exit("Choix annulé.")
    return candidats[0]


def principal(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="jarvis_chantiers", description="Jarvis Chantiers : devis, dossiers de chantier et comparaison de prix, en local.")
    sp = ap.add_subparsers(dest="commande", required=True)
    for nom, aide in [("lire", "lit un devis (PDF ou photo)"), ("nouveau", "crée le dossier d'un chantier à partir d'un devis")]:
        p = sp.add_parser(nom, help=aide)
        p.add_argument("fichier")
    sp.add_parser("interface", help="ouvre l'interface dans le navigateur")
    sp.add_parser("lancer", help="choisit le client puis ouvre son Jarvis (utilisé par Jarvis.bat)")
    sp.add_parser("suivi", help="liste les chantiers et leur étape")
    p = sp.add_parser("avancer", help="passe un chantier à l'étape suivante")
    p.add_argument("chantier")
    p = sp.add_parser("photos", help="ajoute des photos de fin de chantier")
    p.add_argument("chantier")
    p.add_argument("fichiers", nargs="+")
    sp.add_parser("marche", help="compare les prix des devis enregistrés")
    p = sp.add_parser("connecter", help="connecte un service Google (gmail, drive ou agenda)")
    p.add_argument("service", nargs="?", default="drive", choices=["gmail", "drive", "agenda"])
    sp.add_parser("gmail", help="cherche les devis reçus par mail (lecture seule)")
    p = sp.add_parser("drive", help="range un dossier dans ton Drive")
    p.add_argument("chantier")
    sp.add_parser("deconnecter", help="supprime le jeton Google de cet ordinateur")
    p = sp.add_parser("message", help="affiche un modèle de message (rien n'est envoyé)")
    p.add_argument("modele", nargs="?")
    a = ap.parse_args(argv)
    reglages = charger_reglages()

    if a.commande == "lancer":
        import os
        import subprocess

        from . import profils

        nom = profils.choisir_dans_la_console()
        print(f"\n  Jarvis de « {nom} » : ses données sont dans {profils.dossier_profil(nom)}\n")
        return subprocess.call([sys.executable, "-m", "jarvis_chantiers", "interface"], env={**os.environ, profils.VARIABLE: nom})

    if a.commande == "interface":
        from .interface import demarrer

        demarrer()
        return 0

    if a.commande in ("lire", "nouveau"):
        from .lecture import lire_document

        print("Lecture en cours (sur ton ordinateur)…")
        d = extraire_devis(lire_document(a.fichier, reglages["langue_ocr"]))
        _afficher_devis(d)
        if a.commande == "nouveau":
            if valider("Créer le dossier de ce chantier"):
                d = _corriger(d)
                dossier = dossiers.creer_dossier(reglages, d, a.fichier, input("Titre du chantier (facultatif) : ").strip() or None)
                print(f"Dossier créé : {dossier}")
    elif a.commande == "suivi":
        liste = dossiers.lister_chantiers(reglages)
        print("\n".join(dossiers.resume(p) for p in liste) if liste else "Aucun chantier pour le moment.")
    elif a.commande == "avancer":
        dossier = _trouver_chantier(reglages, a.chantier)
        etapes = reglages["etapes_du_suivi"]
        if valider(f"Passer « {dossier.name} » à l'étape suivante ({' → '.join(etapes)})"):
            print("Nouvelle étape :", dossiers.avancer(reglages, dossier))
    elif a.commande == "photos":
        dossier = _trouver_chantier(reglages, a.chantier)
        print(dossiers.ajouter_photos(reglages, dossier, a.fichiers), "photo(s) copiée(s) (les originaux ne sont pas touchés).")
    elif a.commande == "marche":
        liste = dossiers.lister_chantiers(reglages)
        print(marche.texte_comparaison(marche.comparer(marche.collecter(liste))))
    elif a.commande == "connecter":
        from . import google_acces

        google_acces.connecter(reglages, a.service)
        print(f"Google ({a.service}) est connecté. Le jeton est dans le coffre sécurisé de Windows. Pour le retirer : deconnecter")
    elif a.commande == "gmail":
        from . import gmail
        from .lecture import lire_document

        pieces = gmail.chercher_devis(reglages)
        if not pieces:
            print("Aucune pièce jointe correspondante.")
            return 0
        for i, p in enumerate(pieces, 1):
            print(f"{i}. {p.nom} ({p.taille // 1024} Ko) · {p.expediteur} · {p.objet} · {p.date}")
        choix = input("Numéros à lire (ex. 1,3) ou Entrée pour annuler : ").strip()
        for n in [c for c in choix.replace(" ", "").split(",") if c.isdigit()]:
            piece = pieces[int(n) - 1]
            chemin = gmail.telecharger(reglages, piece)
            d = extraire_devis(lire_document(chemin, reglages["langue_ocr"]))
            print(f"--- {piece.nom}")
            _afficher_devis(d)
            if valider("Créer le dossier de ce chantier"):
                dossier = dossiers.creer_dossier(reglages, _corriger(d), chemin)
                print(f"Dossier créé : {dossier}")
    elif a.commande == "drive":
        from . import drive

        dossier = _trouver_chantier(reglages, a.chantier)
        if valider(f"Copier « {dossier.name} » dans ton Google Drive (dossier « {reglages['nom_dossier_drive']} »)"):
            print(drive.envoyer_dossier(reglages, dossier), "fichier(s) envoyé(s).")
    elif a.commande == "deconnecter":
        from . import google_acces

        print("Jeton supprimé de cet ordinateur." if google_acces.deconnecter() else "Aucun jeton à supprimer.")
    elif a.commande == "message":
        modeles = reglages["modeles_de_messages"]
        if not a.modele or a.modele not in modeles:
            print("Modèles disponibles :", ", ".join(modeles))
        else:
            print(modeles[a.modele].replace("{signature}", reglages.get("signature", "")))
            print("\n(Ce message n'est PAS envoyé : copie-le dans ton application de messagerie.)")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
