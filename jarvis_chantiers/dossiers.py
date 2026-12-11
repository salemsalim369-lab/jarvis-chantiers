"""Un dossier par chantier, avec son suivi du début à la fin et ses photos de fin de chantier.

Tout est rangé sur ton ordinateur, dans le dossier choisi dans reglages.yaml (« dossier_des_chantiers ») :

    Mes chantiers/
      2026-03-12 Dupont - Rénovation toiture/
        suivi.json                 (étape, historique, informations du devis)
        devis/                     (le devis d'origine)
        photos avant/
        photos après/
        factures/

Les noms des sous-dossiers et les étapes viennent du fichier de réglages. Rien n'est supprimé par ce module.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
from pathlib import Path

from .extraction import Devis
from .journal import noter

# Les quatre premiers dossiers de la liste « sous_dossiers » (reglages.yaml) ont un rôle ; les suivants sont libres.
# Tu peux les renommer : le rôle suit la position, pas le nom.
ROLES = {"devis": 0, "avant": 1, "apres": 2, "factures": 3}
NOMS_PAR_DEFAUT = ["devis", "photos avant", "photos après", "factures"]

INTERDITS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def nom_sur(texte: str, longueur: int = 60) -> str:
    """Nom de dossier valable sous Windows (sans caractères interdits)."""
    propre = INTERDITS.sub(" ", texte).strip(" .")
    return re.sub(r"\s+", " ", propre)[:longueur].strip() or "chantier"


def nom_role(reglages: dict, role: str) -> str:
    """Nom (sûr) du sous-dossier qui a ce rôle : devis, avant, apres ou factures."""
    liste = list(reglages.get("sous_dossiers") or [])
    i = ROLES[role]
    return nom_sur(liste[i] if i < len(liste) else NOMS_PAR_DEFAUT[i])


def racine(reglages: dict) -> Path:
    r = Path(reglages["dossier_des_chantiers"])
    r.mkdir(parents=True, exist_ok=True)
    return r


def creer_dossier(reglages: dict, devis: Devis, fichier_devis: str | Path | None = None, titre: str | None = None) -> Path:
    """Crée le dossier du chantier à partir d'un devis (déjà relu et corrigé par l'utilisateur)."""
    aujourd_hui = dt.date.today().isoformat()
    base = f"{devis.date_devis or aujourd_hui} {devis.client or 'Client'}"
    if titre:
        base += f" - {titre}"
    dossier = racine(reglages) / nom_sur(base)
    n = 2
    while dossier.exists():  # jamais d'écrasement : on ajoute un numéro
        dossier = racine(reglages) / nom_sur(f"{base} ({n})")
        n += 1
    dossier.mkdir(parents=True)
    for sous in list(reglages["sous_dossiers"]) + [nom_role(reglages, r) for r in ROLES]:
        (dossier / nom_sur(sous)).mkdir(exist_ok=True)
    etapes = reglages["etapes_du_suivi"]
    suivi = {
        "etape": etapes[0],
        "historique": [{"etape": etapes[0], "date": aujourd_hui}],
        "devis": [devis.en_dictionnaire()],
        "photos": [],
    }
    if fichier_devis:
        source = Path(fichier_devis)
        shutil.copy2(source, dossier / nom_role(reglages, "devis") / source.name)
    ecrire_suivi(dossier, suivi)
    noter(reglages, "dossier_cree", etape=etapes[0])
    return dossier


def lire_suivi(dossier: Path) -> dict:
    return json.loads((dossier / "suivi.json").read_text(encoding="utf-8"))


def ecrire_suivi(dossier: Path, suivi: dict) -> None:
    (dossier / "suivi.json").write_text(json.dumps(suivi, ensure_ascii=False, indent=2), encoding="utf-8")


def lister_chantiers(reglages: dict) -> list[Path]:
    return sorted(p for p in racine(reglages).iterdir() if p.is_dir() and (p / "suivi.json").exists())


def avancer(reglages: dict, dossier: Path, etape: str | None = None) -> str:
    """Passe le chantier à l'étape suivante (ou à l'étape donnée, qui doit exister dans les réglages)."""
    etapes = reglages["etapes_du_suivi"]
    suivi = lire_suivi(dossier)
    if etape is None:
        i = etapes.index(suivi["etape"]) if suivi["etape"] in etapes else -1
        if i + 1 >= len(etapes):
            raise ValueError("Ce chantier est déjà à la dernière étape.")
        etape = etapes[i + 1]
    elif etape not in etapes:
        raise ValueError(f"Étape inconnue. Étapes possibles : {', '.join(etapes)}")
    suivi["etape"] = etape
    suivi["historique"].append({"etape": etape, "date": dt.date.today().isoformat()})
    ecrire_suivi(dossier, suivi)
    noter(reglages, "etape_changee", etape=etape)
    return etape


def ajouter_photos(reglages: dict, dossier: Path, photos: list[str | Path], rubrique: str = "apres") -> int:
    """Copie des photos « avant » ou « après » dans le dossier (les originaux ne sont ni déplacés ni supprimés)."""
    if rubrique not in ("avant", "apres"):
        raise ValueError("La rubrique est « avant » ou « apres ».")
    cible = dossier / nom_role(reglages, rubrique)
    cible.mkdir(exist_ok=True)
    suivi = lire_suivi(dossier)
    ajoutees = 0
    for p in photos:
        source = Path(p)
        if not source.is_file():
            continue
        destination = cible / source.name
        k = 2
        while destination.exists():
            destination = cible / f"{source.stem} ({k}){source.suffix}"
            k += 1
        shutil.copy2(source, destination)
        suivi["photos"].append(destination.name)
        suivi.setdefault("photos_par_rubrique", {}).setdefault(rubrique, []).append(destination.name)
        ajoutees += 1
    ecrire_suivi(dossier, suivi)
    noter(reglages, "photos_ajoutees", nombre=ajoutees, rubrique=rubrique)
    return ajoutees


def resume(dossier: Path) -> str:
    """Une ligne lisible pour afficher le chantier à l'écran (jamais écrite dans le journal)."""
    s = lire_suivi(dossier)
    d = s["devis"][0] if s["devis"] else {}
    ttc = d.get("total_ttc")
    return f"{dossier.name} · étape : {s['etape']} · TTC : {ttc if ttc is not None else '?'} € · photos : {len(s['photos'])}"


