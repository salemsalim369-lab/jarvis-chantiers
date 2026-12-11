"""Commandes dites à Jarvis : il comprend quelques demandes simples et répond tout de suite ; sinon la phrase est traitée comme une question (mémoire de Jarvis).

Exemples : « crée un chantier Dupont rue des Lilas », « quelles formations expirent ? », « quel matériel est à contrôler ? »,
« chute du harnais numéro H12 », « quel est mon solde ? », « quelles factures sont à payer ? », « combien coûtent mes véhicules ce mois-ci ? ».
Une commande ne supprime jamais rien et n'envoie rien : elle crée un dossier vide ou lit des chiffres. Retourne le texte à dire, ou None si ce n'est pas une commande.
"""
from __future__ import annotations

import datetime as dt
import re

from . import comptabilite, dossiers, employes, materiel

RE_CREER = re.compile(r"\b(?:cr[ée]{1,2}|cr[ée]er|crée|ajoute|ajouter|ouvre|nouveau)\s+(?:moi\s+)?(?:un\s+)?(?:nouveau\s+)?chantier\b[\s:,]*(?:(?:nomm[ée]|appel[ée]|pour|chez|à|au|de|du)\s+|d')?(.+)", re.IGNORECASE)
RE_NUMERO = re.compile(r"(?:num[ée]ro|n°|numero)\s*([\w\-]+)", re.IGNORECASE)


def _mois() -> str:
    return dt.date.today().strftime("%Y-%m")


def executer(reglages: dict, phrase: str) -> str | None:
    t = (phrase or "").strip()
    bas = t.lower()
    if not bas:
        return None

    m = RE_CREER.search(t)
    if m:
        nom = m.group(1).strip(" .,!?;:")
        if not nom:
            return "Dis-moi le nom du chantier, par exemple : crée un chantier Dupont rue des Lilas."
        dossier = dossiers.creer_chantier(reglages, nom, client="")
        return f"C'est fait : le chantier {dossiers.infos(dossier)['nom']} est créé. Tu peux ajouter l'adresse, le client et les dates dans l'onglet Chantiers."

    if re.search(r"\b(chute|choc|tomb[ée])", bas):
        n = RE_NUMERO.search(t)
        if n:
            try:
                ev = materiel.declarer_evenement(reglages, n.group(1), "chute" if "chute" in bas or "tomb" in bas else "choc")
            except KeyError:
                return f"Je ne trouve pas d'équipement numéro {n.group(1)}. Vérifie le numéro dans l'onglet Matériel."
            e = materiel.trouver(materiel.charger(reglages), n.group(1))
            return f"Noté : {materiel.EVENEMENTS[ev['type']]} sur {e['designation'] or e['type']} numéro {e['numero']}. Retire-le du service jusqu'à un contrôle par une personne compétente."
        return "Dis-moi le numéro de l'équipement, par exemple : chute du harnais numéro H12."

    if re.search(r"formation|certificat|habilitation", bas) and re.search(r"expir|échéance|echeance|renouvel|bient[ôo]t|à jour|a jour", bas):
        return employes.texte_alertes_formations(reglages)

    if re.search(r"mat[ée]riel|corde|harnais|longe|antichute|casque|[ée]quipement", bas) and re.search(r"contr[ôo]l|v[ée]rif|échéance|echeance|à faire|a faire|bient[ôo]t", bas):
        return materiel.texte_alertes(reglages)

    if re.search(r"(co[uû]t|combien|d[ée]pens).*(v[ée]hicule|camion|camionnette|voiture|gasoil|diesel|carburant)", bas):
        liste = comptabilite.cout_vehicules(reglages, _mois())
        liste = [l for l in liste if l["total"] > 0]
        if not liste:
            return "Je n'ai aucune dépense de véhicule ce mois-ci."
        return "Ce mois-ci : " + " ; ".join(f"{l['vehicule']} {l['total']:g} euros dont {l['gasoil']:g} de gasoil" for l in liste) + "."

    if re.search(r"factures?.*(payer|impay|attente|retard)", bas):
        liste = comptabilite.a_payer(reglages)
        if not liste:
            return "Aucune facture client n'est en attente de paiement."
        return "Factures à payer : " + " ; ".join(f"{f['client']} {f['montant_ttc']:g} euros" + (f", en retard de {f['retard_jours']} jours" if f["retard_jours"] else "") for f in liste) + "."

    if re.search(r"\bsolde\b", bas):
        return f"Ton solde total est de {comptabilite.solde_total(reglages):g} euros. {comptabilite.texte_resume(reglages, _mois())}"

    return None
