"""Zones de l'interface pour Khaled : chantiers (ajouter, devis, photos, documents, factures, ouvriers), devis sur modèles, matériel, employés et formations,
véhicules et paies, références, logo, alertes. Les petits outils communs (confirmation, saisie, dépôt de fichier) viennent de interface.py (importé au dernier moment)."""
from __future__ import annotations

import base64
import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

from nicegui import run, ui

from . import comptabilite, contacts, devis_prepare, devis_store, dossiers, employes, materiel, modeles_devis, references, synchro_memoire

EXT_IMAGES = ".jpg,.jpeg,.png"
EXT_LOGO = ".png,.jpg,.jpeg"
EXT_DOCS = ".pdf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx,.txt"


def _i():
    from . import interface

    return interface


# ───────────────────────────── Petits outils ─────────────────────────────
def ouvrir_fichier(chemin: Path, local: bool) -> None:
    if local and hasattr(os, "startfile"):
        os.startfile(str(chemin))  # type: ignore[attr-defined]
    else:
        ui.download(chemin)


def partager_whatsapp(reglages: dict, chemin: Path | None, texte: str, local: bool, telephone: str = "") -> None:
    """Ouvre WhatsApp avec le message prêt ; sur cet ordinateur, l'Explorateur s'ouvre aussi sur le fichier pour que tu le joignes. Jarvis n'envoie rien."""
    if local and chemin and sys.platform == "win32":
        try:
            subprocess.Popen(["explorer", "/select,", str(chemin)])
        except OSError:
            pass
    ui.navigate.to(devis_prepare.lien_whatsapp_texte(reglages, texte, telephone), new_tab=True)
    ui.notify("WhatsApp s'ouvre avec le message. Joins le fichier toi-même, puis appuie sur « envoyer ».", type="info")


def ligne_fichier(reglages: dict, f: Path, local: bool, rafraichir=None) -> None:
    with ui.row().classes("items-center w-full no-wrap gap-1"):
        ui.label(f.name).classes("grow text-sm break-all")
        ui.button(icon="open_in_new", on_click=lambda f=f: ouvrir_fichier(f, local)).props("flat round dense").tooltip("Ouvrir")
        ui.button("Partager", icon="share", on_click=lambda f=f: partager_whatsapp(reglages, f, f"Bonjour, voici le document : {f.name}", local)).props("flat dense no-caps color=positive").tooltip("Partager par WhatsApp")


def bouton_logo(reglages: dict, rafraichir) -> None:
    """Bouton « Ajouter mon logo » : il apparaît sur les devis et les fiches de matériel (PDF)."""
    logo = contacts.logo_entreprise(reglages)
    with ui.row().classes("items-center gap-3 w-full"):
        if logo:
            mime = "image/png" if logo.suffix.lower() == ".png" else "image/jpeg"
            ui.image(f"data:{mime};base64,{base64.b64encode(logo.read_bytes()).decode()}").classes("w-24").style("max-height:60px;object-fit:contain")

        async def recu(e):
            chemin = await _i()._recevoir(e, "jarvis-logo-")
            try:
                contacts.definir_logo(reglages, chemin)
            except ValueError as erreur:
                ui.notify(str(erreur), type="warning")
                return
            ui.notify("Logo ajouté : il sera sur tes devis et tes fiches.", type="positive")
            rafraichir()

        ui.upload(label="Changer mon logo" if logo else "Ajouter mon logo", auto_upload=True, on_upload=recu, max_file_size=8_000_000).props(f'accept="{EXT_LOGO}" flat bordered').classes("grow").tooltip("Image PNG ou JPG, elle apparaît en haut des devis et des fiches PDF")


# ───────────────────────────── Alertes (accueil) ─────────────────────────────
def textes_alertes(reglages: dict) -> list[str]:
    morceaux = []
    if employes.formations_a_echeance(reglages):
        morceaux.append(employes.texte_alertes_formations(reglages))
    if materiel.alertes(reglages):
        morceaux.append(materiel.texte_alertes(reglages))
    return morceaux


def bandeau_alertes(reglages: dict, local: bool) -> None:
    """Rappels bien visibles : formations qui arrivent à échéance, matériel à contrôler ou à retirer."""
    formations = employes.formations_a_echeance(reglages)
    alertes = materiel.alertes(reglages)
    if not formations and not alertes:
        return
    with ui.card().classes("w-full").style("border-left:6px solid #ea580c;background:#fff7ed"):
        ui.label("À faire").classes("font-bold text-orange-900")
        for x in formations:
            txt = f"Formation « {x['intitule']} » de {x['employe']} : " + (f"expirée depuis {-x['jours_restants']} jours" if x["expiree"] else f"expire dans {x['jours_restants']} jours ({x['date_expiration']})")
            ui.label("🎓 " + txt).classes("text-sm")
        for a in alertes:
            ui.label(f"🧗 {a['nom']}{' n° ' + a['numero'] if a['numero'] else ''} : {a['message']}").classes("text-sm" + (" font-bold text-red-700" if a["etat"] in ("retirer", "retard") else ""))
        ui.button("Lire à voix haute", icon="volume_up", on_click=lambda: _i()._dire(" ".join(textes_alertes(reglages)), local)).props("flat dense no-caps")


