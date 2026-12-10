"""Étude de marché simple : compare les prix des devis (totaux HT ou TTC) entre eux.

Elle compare seulement les montants que tu as toi-même enregistrés dans tes dossiers : minimum, médiane, moyenne, maximum,
écart de chaque devis à la médiane et devis le moins cher. Ce n'est ni une estimation de prix du marché ni un conseil :
deux devis ne sont comparables que s'ils portent sur les mêmes travaux (vérifie toujours le détail des prestations).
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from pathlib import Path

from .dossiers import lire_suivi


@dataclass
class LigneMarche:
    chantier: str
    montant: float
    ecart_mediane_pct: float


def collecter(dossiers: list[Path], champ: str = "total_ttc") -> list[tuple[str, float]]:
    """Montants disponibles (un par devis) dans les dossiers donnés."""
    trouves: list[tuple[str, float]] = []
    for d in dossiers:
        for devis in lire_suivi(d).get("devis", []):
            valeur = devis.get(champ)
            if isinstance(valeur, (int, float)):
                trouves.append((d.name, float(valeur)))
    return trouves


def comparer(montants: list[tuple[str, float]]) -> dict:
    """Statistiques et classement. Il faut au moins 2 devis pour comparer."""
    if len(montants) < 2:
        raise ValueError("Il faut au moins 2 devis avec un montant pour comparer.")
    valeurs = [v for _, v in montants]
    med = statistics.median(valeurs)
    lignes = [LigneMarche(nom, v, round((v - med) / med * 100, 1) if med else 0.0) for nom, v in sorted(montants, key=lambda x: x[1])]
    return {
        "nombre": len(valeurs),
        "minimum": min(valeurs),
        "mediane": med,
        "moyenne": round(statistics.mean(valeurs), 2),
        "maximum": max(valeurs),
        "ecart_min_max_pct": round((max(valeurs) - min(valeurs)) / min(valeurs) * 100, 1) if min(valeurs) else 0.0,
        "classement": lignes,
        "moins_cher": lignes[0].chantier,
    }


def texte_comparaison(resultat: dict) -> str:
    sortie = [
        f"{resultat['nombre']} devis comparés · min {resultat['minimum']:.2f} € · médiane {resultat['mediane']:.2f} € · moyenne {resultat['moyenne']:.2f} € · max {resultat['maximum']:.2f} €",
        f"Écart entre le moins cher et le plus cher : {resultat['ecart_min_max_pct']} %",
    ]
    for i, l in enumerate(resultat["classement"], 1):
        signe = "+" if l.ecart_mediane_pct > 0 else ""
        sortie.append(f"{i}. {l.montant:.2f} € ({signe}{l.ecart_mediane_pct} % par rapport à la médiane) · {l.chantier}")
    sortie.append("Rappel : compare seulement des devis portant sur les mêmes travaux.")
    return "\n".join(sortie)