def renommer_sous_dossier(reglages: dict, ancien: str, nouveau: str) -> int:
    """Renomme un sous-dossier dans TOUS les chantiers (renommer ne supprime rien). Renvoie le nombre de chantiers modifiés."""
    ancien_nom, nouveau_nom = nom_sur(ancien), nom_sur(nouveau)
    modifies = 0
    for chantier in lister_chantiers(reglages):
        source, cible = chantier / ancien_nom, chantier / nouveau_nom
        if source.is_dir() and not cible.exists() and ancien_nom != nouveau_nom:
            source.rename(cible)
            modifies += 1
    noter(reglages, "sous_dossier_renomme", chantiers=modifies)
    return modifies


def ajouter_sous_dossier(reglages: dict, nom: str) -> int:
    """Crée un sous-dossier vide dans tous les chantiers existants. Renvoie le nombre de chantiers où il a été créé."""
    crees = 0
    for chantier in lister_chantiers(reglages):
        cible = chantier / nom_sur(nom)
        if not cible.exists():
            cible.mkdir()
            crees += 1
    noter(reglages, "sous_dossier_ajoute", chantiers=crees)
    return crees


def ajouter_fichier(reglages: dict, dossier: Path, sous_dossier: str, source: str | Path) -> Path:
    """Copie un fichier (par exemple une facture) dans un sous-dossier du chantier, sans jamais écraser un fichier existant."""
    cible_dossier = dossier / nom_sur(sous_dossier)
    cible_dossier.mkdir(exist_ok=True)
    source = Path(source)
    destination = cible_dossier / source.name
    k = 2
    while destination.exists():
        destination = cible_dossier / f"{source.stem} ({k}){source.suffix}"
        k += 1
    shutil.copy2(source, destination)
    noter(reglages, "fichier_range", octets=destination.stat().st_size)
    return destination