# ───────────────────────────── Chantiers ─────────────────────────────
def zone_chantiers(reglages: dict, rafraichir, local: bool) -> None:
    i = _i()
    ui.separator().classes("my-4")
    ui.label("Mes chantiers").classes("text-lg font-bold")

    async def ajouter():
        with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
            ui.label("Ajouter un chantier").classes("text-lg font-bold")
            nom = ui.input("Nom du chantier (ex. Façade école)").classes("w-full").props("autofocus")
            adresse = ui.input("Adresse du chantier").classes("w-full")
            client = ui.input("Client").classes("w-full")
            debut = ui.input("Date de début (AAAA-MM-JJ)", value=dt.date.today().isoformat()).classes("w-full")
            fin = ui.input("Date de fin prévue (AAAA-MM-JJ)").classes("w-full")
            with ui.row().classes("justify-end w-full"):
                ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                ui.button("Créer le chantier", on_click=lambda: fenetre.submit((nom.value, adresse.value, client.value, debut.value, fin.value))).props("color=primary no-caps").mark("creer-chantier")
        res = await fenetre
        if not res:
            return
        try:
            dossiers.creer_chantier(reglages, res[0], res[1] or "", res[2] or "", (res[3] or "").strip(), (res[4] or "").strip())
        except ValueError as erreur:
            ui.notify(f"Vérifie le chantier : {erreur}", type="warning")
            return
        ui.notify("Chantier créé.", type="positive")
        rafraichir()

    ui.button("Ajouter un chantier", icon="add_circle", on_click=ajouter).props("color=primary no-caps size=lg").classes("w-full").mark("ajouter-chantier")
    liste = dossiers.lister_chantiers(reglages)
    if not liste:
        ui.label("Aucun chantier pour le moment. Ajoute-en un, ou lis un devis reçu ci-dessus.").classes("text-gray-600")
        return
    for chantier in liste:
        _carte_chantier(reglages, chantier, rafraichir, local)


