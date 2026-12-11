"""Apprendre à Jarvis les données de CE client : « Former mon Jarvis » → « Ajouter mes données à la mémoire de Jarvis ».

Jarvis écrit, dans la base de connaissances locale de ce client, un petit texte par rubrique (entreprise, employés, clients et entreprises, chantiers et devis, comptabilité).
Ensuite il peut répondre à des questions comme « qui travaille sur le chantier Dupont ? » ou « quelle est ma TVA récupérable ? », en citant ces fiches, ou dire qu'il ne sait pas.
À chaque synchronisation, les anciens textes automatiques sont REMPLACÉS (jamais les documents que le client a déposés lui-même, repérés par le préfixe « [Jarvis] »).
Tout reste sur l'ordinateur du client, dans SON profil : aucune donnée d'un autre client n'est lue.
"""
from __future__ import annotations

import datetime as dt
import tempfile
from pathlib import Path

from . import comptabilite, connaissances, contacts, dossiers, employes, materiel

PREFIXE = "[Jarvis] "


def _valeurs(fiche: dict, libelles: dict) -> str:
    lignes = [f"{libelles.get(k, k)} : {v}" for k, v in fiche.get("valeurs", {}).items() if v]
    lignes += [f"{x['libelle']} : {x['valeur']}" for x in fiche.get("extras", {}).values() if x.get("valeur")]
    return " ; ".join(lignes)


def textes(reglages: dict) -> dict[str, str]:
    """Un texte par rubrique (vide si la rubrique n'a encore rien)."""
    sortie: dict[str, str] = {}
    e = contacts.charger_entreprise(reglages)
    sortie["Fiche entreprise"] = _valeurs({"valeurs": e["valeurs"], "extras": e["extras"]}, e["libelles"])

    emp = employes.charger(reglages)
    sortie["Employés"] = "\n\n".join(
        f"Employé : {_valeurs(x, emp['libelles'])}."
        + (f" Chantiers : {', '.join(x['chantiers'])}." if x.get("chantiers") else "")
        + "".join(f" Formation {f['intitule']} obtenue le {f['date_obtention']}" + (f", expire le {f['date_expiration']}" if f.get("date_expiration") else ", sans expiration") + "." for f in x.get("formations", []))
        for x in emp["employes"]
    )
    mat = materiel.charger(reglages)["equipements"]
    sortie["Matériel"] = "\n\n".join(
        f"Matériel {e['type']} {e['designation']} numéro {e['numero']}, acheté le {e['date_achat']}, {materiel.statut(e)['message']}."
        + "".join(f" Contrôle le {c['date']} par {c['controleur']}." for c in e["controles"])
        + "".join(f" {materiel.EVENEMENTS[v['type']]} le {v['date']}." for v in e["evenements"])
        for e in mat
    )

    c = contacts.charger_contacts(reglages)
    sortie["Clients et entreprises"] = "\n\n".join(
        f"{c['types'].get(x['type'], x['type'])} : {_valeurs(x, c['libelles'])}." + (f" Chantiers : {', '.join(x['chantiers'])}." if x.get("chantiers") else "") for x in c["contacts"]
    )

    chantiers = []
    for p in dossiers.lister_chantiers(reglages):
        s = dossiers.lire_suivi(p)
        dv = s["devis"][0] if s.get("devis") else {}
        avant, apres = (s.get("photos_par_rubrique") or {}).get("avant", []), (s.get("photos_par_rubrique") or {}).get("apres", [])
        chantiers.append(
            f"Chantier {p.name} : étape « {s['etape']} », client {dv.get('client') or 'inconnu'}, devis {dv.get('numero') or 'sans numéro'} "
            f"d'un montant de {dv.get('total_ttc') if dv.get('total_ttc') is not None else 'inconnu'} € TTC, adresse {dv.get('chantier_adresse') or 'inconnue'}, "
            f"{len(avant)} photo(s) avant et {len(apres)} photo(s) après."
        )
    sortie["Chantiers et devis"] = "\n\n".join(chantiers)

    mois = dt.date.today().strftime("%Y-%m")
    a_payer = comptabilite.a_payer(reglages)
    compta = [comptabilite.texte_resume(reglages, mois)] if comptabilite.charger(reglages)["ecritures"] else []
    compta += [f"Facture client à payer : {f['client']}, facture {f['numero']}, {f['montant_ttc']} € TTC, échéance {f['echeance']}" + (f", en retard de {f['retard_jours']} jours" if f["retard_jours"] else "") + "." for f in a_payer]
    if compta:
        compta.append(comptabilite.RAPPEL_JUSTIFICATIFS)
    couts = [c for c in comptabilite.cout_vehicules(reglages, mois) if c["total"] > 0]
    compta += [f"Véhicule {c['vehicule']} ce mois-ci : {c['total']} € dont {c['gasoil']} € de gasoil." for c in couts]
    compta += [f"Employé {p['employe']} ce mois-ci : net {p['net']} €, charges {p['charges']} €, total {p['total']} €." for p in comptabilite.cout_employes(reglages, mois)]
    sortie["Comptabilité"] = "\n\n".join(compta)
    return sortie


def synchroniser(reglages: dict) -> dict[str, int]:
    """Remplace les textes automatiques de la mémoire. Renvoie {rubrique: nombre de passages} (0 = rubrique vide, rien ajouté)."""
    for d in connaissances.lister(reglages):
        if d["nom"].startswith(PREFIXE):
            connaissances.retirer(reglages, d["id"])
    resultat: dict[str, int] = {}
    with tempfile.TemporaryDirectory(prefix="jarvis-memoire-") as tmp:
        for rubrique, texte in textes(reglages).items():
            if not texte.strip():
                resultat[rubrique] = 0
                continue
            f = Path(tmp) / f"{PREFIXE}{rubrique}.txt"
            f.write_text(texte, encoding="utf-8")
            resultat[rubrique] = connaissances.ajouter(reglages, f, texte=texte)
    return resultat
