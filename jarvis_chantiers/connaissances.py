"""« Former mon Jarvis » : une petite base de connaissances 100 % locale (SQLite + recherche plein texte FTS5).

Tu déposes tes documents (PDF, photos, textes, tarifs, devis types). Jarvis les lit sur ton ordinateur, les découpe en passages,
puis répond en CITANT le passage et le document d'origine. S'il ne trouve rien de fiable, il le dit : « je ne sais pas ».
Il n'invente jamais : il n'utilise aucun modèle de langage, seulement tes documents. Aucune clé d'API, rien n'est envoyé.

Tout est rangé dans « <dossier_des_chantiers>/Base Jarvis/ » : base.sqlite + une copie de chaque document (les originaux ne sont jamais touchés).
"""
from __future__ import annotations

import re
import shutil
import sqlite3
import unicodedata
from pathlib import Path

from .dossiers import nom_sur, racine
from .journal import noter

EXTENSIONS_TEXTE = {".txt", ".md", ".csv"}
EXTENSIONS_LUES = EXTENSIONS_TEXTE | {".pdf", ".jpg", ".jpeg", ".png"}
_MOTS_VIDES_BRUTS = (
    "le la les un une des du de d l et ou en au aux a à ce ces cet cette ca ça que qui quoi quel quelle quels quelles est sont etre être "
    "pour par sur sous dans avec sans mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs je tu il elle on nous vous ils elles "
    "me te se y ne pas plus comment combien quand où pourquoi si mais donc or ni car fait faire peux peut veux veut dis dit "
    "as ai avez avons ont avoir"
)


def _normaliser(t: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(ch) != "Mn")


MOTS_VIDES = {_normaliser(m) for m in _MOTS_VIDES_BRUTS.split()}


def dossier_base(reglages: dict) -> Path:
    d = racine(reglages) / "Base Jarvis"
    (d / "documents").mkdir(parents=True, exist_ok=True)
    return d


def _connexion(reglages: dict) -> sqlite3.Connection:
    c = sqlite3.connect(dossier_base(reglages) / "base.sqlite")
    c.execute("CREATE TABLE IF NOT EXISTS documents (id INTEGER PRIMARY KEY, nom TEXT, fichier TEXT, ajoute TEXT DEFAULT CURRENT_TIMESTAMP)")
    c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(texte, doc UNINDEXED, num UNINDEXED, tokenize='unicode61 remove_diacritics 2')")
    return c


def mots_cles(question: str) -> list[str]:
    vus: list[str] = []
    for m in re.findall(r"[a-z0-9]{3,}", _normaliser(question)):
        if m not in MOTS_VIDES and m not in vus:
            vus.append(m)
    return vus


def decouper(texte: str, taille: int = 700) -> list[str]:
    """Découpe en passages de ~700 caractères, en respectant les paragraphes."""
    paragraphes = [p.strip() for p in re.split(r"\n\s*\n", texte) if p.strip()]
    passages: list[str] = []
    courant = ""
    for p in paragraphes:
        while len(p) > taille * 1.5:  # très long paragraphe : on coupe sur une fin de phrase
            coupe = p.rfind(". ", 0, taille)
            coupe = coupe + 1 if coupe > 200 else taille
            passages.append(p[:coupe].strip())
            p = p[coupe:].strip()
        if courant and len(courant) + len(p) > taille:
            passages.append(courant)
            courant = p
        else:
            courant = f"{courant}\n{p}".strip()
    if courant:
        passages.append(courant)
    return [p for p in passages if len(p) > 15]


def _lire(chemin: Path, langue: str) -> str:
    if chemin.suffix.lower() in EXTENSIONS_TEXTE:
        return chemin.read_text(encoding="utf-8", errors="replace")
    from .lecture import lire_document  # chargement différé (lecture PDF / photos)

    return lire_document(chemin, langue)