def _carte_chantier(reglages: dict, chantier: Path, rafraichir, local: bool) -> None:
    i = _i()
    etapes = reglages["etapes_du_suivi"]
    info0 = dossiers.infos(chantier)
    with ui.expansion(f"{info0['nom']} · {dossiers.lire_suivi(chantier)['etape']}", icon="construction").classes("w-full border rounded"):

        @ui.refreshable
        def corps() -> None:
            suivi = dossiers.lire_suivi(chantier)
            info = dossiers.infos(chantier)
            position = etapes.index(suivi["etape"]) + 1 if suivi["etape"] in etapes else 1
            with ui.row().classes("items-start w-full no-wrap"):
                with ui.column().classes("grow gap-0"):
                    ui.label(f"Client : {info['client'] or '—'}").classes("text-sm")
                    ui.label(f"Adresse : {info['adresse'] or '—'}").classes("text-sm")
                    ui.label(f"Dates : {info['date_debut'] or '?'} → {info['date_fin'] or '?'}").classes("text-sm")

                async def modifier():
                    with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
                        ui.label("Modifier le chantier").classes("text-lg font-bold")
                        client = ui.input("Client", value=info["client"]).classes("w-full")
                        adresse = ui.input("Adresse du chantier", value=info["adresse"]).classes("w-full")
                        debut = ui.input("Date de début (AAAA-MM-JJ)", value=info["date_debut"]).classes("w-full")
                        fin = ui.input("Date de fin (AAAA-MM-JJ)", value=info["date_fin"]).classes("w-full")
                        with ui.row().classes("justify-end w-full"):
                            ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                            ui.button("Enregistrer", on_click=lambda: fenetre.submit((client.value, adresse.value, debut.value, fin.value))).props("color=primary no-caps")
                    res = await fenetre
                    if res:
                        try:
                            dossiers.modifier_infos(reglages, chantier, client=res[0] or "", adresse=res[1] or "", date_debut=(res[2] or "").strip(), date_fin=(res[3] or "").strip())
                        except ValueError:
                            ui.notify("Écris les dates comme 2026-05-04.", type="warning")
                            return
                        corps.refresh()

                ui.button(icon="edit", on_click=modifier).props("flat round dense").tooltip("Modifier client, adresse et dates")
            ui.label(f"Étape : {suivi['etape']} ({position}/{len(etapes)})").classes("text-sm text-gray-700")
            ui.linear_progress(value=position / len(etapes), show_value=False).props("rounded size=10px")

            async def avancer():
                if await i._valide("Étape suivante", f"Passer « {info['nom']} » à l'étape suivante ?", "Passer à l'étape suivante"):
                    try:
                        dossiers.avancer(reglages, chantier)
                    except ValueError as e:
                        ui.notify(str(e), type="warning")
                    rafraichir()

            async def vers_drive():
                if not i._drive_connecte():
                    ui.notify("Connecte d'abord un Google Drive (onglet Accueil).", type="warning")
                    return
                if await i._valide("Envoyer dans mon Drive", f"Copier le dossier « {info['nom']} » dans ton Google Drive (dossier « {reglages['nom_dossier_drive']} ») ?", "Envoyer"):
                    from . import drive

                    n = await run.io_bound(drive.envoyer_dossier, reglages, chantier)
                    ui.notify(f"{n} fichier(s) envoyé(s).", type="positive")

            with ui.row().classes("gap-2 flex-wrap"):
                ui.button("Ouvrir le dossier", icon="folder_open", on_click=lambda: i._ouvrir_dossier(chantier, local)).props("flat no-caps")
                ui.button("Étape suivante", icon="arrow_forward", on_click=avancer).props("flat no-caps")
                ui.button("Envoyer dans mon Drive", icon="cloud_upload", on_click=vers_drive).props("flat no-caps")

            fichiers = dossiers.fichiers_du_chantier(reglages, chantier)
            role = lambda r: dossiers.nom_sur(dossiers.nom_role(reglages, r))  # noqa: E731

            async def recevoir(e, sous: str):
                tmp = await i._recevoir(e, "jarvis-chantier-")
                dossiers.ajouter_fichier(reglages, chantier, sous, tmp)
                ui.notify("Fichier rangé dans le chantier.", type="positive")
                corps.refresh()

            async def photo(e, rubrique: str):
                tmp = await i._recevoir(e, "jarvis-photo-")
                dossiers.ajouter_photos(reglages, chantier, [tmp], rubrique)
                ui.notify("Photo ajoutée au chantier.", type="positive")
                await i._rangement_auto(reglages, chantier, rubrique, chantier / dossiers.nom_role(reglages, rubrique) / tmp.name)
                corps.refresh()

            # Devis
            with ui.expansion(f"Devis ({len(fichiers.get(role('devis'), []))} fichier(s), {len(devis_store.lister(reglages))} brouillon(s) au total)", icon="description").classes("w-full"):
                for d in suivi.get("devis", []):
                    ui.label(f"Devis lu : n° {d.get('numero') or '?'} · client {d.get('client') or '?'} · TTC {d.get('total_ttc') if d.get('total_ttc') is not None else '?'} € · TVA {d.get('tva') if d.get('tva') is not None else '?'} €").classes("text-sm")
                for b in [b for b in devis_store.lister(reglages) if b.get("chantier") == chantier.name]:
                    ui.label(f"Brouillon : {b['titre']} · n° {b['numero']} · TTC {devis_prepare.eur(devis_store.en_devis_prepare(b).total_ttc)}").classes("text-sm")
                for f in fichiers.get(role("devis"), []):
                    ligne_fichier(reglages, f, local)

                async def nouveau_devis():
                    with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
                        ui.label("Nouveau devis pour ce chantier").classes("text-lg font-bold")
                        choix = ui.select({m["id"]: f"{m['nom']} ({m['categorie']})" for m in modeles_devis.lister()}, value="libre", label="Modèle de devis").classes("w-full")
                        with ui.row().classes("justify-end w-full"):
                            ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                            ui.button("Créer", on_click=lambda: fenetre.submit(choix.value)).props("color=primary no-caps")
                    res = await fenetre
                    if res:
                        b = devis_store.creer(reglages, res, info["client"], chantier.name)
                        b["adresse_chantier"] = info["adresse"]
                        devis_store.sauver(reglages, b)
                        ui.notify("Devis créé : ouvre l'onglet Devis pour le remplir.", type="positive")

                ui.button("Nouveau devis pour ce chantier", icon="note_add", on_click=nouveau_devis).props("flat no-caps")
            # Photos
            with ui.expansion(f"Photos avant / après ({len(fichiers.get(role('avant'), []))} / {len(fichiers.get(role('apres'), []))})", icon="photo_camera").classes("w-full"):
                for rubrique, libelle in (("avant", "Photos AVANT les travaux"), ("apres", "Photos APRÈS les travaux")):
                    ui.upload(label=libelle, auto_upload=True, multiple=True, on_upload=lambda e, rb=rubrique: photo(e, rb)).props(f'accept="image/*" flat bordered').classes("w-full")
                    for f in fichiers.get(role(rubrique), []):
                        ligne_fichier(reglages, f, local)
            # Documents
            with ui.expansion(f"Documents ({len(fichiers.get('documents', []))})", icon="folder").classes("w-full"):
                ui.upload(label="Ajouter un document (plan, rapport, photo…)", auto_upload=True, multiple=True, on_upload=lambda e: recevoir(e, "documents")).props(f'accept="{EXT_DOCS}" flat bordered').classes("w-full")
                for f in fichiers.get("documents", []):
                    ligne_fichier(reglages, f, local)
            # Factures
            with ui.expansion(f"Factures ({len(fichiers.get(role('factures'), []))})", icon="receipt_long").classes("w-full"):
                ui.upload(label="Ajouter une facture", auto_upload=True, multiple=True, on_upload=lambda e: recevoir(e, dossiers.nom_role(reglages, "factures"))).props(f'accept="{EXT_DOCS}" flat bordered').classes("w-full")
                for f in fichiers.get(role("factures"), []):
                    ligne_fichier(reglages, f, local)
            # Équipe
            tous = employes.charger(reglages)["employes"]
            with ui.expansion(f"Ouvriers affectés ({len(employes.du_chantier(reglages, chantier.name))})", icon="groups").classes("w-full"):
                if not tous:
                    ui.label("Ajoute d'abord tes ouvriers dans l'onglet Employés.").classes("text-sm text-gray-600")
                else:
                    options = {e["id"]: f"{e['valeurs'].get('nom', '?')} ({e['valeurs'].get('poste', '')})" for e in tous}
                    ui.select(options, label="Ouvriers sur ce chantier", multiple=True, value=[e["id"] for e in employes.du_chantier(reglages, chantier.name)], on_change=lambda e: employes.affecter_au_chantier(reglages, chantier.name, list(e.value))).props("use-chips").classes("w-full")
            liés = contacts.contacts_du_chantier(reglages, chantier.name)
            if liés:
                ui.label("Contacts : " + ", ".join(c["valeurs"].get("nom", "?") for c in liés)).classes("text-sm")

        corps()


