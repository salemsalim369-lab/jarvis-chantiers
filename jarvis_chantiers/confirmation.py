"""Validation par l'utilisateur : Jarvis n'envoie, ne supprime et ne partage rien sans un « oui » explicite."""
from __future__ import annotations


def valider(question: str) -> bool:
    """Pose la question et n'accepte que « oui » (ou « o »). Toute autre réponse, y compris vide, vaut « non »."""
    reponse = input(f"{question} (oui/non) : ").strip().lower()
    return reponse in {"oui", "o"}
