"""Modèles de devis prêts à l'emploi pour le bâtiment et les travaux sur cordes (accès difficile).

Un modèle donne les lignes habituelles (désignation, unité, quantité de départ, TVA) et des conditions types. Les PRIX sont laissés à zéro : tu les mets toi-même
selon ton marché, Jarvis te le rappelle avant de créer le PDF. Le taux de TVA proposé (10 % ou 20 %) est indicatif : il dépend du chantier (logement de plus de 2 ans,
local professionnel, sous-traitance avec autoliquidation…). Fais-le valider par ton comptable.
"""
from __future__ import annotations

CONDITIONS_STANDARD = (
    "Acompte à la commande : à définir. Solde à la fin des travaux. Délai de réalisation : à définir selon la météo et l'accès au chantier.\n"
    "Travaux réalisés en hauteur par accès sur cordes par du personnel formé, avec plan de prévention et matériel contrôlé. "
    "Le client assure l'accès aux points d'ancrage et à l'eau/électricité si nécessaire. Assurance responsabilité civile professionnelle et décennale : numéros à indiquer."
)

CONDITIONS_BATIMENT = (
    "Acompte à la commande : à définir. Solde à la réception des travaux. Délai de réalisation : à définir. "
    "Devis valable 30 jours. Assurance responsabilité civile professionnelle et décennale : numéros à indiquer."
)

MODELES: dict[str, dict] = {
    "nettoyage_facade_cordes": {
        "nom": "Nettoyage / lavage de façade sur cordes",
        "categorie": "Travaux sur cordes",
        "lignes": [
            ("Installation du chantier, balisage et mise en sécurité (forfait)", 1, 20.0),
            ("Nettoyage de façade par accès sur cordes (m²)", 100, 20.0),
            ("Traitement anti-mousse / hydrofuge (m²)", 100, 20.0),
            ("Évacuation des déchets et repli du chantier (forfait)", 1, 20.0),
        ],
        "conditions": CONDITIONS_STANDARD,
    },
    "inspection_cordes": {
        "nom": "Inspection d'ouvrage ou de façade sur cordes",
        "categorie": "Travaux sur cordes",
        "lignes": [
            ("Inspection visuelle et photographique par accès sur cordes (jour / équipe)", 1, 20.0),
            ("Rapport d'inspection avec photos et recommandations (forfait)", 1, 20.0),
        ],
        "conditions": CONDITIONS_STANDARD,
    },
    "purge_securisation": {
        "nom": "Purge et mise en sécurité (éléments instables)",
        "categorie": "Travaux sur cordes",
        "lignes": [
            ("Installation et mise en sécurité du chantier (forfait)", 1, 20.0),
            ("Purge des éléments instables en façade ou en toiture (heure / personne)", 8, 20.0),
            ("Évacuation des gravats (forfait)", 1, 20.0),
        ],
        "conditions": CONDITIONS_STANDARD,
    },
    "zinguerie_gouttieres": {
        "nom": "Gouttières et zinguerie en hauteur",
        "categorie": "Travaux sur cordes",
        "lignes": [
            ("Dépose des gouttières ou éléments de zinguerie existants (ml)", 20, 10.0),
            ("Fourniture et pose de gouttières / descentes (ml)", 20, 10.0),
            ("Réparation d'étanchéité et joints (forfait)", 1, 10.0),
            ("Évacuation et nettoyage (forfait)", 1, 10.0),
        ],
        "conditions": CONDITIONS_STANDARD,
    },
    "filets_bardage": {
        "nom": "Pose de filets, bardage ou panneaux en hauteur",
        "categorie": "Travaux sur cordes",
        "lignes": [
            ("Installation du chantier et sécurité (forfait)", 1, 20.0),
            ("Pose de filets de protection (m²)", 50, 20.0),
            ("Pose de bardage ou panneaux (m²)", 50, 20.0),
            ("Fournitures et visserie (forfait)", 1, 20.0),
        ],
        "conditions": CONDITIONS_STANDARD,
    },
    "etancheite_toiture": {
        "nom": "Étanchéité / réparation de toiture",
        "categorie": "Bâtiment",
        "lignes": [
            ("Dépose de l'étanchéité ou des éléments abîmés (m²)", 30, 10.0),
            ("Fourniture et pose d'étanchéité (m²)", 30, 10.0),
            ("Relevés, solins et finitions (ml)", 20, 10.0),
            ("Évacuation des déchets (forfait)", 1, 10.0),
        ],
        "conditions": CONDITIONS_BATIMENT,
    },
    "ravalement_facade": {
        "nom": "Ravalement de façade",
        "categorie": "Bâtiment",
        "lignes": [
            ("Protection et installation du chantier (forfait)", 1, 10.0),
            ("Nettoyage haute pression de la façade (m²)", 100, 10.0),
            ("Rebouchage des fissures et reprise d'enduit (m²)", 100, 10.0),
            ("Application de peinture ou d'enduit de finition (m²)", 100, 10.0),
        ],
        "conditions": CONDITIONS_BATIMENT,
    },
    "peinture_interieure": {
        "nom": "Peinture intérieure",
        "categorie": "Bâtiment",
        "lignes": [
            ("Protection des sols et mobilier (forfait)", 1, 10.0),
            ("Préparation des supports : lessivage, rebouchage, ponçage (m²)", 80, 10.0),
            ("Application de peinture, 2 couches (m²)", 80, 10.0),
        ],
        "conditions": CONDITIONS_BATIMENT,
    },
    "petite_maconnerie": {
        "nom": "Petite maçonnerie / réparation",
        "categorie": "Bâtiment",
        "lignes": [
            ("Démolition ou dépose ponctuelle (heure)", 8, 10.0),
            ("Fourniture et pose de matériaux (forfait)", 1, 10.0),
            ("Main-d'œuvre maçonnerie (heure)", 16, 10.0),
            ("Évacuation des gravats (forfait)", 1, 10.0),
        ],
        "conditions": CONDITIONS_BATIMENT,
    },
    "libre": {
        "nom": "Devis vide (je remplis tout moi-même)",
        "categorie": "Autre",
        "lignes": [("", 1, 20.0)],
        "conditions": "",
    },
}


def lister() -> list[dict]:
    return [{"id": k, "nom": v["nom"], "categorie": v["categorie"]} for k, v in MODELES.items()]


def lignes_du_modele(modele_id: str) -> list[dict]:
    m = MODELES[modele_id]
    return [{"designation": d, "quantite": float(q), "prix": 0.0, "tva": float(t)} for d, q, t in m["lignes"]]