# ───────────────────────────── Devis sur modèles ─────────────────────────────
def zone_devis(reglages: dict, rafraichir, local: bool) -> None:
    i = _i()
    ui.label("Devis").classes("text-lg font-bold")
    ui.label("Choisis un modèle prêt à l'emploi, remplis le client et les prix, puis crée le PDF et partage-le par WhatsApp. C'est un brouillon : tu vérifies tout avant de l'envoyer. Rien n'est envoyé par Jarvis.").classes("text-sm text-gray-600")
    bouton_logo(reglages, rafraichir)
    modeles = modeles_devis.lister()
    choix = ui.select({m["id"]: f"{m['nom']} ({m['categorie']})" for m in modeles}, value=modeles[0]["id"], label="Modèle de devis").classes("w-full")

    def utiliser():
        b = devis_store.creer(reglages, choix.value)
        ui.notify("Devis créé à partir du modèle. Remplis le client et les prix.", type="positive")
        rafraichir()

    ui.button("Utiliser ce modèle", icon="content_copy", on_click=utiliser).props("color=primary no-caps").classes("w-full").mark("utiliser-modele")
    chantiers = {"": "(aucun chantier)", **{p.name: dossiers.infos(p)["nom"] for p in dossiers.lister_chantiers(reglages)}}
    for b in devis_store.lister(reglages):
        _carte_devis(reglages, b, chantiers, rafraichir, local)
    if not devis_store.lister(reglages):
        ui.label("Aucun devis en cours. Clique sur « Utiliser ce modèle ».").classes("text-sm text-gray-600")


