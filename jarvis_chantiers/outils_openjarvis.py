"""Branche les fonctions de Jarvis Chantiers dans OpenJarvis (https://github.com/open-jarvis/OpenJarvis, licence Apache 2.0).

Importer ce module enregistre six outils dans le registre d'OpenJarvis ; un agent OpenJarvis peut alors les appeler :

    chantiers_lire_devis        lit un devis (PDF ou photo) et renvoie les champs trouvés (lecture seule)
    chantiers_liste             liste les chantiers et leur étape
    chantiers_comparer_prix     compare les prix des devis enregistrés
    chantiers_creer_dossier     crée le dossier d'un chantier          (demande ta confirmation)
    chantiers_avancer           passe un chantier à l'étape suivante    (demande ta confirmation)
    chantiers_envoyer_drive     copie un dossier dans ton Drive         (demande ta confirmation)

Confidentialité : les outils ne renvoient à l'agent que les champs extraits (jamais le texte complet d'un devis ni un mail). Pour que RIEN ne quitte
ton ordinateur, configure OpenJarvis avec un moteur de modèle LOCAL (par exemple Ollama) : avec un moteur en ligne, ce que l'agent reçoit
serait envoyé au fournisseur de ce moteur. Les outils qui modifient quelque chose (création, étape, Drive) déclarent « requires_confirmation ».
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from . import dossiers, marche
from .extraction import extraire_devis
from .reglages import charger_reglages


def _resultat(nom: str, contenu: Any, succes: bool = True) -> ToolResult:
    texte = contenu if isinstance(contenu, str) else json.dumps(contenu, ensure_ascii=False, indent=2)
    return ToolResult(tool_name=nom, content=texte, success=succes)


def _chantier(reglages: dict, motif: str) -> Path:
    trouves = [p for p in dossiers.lister_chantiers(reglages) if motif.lower() in p.name.lower()]
    if len(trouves) != 1:
        raise ValueError(f"{len(trouves)} chantier(s) correspondent à « {motif} » : précise le nom.")
    return trouves[0]


@ToolRegistry.register("chantiers_lire_devis")
class LireDevis(BaseTool):
    tool_id = "chantiers_lire_devis"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="chantiers_lire_devis",
            description="Lit un devis (PDF ou photo) EN LOCAL et renvoie client, adresse du chantier, coordonnées, montants et dates trouvés.",
            parameters={"type": "object", "properties": {"fichier": {"type": "string", "description": "Chemin du devis sur l'ordinateur"}}, "required": ["fichier"]},
            category="chantiers",
        )

    def execute(self, **params: Any) -> ToolResult:
        from .lecture import lire_document

        try:
            reglages = charger_reglages()
            devis = extraire_devis(lire_document(params["fichier"], reglages["langue_ocr"]))
            return _resultat(self.tool_id, devis.en_dictionnaire())
        except Exception as e:  # message clair, sans contenu du document
            return _resultat(self.tool_id, f"Lecture impossible : {type(e).__name__}", False)


@ToolRegistry.register("chantiers_liste")
class ListeChantiers(BaseTool):
    tool_id = "chantiers_liste"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="chantiers_liste", description="Liste les chantiers et leur étape de suivi.", parameters={"type": "object", "properties": {}}, category="chantiers")

    def execute(self, **params: Any) -> ToolResult:
        reglages = charger_reglages()
        return _resultat(self.tool_id, [dossiers.resume(p) for p in dossiers.lister_chantiers(reglages)] or "Aucun chantier.")


@ToolRegistry.register("chantiers_comparer_prix")
class ComparerPrix(BaseTool):
    tool_id = "chantiers_comparer_prix"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="chantiers_comparer_prix", description="Compare les prix TTC des devis enregistrés (minimum, médiane, maximum). À utiliser pour des travaux identiques.", parameters={"type": "object", "properties": {}}, category="chantiers")

    def execute(self, **params: Any) -> ToolResult:
        reglages = charger_reglages()
        try:
            return _resultat(self.tool_id, marche.texte_comparaison(marche.comparer(marche.collecter(dossiers.lister_chantiers(reglages)))))
        except ValueError as e:
            return _resultat(self.tool_id, str(e), False)


@ToolRegistry.register("chantiers_creer_dossier")
class CreerDossier(BaseTool):
    tool_id = "chantiers_creer_dossier"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="chantiers_creer_dossier",
            description="Crée le dossier d'un chantier à partir d'un devis (PDF ou photo). Demande la confirmation de l'utilisateur.",
            parameters={"type": "object", "properties": {"fichier": {"type": "string"}, "titre": {"type": "string"}}, "required": ["fichier"]},
            category="chantiers",
            requires_confirmation=True,
        )

    def execute(self, **params: Any) -> ToolResult:
        from .lecture import lire_document

        try:
            reglages = charger_reglages()
            devis = extraire_devis(lire_document(params["fichier"], reglages["langue_ocr"]))
            dossier = dossiers.creer_dossier(reglages, devis, params["fichier"], params.get("titre"))
            return _resultat(self.tool_id, f"Dossier créé : {dossier.name}")
        except Exception as e:
            return _resultat(self.tool_id, f"Création impossible : {type(e).__name__}", False)


@ToolRegistry.register("chantiers_avancer")
class AvancerChantier(BaseTool):
    tool_id = "chantiers_avancer"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="chantiers_avancer",
            description="Passe un chantier à l'étape suivante de son suivi. Demande la confirmation de l'utilisateur.",
            parameters={"type": "object", "properties": {"chantier": {"type": "string"}}, "required": ["chantier"]},
            category="chantiers",
            requires_confirmation=True,
        )

    def execute(self, **params: Any) -> ToolResult:
        try:
            reglages = charger_reglages()
            return _resultat(self.tool_id, f"Nouvelle étape : {dossiers.avancer(reglages, _chantier(reglages, params['chantier']))}")
        except ValueError as e:
            return _resultat(self.tool_id, str(e), False)


@ToolRegistry.register("chantiers_envoyer_drive")
class EnvoyerDrive(BaseTool):
    tool_id = "chantiers_envoyer_drive"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="chantiers_envoyer_drive",
            description="Copie le dossier d'un chantier dans le Google Drive de l'utilisateur (un seul dossier dédié). Demande la confirmation de l'utilisateur.",
            parameters={"type": "object", "properties": {"chantier": {"type": "string"}}, "required": ["chantier"]},
            category="chantiers",
            requires_confirmation=True,
        )

    def execute(self, **params: Any) -> ToolResult:
        from . import drive

        try:
            reglages = charger_reglages()
            n = drive.envoyer_dossier(reglages, _chantier(reglages, params["chantier"]))
            return _resultat(self.tool_id, f"{n} fichier(s) copié(s) dans le Drive.")
        except Exception as e:
            return _resultat(self.tool_id, f"Envoi impossible : {type(e).__name__}", False)