def creer_chantier(reglages: dict, nom: str, adresse: str = "", client: str = "", date_debut: str = "", date_fin: str = "") -> Path:
    """Crée un chantier vide (« Ajouter un chantier ») : nom, adresse, client, dates. Les devis, photos, documents et factures s'y ajoutent ensuite.
    Ne remplace jamais un dossier existant (un numéro est ajouté)."""
    nom = (nom or "").strip()
    if not nom:
        raise ValueError("Le nom du chantier est vide.")
    for d in (date_debut, date_fin):
        if d:
            dt.date.fromisoformat(d)  # AAAA-MM-JJ, sinon erreur claire
    base = nom_sur(f"{date_debut or dt.date.today().isoformat()} {nom}")
    dossier = racine(reglages) / base
    n = 2
    while dossier.exists():
        dossier = racine(reglages) / nom_sur(f"{base} ({n})")
        n += 1
    dossier.mkdir(parents=True)
    for sous in list(reglages["sous_dossiers"]) + [nom_role(reglages, r) for r in ROLES] + ["documents"]:
        (dossier / nom_sur(sous)).mkdir(exist_ok=True)
    etapes = reglages["etapes_du_suivi"]
    ecrire_suivi(
        dossier,
        {
            "etape": etapes[0],
            "historique": [{"etape": etapes[0], "date": dt.date.today().isoformat()}],
            "devis": [],
            "photos": [],
            "infos": {"nom": nom, "adresse": adresse.strip(), "client": client.strip(), "date_debut": date_debut, "date_fin": date_fin},
        },
    )
    noter(reglages, "chantier_cree", etape=etapes[0])
    return dossier


def trouver_chantier(reglages: dict, texte: str) -> Path | None:
    """Retrouve un chantier par une partie de son nom."""
    t = re.sub(r"\s+", " ", (texte or "").lower()).strip()
    if not t:
        return None
    for p in lister_chantiers(reglages):
        if t in p.name.lower():
            return p
    return None


def infos(dossier: Path) -> dict:
    """Nom, adresse, client et dates du chantier, que le chantier vienne d'un devis lu ou ait été créé à la main."""
    s = lire_suivi(dossier)
    i = dict(s.get("infos") or {})
    d = (s.get("devis") or [{}])[0]
    return {
        "nom": i.get("nom") or dossier.name,
        "adresse": i.get("adresse") or d.get("chantier_adresse") or "",
        "client": i.get("client") or d.get("client") or "",
        "date_debut": i.get("date_debut") or d.get("date_debut_travaux") or "",
        "date_fin": i.get("date_fin") or "",
    }


def modifier_infos(reglages: dict, dossier: Path, **valeurs: str) -> dict:
    s = lire_suivi(dossier)
    i = s.setdefault("infos", {})
    for cle in ("nom", "adresse", "client", "date_debut", "date_fin"):
        if valeurs.get(cle) is not None:
            if cle.startswith("date") and valeurs[cle]:
                dt.date.fromisoformat(valeurs[cle])
            i[cle] = valeurs[cle].strip()
    ecrire_suivi(dossier, s)
    return infos(dossier)


def fichiers_du_chantier(reglages: dict, dossier: Path) -> dict[str, list[Path]]:
    """Tous les fichiers du chantier, par sous-dossier (devis, photos avant, photos après, factures, documents…). Lecture seule."""
    return {sous.name: sorted(f for f in sous.iterdir() if f.is_file()) for sous in sorted(p for p in dossier.iterdir() if p.is_dir())}