def _carte_devis(reglages: dict, b: dict, chantiers: dict, rafraichir, local: bool) -> None:
    i = _i()

    def sauver():
        devis_store.sauver(reglages, b)

    def total() -> str:
        d = devis_store.en_devis_prepare(b)
        return f"Total HT {devis_prepare.eur(d.total_ht)} · TVA {devis_prepare.eur(d.total_tva)} · Total TTC {devis_prepare.eur(d.total_ttc)}"

    with ui.expansion(f"{b['titre']} · {b.get('client') or 'client à renseigner'} · n° {b['numero']}", icon="description").classes("w-full border rounded"):
        with ui.row().classes("items-center w-full no-wrap"):
            etiquette = ui.label(f"Client : {b.get('client') or '—'} · {b.get('adresse_client') or 'adresse ?'} · {b.get('contact_client') or 'contact ?'}").classes("grow text-sm")

            async def modifier_client():
                with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
                    ui.label("Client du devis").classes("text-lg font-bold")
                    nom = ui.input("Nom du client", value=b.get("client", "")).classes("w-full")
                    adresse = ui.input("Adresse du client", value=b.get("adresse_client", "")).classes("w-full")
                    contact = ui.input("Contact (téléphone, e-mail)", value=b.get("contact_client", "")).classes("w-full")
                    tel = ui.input("Téléphone pour WhatsApp", value=b.get("telephone", "")).classes("w-full").props("inputmode=tel")
                    adresse_ch = ui.input("Adresse du chantier", value=b.get("adresse_chantier", "")).classes("w-full")
                    with ui.row().classes("justify-end w-full"):
                        ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                        ui.button("Enregistrer", on_click=lambda: fenetre.submit((nom.value, adresse.value, contact.value, tel.value, adresse_ch.value))).props("color=primary no-caps")
                res = await fenetre
                if res:
                    b.update(client=res[0] or "", adresse_client=res[1] or "", contact_client=res[2] or "", telephone=res[3] or "", adresse_chantier=res[4] or "")
                    sauver()
                    rafraichir()

            ui.button(icon="edit", on_click=modifier_client).props("flat round dense").tooltip("Modifier le client (nom, adresse, contact)")
        ui.select(chantiers, value=b.get("chantier", "") if b.get("chantier", "") in chantiers else "", label="Chantier", on_change=lambda e: (b.__setitem__("chantier", e.value), sauver())).classes("w-full")
        resume = ui.label(total()).classes("font-bold")
        zone = ui.column().classes("w-full")

        def maj():
            resume.text = total()
            sauver()

        @ui.refreshable
        def lignes() -> None:
            for n, l in enumerate(b["lignes"]):
                with ui.card().classes("w-full").props("flat bordered"):
                    ui.input("Désignation (travaux)", value=l["designation"], on_change=lambda e, l=l: (l.update(designation=e.value), maj())).classes("w-full")
                    with ui.row().classes("w-full no-wrap gap-2"):
                        ui.number("Quantité", value=l["quantite"], min=0, on_change=lambda e, l=l: (l.update(quantite=e.value or 0), maj())).classes("w-1/3")
                        ui.number("Prix unitaire HT (€)", value=l["prix"], min=0, on_change=lambda e, l=l: (l.update(prix=e.value or 0), maj())).classes("w-1/3")
                        ui.number("TVA (%)", value=l["tva"], min=0, on_change=lambda e, l=l: (l.update(tva=e.value or 0), maj())).classes("w-1/3")
                    if len(b["lignes"]) > 1:
                        ui.button("Retirer cette ligne", icon="remove_circle_outline", on_click=lambda n=n: (b["lignes"].pop(n), lignes.refresh(), maj())).props("flat dense no-caps")

        with zone:
            lignes()
        ui.button("Ajouter une ligne", icon="add", on_click=lambda: (b["lignes"].append({"designation": "", "quantite": 1.0, "prix": 0.0, "tva": 20.0}), lignes.refresh(), maj())).props("flat no-caps")
        ui.textarea("Conditions (acompte, délais, paiement…)", value=b.get("conditions", ""), on_change=lambda e: (b.__setitem__("conditions", e.value), sauver())).props("autogrow outlined").classes("w-full")
        ui.textarea("Notes libres", value=b.get("notes", ""), on_change=lambda e: (b.__setitem__("notes", e.value), sauver())).props("autogrow outlined").classes("w-full")
        resultat = ui.column().classes("w-full")

        async def creer_pdf(vers_chantier: bool):
            points = devis_prepare.verifier(devis_store.en_devis_prepare(b))
            resultat.clear()
            if points:
                with resultat:
                    ui.label("À vérifier avant de créer le PDF : " + " ; ".join(points)).classes("text-orange-700 text-sm")
                return
            cible = (dossiers.racine(reglages) / b["chantier"]) if (vers_chantier and b.get("chantier")) else None
            chemin = await run.io_bound(devis_store.exporter_pdf, reglages, b, cible)
            with resultat:
                with ui.card().classes("w-full"):
                    ui.label(f"PDF créé : {chemin.name}").classes("font-bold text-sm")
                    ligne_fichier(reglages, chemin, local)
            ui.notify("PDF du devis créé.", type="positive")

        def whatsapp():
            d = devis_store.en_devis_prepare(b)
            partager_whatsapp(reglages, None, devis_prepare.message_devis(reglages, d), local, b.get("telephone", ""))

        async def retirer():
            if await i._valide("Supprimer ce brouillon", f"Supprimer le brouillon « {b['titre']} » ? Les PDF déjà créés ne sont pas touchés.", "Oui, supprimer"):
                devis_store.retirer(reglages, b["id"])
                rafraichir()

        with ui.row().classes("gap-2 flex-wrap"):
            ui.button("Créer le PDF", icon="picture_as_pdf", on_click=lambda: creer_pdf(True)).props("color=primary no-caps").mark("creer-pdf")
            ui.button("Partager par WhatsApp", icon="chat", on_click=whatsapp).props("color=positive no-caps")
            ui.button("Supprimer ce brouillon", icon="delete_outline", on_click=retirer).props("flat no-caps color=negative")
        ui.label("Le PDF se range dans le chantier choisi (sinon dans « Devis préparés »). WhatsApp s'ouvre avec le message prêt : tu joins le PDF et tu appuies sur « envoyer ».").classes("text-xs text-gray-600")