def ajouter(reglages: dict, chemin: str | Path, texte: str | None = None) -> int:
    """Ajoute un document à la base. Renvoie le nombre de passages retenus. `texte` permet de fournir le texte déjà lu."""
    source = Path(chemin)
    if source.suffix.lower() not in EXTENSIONS_LUES:
        raise ValueError(f"Type de fichier non lu : {source.suffix}. Types acceptés : PDF, JPG, PNG, TXT, MD, CSV.")
    contenu = texte if texte is not None else _lire(source, reglages.get("langue_ocr", "fr"))
    passages = decouper(contenu)
    if not passages:
        raise ValueError("Aucun texte lisible dans ce document.")
    copie = dossier_base(reglages) / "documents" / nom_sur(source.name, 120)
    k = 2
    while copie.exists():
        copie = copie.with_name(f"{copie.stem} ({k}){copie.suffix}")
        k += 1
    shutil.copy2(source, copie)
    with _connexion(reglages) as c:
        doc_id = c.execute("INSERT INTO documents (nom, fichier) VALUES (?, ?)", (source.name, copie.name)).lastrowid
        c.executemany("INSERT INTO passages (texte, doc, num) VALUES (?, ?, ?)", [(p, doc_id, i + 1) for i, p in enumerate(passages)])
    noter(reglages, "connaissance_ajoutee", passages=len(passages))
    return len(passages)


def lister(reglages: dict) -> list[dict]:
    with _connexion(reglages) as c:
        lignes = c.execute(
            "SELECT d.id, d.nom, d.ajoute, (SELECT COUNT(*) FROM passages p WHERE p.doc = d.id) FROM documents d ORDER BY d.id"
        ).fetchall()
    return [{"id": i, "nom": n, "ajoute": a, "passages": k} for i, n, a, k in lignes]


def retirer(reglages: dict, doc_id: int) -> bool:
    """Retire un document de la base de Jarvis (et sa copie). Ton fichier d'origine n'est jamais touché."""
    with _connexion(reglages) as c:
        ligne = c.execute("SELECT fichier FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not ligne:
            return False
        c.execute("DELETE FROM passages WHERE doc = ?", (str(doc_id),))
        c.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    (dossier_base(reglages) / "documents" / ligne[0]).unlink(missing_ok=True)
    noter(reglages, "connaissance_retiree")
    return True


def repondre(reglages: dict, question: str, nombre: int = 2) -> dict:
    """Cherche dans les documents. Renvoie {"sait": bool, "reponse": str, "sources": [{"document", "passage", "extrait"}]}.

    Un passage n'est retenu que s'il contient au moins la moitié des mots importants de la question : sinon Jarvis répond qu'il ne sait pas.
    """
    mots = mots_cles(question)
    if not mots:
        return {"sait": False, "reponse": "Je ne sais pas : pose-moi une question plus précise, avec les mots de tes documents.", "sources": []}
    requete = " OR ".join(f'"{m}"' for m in mots)
    with _connexion(reglages) as c:
        lignes = c.execute(
            "SELECT p.texte, p.num, d.nom FROM passages p JOIN documents d ON d.id = CAST(p.doc AS INTEGER) WHERE passages MATCH ? ORDER BY bm25(passages) LIMIT 12",
            (requete,),
        ).fetchall()
    retenus = []
    for texte, num, nom in lignes:
        propre = _normaliser(texte)
        couverts = sum(1 for m in mots if m in propre)
        if couverts / len(mots) >= 0.5:
            retenus.append((couverts / len(mots), texte, num, nom))
    retenus.sort(key=lambda x: -x[0])
    retenus = retenus[:nombre]
    if not retenus:
        return {"sait": False, "reponse": "Je ne sais pas : je ne trouve rien à ce sujet dans les documents que tu m'as donnés. Ajoute-les dans « Former mon Jarvis ».", "sources": []}
    sources = [{"document": nom, "passage": num, "extrait": texte.strip()} for _, texte, num, nom in retenus]
    corps = "\n\n".join(f"« {s['extrait']} »\n— source : {s['document']}, passage {s['passage']}" for s in sources)
    return {"sait": True, "reponse": "Voilà ce que disent tes documents :\n\n" + corps, "sources": sources}