# ───────────────────────────── Matériel ─────────────────────────────
def zone_materiel(reglages: dict, rafraichir, local: bool) -> None:
    i = _i()
    ui.label("Matériel de sécurité").classes("text-lg font-bold")
    ui.label("Une fiche par équipement (corde, harnais, longe, antichute, casque…). Jarvis te prévient un mois avant les 12 mois sans contrôle approfondi par une personne compétente, et après une chute ou un choc.").classes("text-sm text-gray-600")
    bouton_logo(reglages, rafraichir)
    alertes = materiel.alertes(reglages)
    if alertes:
        with ui.card().classes("w-full").style("border-left:6px solid #ea580c;background:#fff7ed"):
            for a in alertes:
                ui.label(f"{a['nom']}{' n° ' + a['numero'] if a['numero'] else ''} : {a['message']}").classes("text-sm font-bold" if a["etat"] != "bientot" else "text-sm")
            ui.button("Lire à voix haute", icon="volume_up", on_click=lambda: i._dire(materiel.texte_alertes(reglages), local)).props("flat dense no-caps")
    else:
        ui.label("Tout ton matériel est à jour.").classes("text-sm text-green-800")

    for e in materiel.charger(reglages)["equipements"]:
        s = materiel.statut(e)
        couleur = {"ok": "positive", "bientot": "warning", "retard": "negative", "retirer": "negative"}[s["etat"]]
        titre = f"{e['designation'] or e['type']}" + (f" · n° {e['numero']}" if e["numero"] else "")
        with ui.expansion(titre, icon="hardware").classes("w-full border rounded"):
            ui.badge(s["message"], color=couleur).classes("text-wrap")
            ui.label(f"Type : {e['type']} · acheté le {e['date_achat']}").classes("text-sm")
            for c in sorted(e["controles"], key=lambda c: c["date"], reverse=True):
                with ui.row().classes("items-center w-full no-wrap gap-1"):
                    ui.label(f"Contrôle du {c['date']} par {c['controleur']}" + (f" — {c['remarque']}" if c["remarque"] else "")).classes("grow text-sm")
                    if c["document"]:
                        ui.button(icon="open_in_new", on_click=lambda c=c: ouvrir_fichier(materiel._dossier(reglages) / c["document"], local)).props("flat round dense").tooltip("Ouvrir la fiche de contrôle")
            for ev in sorted(e["evenements"], key=lambda x: x["date"], reverse=True):
                ui.label(f"⚠ {materiel.EVENEMENTS[ev['type']]} le {ev['date']}" + (f" : {ev['note']}" if ev["note"] else "")).classes("text-sm text-red-700")

            async def noter(e=e):
                fichier: dict = {}
                with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
                    ui.label("Noter un contrôle fait").classes("text-lg font-bold")
                    date = ui.input("Date du contrôle (AAAA-MM-JJ)", value=dt.date.today().isoformat()).classes("w-full")
                    qui = ui.input("Nom du contrôleur (personne compétente)").classes("w-full")
                    remarque = ui.input("Remarque (facultatif)").classes("w-full")

                    async def recu(ev):
                        fichier["chemin"] = await i._recevoir(ev, "jarvis-controle-")
                        ui.notify("Fiche de contrôle reçue.", type="positive")

                    ui.upload(label="Fiche de contrôle (PDF ou photo)", auto_upload=True, on_upload=recu).props(f'accept=".pdf,.jpg,.jpeg,.png" flat bordered').classes("w-full")
                    with ui.row().classes("justify-end w-full"):
                        ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                        ui.button("Enregistrer", on_click=lambda: fenetre.submit((date.value, qui.value, remarque.value))).props("color=primary no-caps").mark("enregistrer-controle")
                res = await fenetre
                if not res:
                    return
                try:
                    materiel.noter_controle(reglages, e["id"], (res[0] or "").strip(), res[1] or "", fichier.get("chemin"), res[2] or "")
                except ValueError as erreur:
                    ui.notify(f"Vérifie le contrôle : {erreur}", type="warning")
                    return
                ui.notify("Contrôle noté.", type="positive")
                rafraichir()

            async def evenement(e=e):
                with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
                    ui.label("Événement exceptionnel").classes("text-lg font-bold")
                    ui.label("Après une chute ou un choc, retire l'équipement du service jusqu'à son contrôle par une personne compétente.").classes("text-sm")
                    type_ = ui.select(materiel.EVENEMENTS, value="chute", label="Que s'est-il passé ?").classes("w-full")
                    date = ui.input("Date (AAAA-MM-JJ)", value=dt.date.today().isoformat()).classes("w-full")
                    note = ui.input("Précision (facultatif)").classes("w-full")
                    with ui.row().classes("justify-end w-full"):
                        ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                        ui.button("Déclarer", on_click=lambda: fenetre.submit((type_.value, date.value, note.value))).props("color=negative no-caps")
                res = await fenetre
                if res:
                    try:
                        materiel.declarer_evenement(reglages, e["id"], res[0], (res[1] or "").strip(), res[2] or "")
                    except ValueError as erreur:
                        ui.notify(f"Vérifie la date : {erreur}", type="warning")
                        return
                    rafraichir()

            async def fiche(e=e):
                chemin = await run.io_bound(materiel.fiche_pdf, reglages, e["id"])
                ui.notify("Fiche PDF créée.", type="positive")
                ouvrir_fichier(chemin, local)

            async def retirer(e=e, t=titre):
                if await i._valide("Retirer cette fiche", f"Retirer « {t} » de la liste ? Les fiches de contrôle restent sur ton ordinateur.", "Oui, retirer"):
                    materiel.retirer(reglages, e["id"])
                    rafraichir()

            with ui.row().classes("gap-1 flex-wrap items-center"):
                ui.button("Noter un contrôle", icon="edit", on_click=noter).props("color=primary no-caps dense").tooltip("Date, contrôleur et fiche de contrôle")
                ui.button("Chute / choc", icon="warning", on_click=evenement).props("flat color=negative no-caps dense")
                ui.button("Fiche PDF", icon="picture_as_pdf", on_click=fiche).props("flat no-caps dense")
                ui.button("Retirer de la liste", icon="delete_outline", on_click=retirer).props("flat no-caps dense")

    async def ajouter():
        with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
            ui.label("Ajouter un équipement").classes("text-lg font-bold")
            type_ = ui.select(materiel.TYPES, value="Corde", label="Type").classes("w-full")
            nom = ui.input("Nom (ex. Corde 11 mm Petzl)").classes("w-full")
            numero = ui.input("Numéro de série / d'inventaire").classes("w-full")
            achat = ui.input("Date d'achat (AAAA-MM-JJ)", value=dt.date.today().isoformat()).classes("w-full")
            dernier = ui.input("Dernier contrôle approfondi (AAAA-MM-JJ, si déjà fait)").classes("w-full")
            qui = ui.input("Contrôleur de ce dernier contrôle").classes("w-full")
            with ui.row().classes("justify-end w-full"):
                ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                ui.button("Ajouter", on_click=lambda: fenetre.submit((type_.value, nom.value, numero.value, achat.value, dernier.value, qui.value))).props("color=primary no-caps").mark("ajouter-equipement")
        res = await fenetre
        if not res:
            return
        try:
            materiel.ajouter(reglages, res[0], res[1] or "", res[2] or "", (res[3] or "").strip(), (res[4] or "").strip(), res[5] or "")
        except ValueError as erreur:
            ui.notify(f"Vérifie la fiche : {erreur}", type="warning")
            return
        ui.notify("Équipement ajouté.", type="positive")
        rafraichir()

    ui.button("Ajouter un équipement", icon="add", on_click=ajouter).props("color=primary no-caps")
    ui.label("Dis-le à la voix : « quel matériel est à contrôler ? » ou « chute du harnais numéro H12 ».").classes("text-xs text-gray-600")


# ───────────────────────────── Employés et formations ─────────────────────────────
def zone_employes(reglages: dict, rafraichir) -> None:
    i = _i()
    ui.label("Équipe").classes("text-lg font-bold")
    ui.label("Une fiche par ouvrier : nom, poste, contact, notes libres, formations et certificats avec leur date d'expiration. Jarvis te prévient quand une formation arrive à échéance.").classes("text-sm text-gray-600")
    liste = employes.formations_a_echeance(reglages)
    if liste:
        with ui.card().classes("w-full").style("border-left:6px solid #ea580c;background:#fff7ed"):
            for x in liste:
                ui.label(f"{x['employe']} · {x['intitule']} : " + (f"expirée depuis {-x['jours_restants']} jours" if x["expiree"] else f"expire dans {x['jours_restants']} jours")).classes("text-sm")
    d = employes.charger(reglages)
    chantiers = {p.name: dossiers.infos(p)["nom"] for p in dossiers.lister_chantiers(reglages)}

    def sauver():
        employes.sauver(reglages, d)

    for fiche in d["employes"]:
        nom = fiche["valeurs"].get("nom") or "(sans nom)"
        with ui.expansion(f"{nom} · {fiche['valeurs'].get('poste', '')}", icon="badge").classes("w-full border rounded"):
            i._champs_fiche(fiche, fiche["valeurs"], d, sauver, rafraichir, d["libelles"])
            ui.label("Formations et certificats").classes("font-bold mt-2")
            for f in fiche.get("formations", []):
                with ui.row().classes("items-center w-full no-wrap gap-1"):
                    exp = f"expire le {f['date_expiration']}" if f.get("date_expiration") else "sans expiration"
                    ui.label(f"{f['intitule']} · obtenu le {f['date_obtention']} · {exp}" + (f" · {f['organisme']}" if f.get("organisme") else "")).classes("grow text-sm")

                    async def retirer_f(f=f, e=fiche):
                        if await i._valide("Supprimer cette formation", f"Supprimer « {f['intitule']} » de la fiche ?", "Oui, supprimer"):
                            employes.retirer_formation(reglages, e["id"], f["id"])
                            rafraichir()

                    ui.button(icon="delete_outline", on_click=retirer_f).props("flat round dense")

            async def ajouter_f(e=fiche):
                with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
                    ui.label("Ajouter une formation ou un certificat").classes("text-lg font-bold")
                    intitule = ui.select(employes.FORMATIONS_COURANTES, label="Formation (choisis ou écris la tienne)", with_input=True, new_value_mode="add-unique").classes("w-full")
                    obtenu = ui.input("Date d'obtention (AAAA-MM-JJ)", value=dt.date.today().isoformat()).classes("w-full")
                    expire = ui.input("Date d'expiration (AAAA-MM-JJ, vide si aucune)").classes("w-full")
                    organisme = ui.input("Organisme de formation (facultatif)").classes("w-full")
                    with ui.row().classes("justify-end w-full"):
                        ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                        ui.button("Ajouter", on_click=lambda: fenetre.submit((intitule.value, obtenu.value, expire.value, organisme.value))).props("color=primary no-caps").mark("ajouter-formation")
                res = await fenetre
                if res:
                    try:
                        employes.ajouter_formation(reglages, e["id"], res[0] or "", (res[1] or "").strip(), (res[2] or "").strip(), res[3] or "")
                    except ValueError as erreur:
                        ui.notify(f"Vérifie la formation : {erreur}", type="warning")
                        return
                    rafraichir()

            ui.button("Ajouter une formation", icon="school", on_click=ajouter_f).props("flat no-caps dense")
            ui.select(chantiers, label="Chantiers où il travaille", multiple=True, value=[c for c in fiche.get("chantiers", []) if c in chantiers], on_change=lambda ev, f=fiche: (f.__setitem__("chantiers", list(ev.value)), sauver())).props("use-chips").classes("w-full")

            async def retirer(f=fiche, n=nom):
                if await i._valide("Supprimer cet employé", f"Supprimer la fiche de « {n} » ? Les chantiers ne sont pas touchés.", "Oui, supprimer"):
                    employes.retirer(reglages, f["id"])
                    rafraichir()

            ui.button("Supprimer cet employé", icon="delete_outline", on_click=retirer).props("flat dense no-caps color=negative")
    if not d["employes"]:
        ui.label("Aucun ouvrier pour le moment.").classes("text-sm text-gray-600")

    async def ajouter():
        nom = await i._saisie("Ajouter un ouvrier", d["libelles"]["nom"], "", "Ajouter")
        if nom:
            employes.ajouter(reglages, nom)
            rafraichir()

    ui.button("Ajouter un ouvrier", icon="person_add", on_click=ajouter).props("color=primary no-caps")


# ───────────────────────────── Véhicules et paies (dans « Dépenses et entrées ») ─────────────────────────────
def bloc_couts(reglages: dict, mois: str, rafraichir) -> None:
    i = _i()
    ui.separator().classes("my-3")
    ui.label("Véhicules : ce que coûte chacun ce mois-ci").classes("font-bold")
    couts = comptabilite.cout_vehicules(reglages, mois)
    if not couts:
        ui.label("Aucun véhicule. Ajoute-en un, puis enregistre le gasoil et les frais avec « Ajouter une entrée ou une dépense ».").classes("text-sm text-gray-600")
    for c in couts:
        ui.label(f"🚚 {c['vehicule']} : {devis_prepare.eur(c['total'])} (gasoil {devis_prepare.eur(c['gasoil'])}, autres frais {devis_prepare.eur(c['autres'])})").classes("text-sm")

    async def vehicule():
        nom = await i._saisie("Ajouter un véhicule", "Nom ou plaque (ex. Camion Iveco)", "", "Ajouter")
        if nom:
            comptabilite.ajouter_vehicule(reglages, nom)
            rafraichir()

    ui.button("Ajouter un véhicule", icon="local_shipping", on_click=vehicule).props("flat no-caps dense")

    ui.label("Coût des employés ce mois-ci").classes("font-bold mt-2")
    paies = comptabilite.cout_employes(reglages, mois)
    if not paies:
        ui.label("Aucune paie enregistrée ce mois-ci.").classes("text-sm text-gray-600")
    for p in paies:
        ui.label(f"👷 {p['employe']} : net {devis_prepare.eur(p['net'])} + charges {devis_prepare.eur(p['charges'])} = {devis_prepare.eur(p['total'])} (payé le {', '.join(p['dates'])})").classes("text-sm")
    if paies:
        ui.label(f"Total payé aux employés et aux caisses : {devis_prepare.eur(sum(p['total'] for p in paies))}").classes("text-sm font-bold")

    async def paie():
        noms = [e["valeurs"].get("nom", "?") for e in employes.charger(reglages)["employes"]]
        with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
            ui.label("Paie d'un employé").classes("text-lg font-bold")
            qui = ui.select(noms, label="Employé", with_input=True, new_value_mode="add-unique").classes("w-full")
            date = ui.input("Date du paiement (AAAA-MM-JJ)", value=dt.date.today().isoformat()).classes("w-full")
            net = ui.number("Salaire net payé (€)", min=0, format="%.2f").classes("w-full")
            charges = ui.number("Charges payées (URSSAF, caisses) (€)", min=0, format="%.2f").classes("w-full")
            ui.label("Les montants viennent de la fiche de paie et des appels de cotisations. Garde les bulletins.").classes("text-xs text-gray-600")
            with ui.row().classes("justify-end w-full"):
                ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                ui.button("Enregistrer", on_click=lambda: fenetre.submit((qui.value, date.value, net.value, charges.value))).props("color=primary no-caps")
        res = await fenetre
        if not res:
            return
        try:
            comptabilite.ajouter_paie(reglages, res[0] or "Employé", (res[1] or "").strip(), float(res[2] or 0), float(res[3] or 0))
        except ValueError as erreur:
            ui.notify(f"Vérifie la paie : {erreur}", type="warning")
            return
        rafraichir()

    ui.button("Paie d'un employé", icon="payments", on_click=paie).props("flat no-caps dense")


# ───────────────────────────── Références (former Jarvis sur TVA, charges, embauche) ─────────────────────────────
def bloc_references(reglages: dict, rafraichir) -> None:
    i = _i()
    with ui.card().classes("w-full").props("flat bordered"):
        ui.label("Références : TVA, charges, embauche").classes("font-bold")
        ui.label("Jarvis fournit des repères (indicatifs) et tu peux ajouter tes propres PDF (guides de l'URSSAF, du fisc, de ton comptable). Ensuite il répond en citant la source.").classes("text-sm text-gray-600")

        async def fournies():
            ajoutes = await run.io_bound(references.charger_fournies, reglages)
            ui.notify(f"{len(ajoutes)} fiche(s) de repères apprise(s)." if ajoutes else "Les repères fournis sont déjà appris.", type="positive")
            rafraichir()

        ui.button("Apprendre les repères fournis (TVA, charges, embauche)", icon="menu_book", on_click=fournies).props("color=primary no-caps")
        theme = ui.select(references.THEMES, value="tva", label="Thème du PDF à ajouter").classes("w-full")

        async def recu(e):
            chemin = await i._recevoir(e, "jarvis-ref-")
            try:
                nom = await run.io_bound(references.ajouter_pdf, reglages, chemin, theme.value)
            except Exception as erreur:
                ui.notify(f"Lecture impossible ({type(erreur).__name__}).", type="negative")
                return
            ui.notify(f"Appris : {nom}", type="positive")
            rafraichir()

        ui.upload(label="Ajouter un PDF de référence", auto_upload=True, multiple=True, on_upload=recu, max_file_size=40_000_000).props('accept=".pdf,.txt,.md" flat bordered').classes("w-full")
        for nom in references.lister(reglages):
            ui.label("📘 " + nom).classes("text-xs")
