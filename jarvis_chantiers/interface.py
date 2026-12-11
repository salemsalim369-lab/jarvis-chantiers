"""Interface web de Jarvis Chantiers (NiceGUI, licence MIT : https://github.com/zauberzeug/nicegui), en français, utilisable aussi sur téléphone.

Elle tourne sur TON ordinateur (adresse http://127.0.0.1:8080). Rien n'est envoyé à un serveur extérieur, sauf ce que tu valides toi-même :
Google (Gmail, Drive, agenda) et Calendly après ta connexion, et la voix « Henri » de Microsoft si tu l'actives (le texte lu est alors envoyé à Microsoft).
Principes :
- Rien n'est envoyé, supprimé ni partagé sans ta validation (fenêtres de confirmation).
- Aucun mot de passe ni jeton dans les fichiers : les jetons sont dans le coffre sécurisé de Windows (keyring).
- Par défaut seul cet ordinateur peut ouvrir l'interface. Pour l'utiliser depuis ton téléphone (même Wi-Fi), mets « acces_telephone: true »
  dans reglages.yaml : Jarvis affiche alors un code à 6 chiffres, valable jusqu'à la fermeture, à saisir sur le téléphone (il n'est écrit dans aucun fichier).
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import tempfile
from pathlib import Path

from fastapi import Request, Response
from nicegui import app, run, ui

from . import agenda, assistant_google, commandes_vocales, comptabilite, connaissances, contacts, devis_prepare, dossiers, drives, employes, google_acces, profils, synchro_memoire, zones
from .extraction import Devis, champs_manquants, extraire_devis
from .reglages import charger_reglages
from .reglages_ecriture import ecrire_liste, ecrire_valeur

STATIQUE = Path(__file__).resolve().parent / "static"
CODE_ACCES = f"{secrets.randbelow(10**6):06d}"  # généré à chaque démarrage, jamais écrit dans un fichier
EXTENSIONS_DEPOT = ".pdf,.jpg,.jpeg,.png"
EXTENSIONS_CONNAISSANCES = ".pdf,.jpg,.jpeg,.png,.txt,.md,.csv"
VOIX_HENRI = "fr-FR-HenriNeural"


# ───────────────────────────── Utilitaires ─────────────────────────────
def _local(request: Request) -> bool:
    hote = request.client.host if request.client else ""
    return hote in ("127.0.0.1", "::1", "localhost")


def _adresse_reseau() -> str:
    """Adresse du PC sur le réseau local (pour l'ouvrir depuis un téléphone)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


async def _valide(titre: str, message: str, texte_oui: str = "Oui, continuer") -> bool:
    """Fenêtre de confirmation : renvoie True seulement si l'utilisateur valide."""
    with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
        ui.label(titre).classes("text-lg font-bold")
        ui.label(message).classes("whitespace-pre-line")
        with ui.row().classes("justify-end w-full gap-2"):
            ui.button("Annuler", on_click=lambda: fenetre.submit(False)).props("flat no-caps")
            ui.button(texte_oui, on_click=lambda: fenetre.submit(True)).props("color=primary no-caps")
    return bool(await fenetre)


async def _saisie(titre: str, libelle: str, valeur: str = "", bouton: str = "Valider") -> str | None:
    with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
        ui.label(titre).classes("text-lg font-bold")
        champ = ui.input(libelle, value=valeur).classes("w-full").props("autofocus")
        with ui.row().classes("justify-end w-full"):
            ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
            ui.button(bouton, on_click=lambda: fenetre.submit(champ.value)).props("color=primary no-caps").mark("valider")
    resultat = await fenetre
    return resultat.strip() if resultat and resultat.strip() else None


def _ouvrir_dossier(chemin: Path, local: bool) -> None:
    """Sur cet ordinateur : ouvre l'Explorateur Windows. Sur téléphone : montre le contenu du dossier."""
    if local and hasattr(os, "startfile"):
        os.startfile(str(chemin))  # type: ignore[attr-defined]
        return
    with ui.dialog() as fenetre, ui.card().classes("w-full max-w-lg"):
        ui.label(chemin.name).classes("text-lg font-bold")
        for f in sorted(chemin.rglob("*")):
            if f.is_file():
                ui.label(str(f.relative_to(chemin)))
        ui.button("Fermer", on_click=fenetre.close).props("flat no-caps")
    fenetre.open()


async def _recevoir(e, prefixe: str) -> Path:
    """Enregistre un fichier déposé dans un dossier temporaire (jamais dans le projet) et renvoie son chemin."""
    chemin = Path(tempfile.mkdtemp(prefix=prefixe)) / Path(e.file.name).name
    await e.file.save(chemin)
    return chemin


# ───────────────────────────── Application web installable + cerveau ─────────────────────────────
def _tete_application() -> None:
    ui.add_head_html(
        """
        <link rel="manifest" href="/static/manifest.webmanifest">
        <link rel="apple-touch-icon" href="/static/icone-192.png">
        <meta name="theme-color" content="#0f172a">
        <meta name="apple-mobile-web-app-capable" content="yes">
        <meta name="mobile-web-app-capable" content="yes">
        <style>
          @media (max-width: 640px) { .q-btn { min-height:44px; } .q-tab { min-height:54px; } .q-field__native, .q-field__input { font-size:16px; } }
        </style>
        <script>
          // Application web installable : on garde l'invitation du navigateur pour le bouton « Installer sur l'écran d'accueil »
          window.__invite = null;
          window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); window.__invite = e; });
          window.__installer = async () => {
            if (!window.__invite) return 'indisponible';
            window.__invite.prompt();
            const choix = await window.__invite.userChoice; window.__invite = null; return choix.outcome;
          };
          if ('serviceWorker' in navigator) { navigator.serviceWorker.register('/static/sw.js').catch(() => {}); }
          // Voix : choix gardé dans ce navigateur seulement
          window.__voix = { actif: (localStorage.getItem('jarvis_voix') === '1') };
          // Micro : reconnaissance vocale du navigateur (Chrome, Edge, Safari). Demande un contexte sécurisé (localhost ou https).
          window.__ecouter = () => new Promise((res) => {
            const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
            if (!SR) return res({erreur: 'non_supporte'});
            if (!window.isSecureContext) return res({erreur: 'non_securise'});
            const r = new SR(); r.lang = 'fr-FR'; r.interimResults = false; r.maxAlternatives = 1;
            let fini = false; const fin = (v) => { if (!fini) { fini = true; res(v); } };
            r.onresult = (e) => fin({texte: e.results[0][0].transcript});
            r.onerror = (e) => fin({erreur: e.error});
            r.onend = () => fin({erreur: 'aucun'});
            try { window.jarvisCerveau && window.jarvisCerveau.couper(); r.start(); } catch (e) { fin({erreur: 'echec'}); }
          });
          // Conversation vocale CONTINUE : le micro reste ouvert, Jarvis répond à voix haute. Pendant qu'il parle, le micro se met en pause (il ne s'écoute pas lui-même),
          // puis se rouvre tout seul. S'arrête avec « Arrêter la conversation » ou si l'accès au micro est refusé.
          window.__conv = { actif: false, rec: null, parle: false, branche: false };
          window.__convDemarrer = () => {
            const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
            if (!SR) return 'non_supporte';
            if (!window.isSecureContext) return 'non_securise';
            const c = window.__conv;
            if (c.actif) return 'deja';
            c.actif = true;
            if (window.jarvisCerveau) window.jarvisCerveau.etat('ecoute');
            const lancer = () => {
              if (!c.actif || c.parle || c.rec) return;
              const r = new SR(); c.rec = r;
              r.lang = 'fr-FR'; r.continuous = true; r.interimResults = false; r.maxAlternatives = 1;
              r.onresult = (e) => {
                for (let i = e.resultIndex; i < e.results.length; i++) {
                  if (e.results[i].isFinal) { const t = e.results[i][0].transcript.trim(); if (t) emitEvent('jarvis_voix', t); }
                }
              };
              r.onerror = (e) => { if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { c.actif = false; emitEvent('jarvis_voix_erreur', e.error); } };
              r.onend = () => { c.rec = null; if (c.actif && !c.parle) setTimeout(lancer, 250); };
              try { r.start(); } catch (err) { c.rec = null; setTimeout(lancer, 800); }
            };
            c.lancer = lancer;
            if (!c.branche) {
              c.branche = true;
              window.addEventListener('jarvis-parole-debut', () => { c.parle = true; try { c.rec && c.rec.stop(); } catch (e) {} });
              window.addEventListener('jarvis-parole-fin', () => { c.parle = false; if (c.actif) setTimeout(c.lancer, 400); });
            }
            lancer();
            return 'ok';
          };
          window.__convArreter = () => { const c = window.__conv; c.actif = false; try { c.rec && c.rec.stop(); } catch (e) {} c.rec = null; if (window.jarvisCerveau) window.jarvisCerveau.etat('repos'); };
          window.__dire = async (texte, local) => {
            if (!window.__voix.actif || !window.jarvisCerveau) return;
            if (local) { window.jarvisCerveau.parler('/voix?texte=' + encodeURIComponent(texte.slice(0, 600))); }
            else { window.jarvisCerveau.parlerNavigateur(texte.slice(0, 600)); }
          };
        </script>
        <script src="/static/micro.js?v=__V__"></script>
        """.replace("__V__", str(int((STATIQUE / "micro.js").stat().st_mtime)))
    )


URL_ZIP = "https://github.com/salemsalim369-lab/jarvis-chantiers/releases/latest/download/jarvis-chantiers.zip"


async def _installer_ecran_accueil() -> None:
    """Fenêtre « Télécharger l'application » : installation sur le téléphone ou l'ordinateur, adresse pour le téléphone, téléchargement du programme."""
    reglages = charger_reglages()
    with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
        ui.label("Télécharger l'application").classes("text-lg font-bold")

        async def installer():
            resultat = await ui.run_javascript("window.__installer ? window.__installer() : 'indisponible'")
            if resultat == "accepted":
                ui.notify("Jarvis est installé sur ton écran d'accueil.", type="positive")
                fenetre.close()
            elif resultat == "indisponible":
                ui.notify("Ce navigateur ne propose pas l'installation directe ici : suis les étapes ci-dessous.", type="info")

        ui.button("Installer maintenant", icon="download", on_click=installer).props("color=orange no-caps size=lg").classes("w-full").mark("installer-maintenant")
        ui.markdown(
            "**Sur le téléphone (Android, Chrome)** : menu ⋮ puis « Installer l'application » ou « Ajouter à l'écran d'accueil ».\n\n"
            "**iPhone (Safari)** : bouton Partager puis « Sur l'écran d'accueil ».\n\n"
            "**Ordinateur (Chrome ou Edge)** : icône d'installation à droite de la barre d'adresse."
        )
        if reglages.get("acces_telephone"):
            ui.label(f"Sur ton téléphone (même Wi-Fi), ouvre : http://{_adresse_reseau()}:{reglages.get('port_interface', 8080)}  ·  code : {CODE_ACCES}").classes("font-bold text-sm")
        else:

            async def activer():
                if await _valide("Activer l'accès depuis le téléphone", "Jarvis affichera une adresse et un code à 6 chiffres à saisir sur le téléphone (même Wi-Fi). Il faudra fermer Jarvis puis le rouvrir.", "Activer"):
                    ecrire_valeur("acces_telephone", True)
                    ui.notify("C'est noté : ferme Jarvis et rouvre-le, l'adresse pour le téléphone s'affichera ici.", type="positive")

            ui.button("Activer l'accès depuis mon téléphone", icon="phone_android", on_click=activer).props("flat no-caps")
        ui.link("Télécharger Jarvis pour un autre ordinateur (fichier zip)", URL_ZIP, new_tab=True).classes("text-sm")
        ui.label("Le raccourci sur l'écran d'accueil fonctionne depuis un téléphone sur le Wi-Fi ; l'installation complète demande l'adresse localhost (sur l'ordinateur) ou une adresse sécurisée.").classes("text-xs text-gray-600")
        ui.button("Fermer", on_click=fenetre.close).props("flat no-caps")
    fenetre.open()


def _barre_haut(local: bool) -> None:
    with ui.header().classes("items-center justify-between bg-slate-900 text-white flex-wrap gap-2 py-1"):
        with ui.row().classes("items-center gap-2"):
            ui.label("Jarvis Chantiers").classes("text-xl font-bold")
            if profils.profil_actif():
                ui.badge(f"Client : {profils.profil_actif()}", color="teal").props("outline").tooltip("Les données de ce client sont séparées de celles des autres clients")
        with ui.row().classes("items-center gap-1"):
            ui.button("Télécharger l'application", icon="download", on_click=_installer_ecran_accueil).props("color=orange no-caps dense").classes("text-weight-bold").mark("telecharger-appli")
            _bouton_voix(local)


def _bouton_voix(local: bool) -> None:
    """Voix Henri (Microsoft) : désactivée au départ ; un bouton la coupe à tout moment."""

    async def basculer():
        actif = await ui.run_javascript("window.__voix.actif")
        if not actif:
            if local and not await _valide(
                "Activer la voix « Henri »",
                "La voix française Henri est fournie par Microsoft. Pour la jouer, le texte à lire est envoyé au service vocal de Microsoft (rien d'autre : ni fichiers, ni mails).\n"
                "Sur un téléphone, c'est la voix du téléphone qui est utilisée (rien n'est envoyé).\nTu peux la couper à tout moment avec ce bouton.",
                "Activer la voix",
            ):
                return
            await ui.run_javascript("window.__voix.actif = true; localStorage.setItem('jarvis_voix','1');")
            bouton.props("icon=volume_up").tooltip("Couper la voix")
            bouton.text = "Voix activée"
            ui.run_javascript(f"window.__dire('Bonjour, je suis Jarvis.', {str(local).lower()})")
        else:
            await ui.run_javascript("window.__voix.actif = false; localStorage.setItem('jarvis_voix','0'); window.jarvisCerveau && window.jarvisCerveau.couper();")
            bouton.props("icon=volume_off").tooltip("Activer la voix")
            bouton.text = "Voix coupée"

    bouton = ui.button("Voix coupée", icon="volume_off", on_click=basculer).props("flat color=white dense no-caps")

    async def initialiser():
        if await ui.run_javascript("window.__voix && window.__voix.actif"):
            bouton.props("icon=volume_up")
            bouton.text = "Voix activée"

    ui.timer(0.6, initialiser, once=True)


async def _dire(texte: str, local: bool) -> None:
    """Fait lire le texte à voix haute, si la voix est activée (sinon ne fait rien)."""
    ui.run_javascript(f"window.__dire({json.dumps(texte)}, {str(local).lower()})")


# ───────────────────────────── Accueil : cerveau, question, connexions ─────────────────────────────
def _zone_accueil(reglages: dict, rafraichir, local: bool) -> None:
    with ui.column().classes("items-center w-full gap-1"):
        ui.html('<div id="jarvis-micro"></div>', sanitize=False).style("width:min(80vw,340px)")
        ui.label("Touche le gros micro : la conversation vocale démarre et le micro reste ouvert. Ou écris ta question ci-dessous : Jarvis cherche dans tes documents, cite sa source, et dit « je ne sais pas » plutôt que d'inventer.").classes("text-sm text-gray-600 text-center")
    reponse = ui.column().classes("w-full")

    async def repondre_a(question: str) -> None:
        """Une question (tapée ou dite) : réflexion, réponse citée, voix. Les mêmes étapes pour le clavier, le micro et la conversation continue."""
        question = question.strip()
        if not question:
            return
        reponse.clear()
        ui.run_javascript("window.jarvisCerveau && window.jarvisCerveau.etat('reflexion')")
        commande = await run.io_bound(commandes_vocales.executer, charger_reglages(), question)
        if commande is not None:
            ui.run_javascript("window.jarvisCerveau && window.jarvisCerveau.etat('oui')")
            with reponse:
                ui.label(f"Toi : {question}").classes("text-sm text-gray-600")
                with ui.card().classes("w-full"):
                    ui.label(commande).classes("whitespace-pre-line")
            ui.notify(commande, type="positive", multi_line=True)
            await _dire(commande, local)
            if commande.startswith(("C'est fait", "Noté")):
                rafraichir()  # le chantier ou l'événement apparaît dans les onglets
            return
        resultat = await run.io_bound(connaissances.repondre, charger_reglages(), question)
        ui.run_javascript(f"window.jarvisCerveau && window.jarvisCerveau.etat('{'oui' if resultat['sait'] else 'non'}')")
        with reponse:
            ui.label(f"Toi : {question}").classes("text-sm text-gray-600")
            with ui.card().classes("w-full"):
                ui.label(resultat["reponse"]).classes("whitespace-pre-line")
        court = resultat["sources"][0]["extrait"][:300] if resultat["sait"] else resultat["reponse"]
        await _dire(court, local)

    async def demander():
        question = champ.value.strip()
        champ.value = ""
        await repondre_a(question)

    # Conversation continue : le navigateur envoie chaque phrase dite (évènement « jarvis_voix »)
    ui.on("jarvis_voix", lambda e: repondre_a(str(e.args if not isinstance(e.args, list) else (e.args[0] if e.args else ""))))

    async def refus_micro(_e):
        etat_conv["actif"] = False
        bouton_conv.text = "Démarrer la conversation vocale"
        bouton_conv.props("icon=mic color=primary")
        ui.notify("Le micro est refusé : autorise-le dans les réglages du site de ton navigateur.", type="warning")

    ui.on("jarvis_voix_erreur", refus_micro)
    ui.on("jarvis_micro_clic", lambda _e: basculer_conversation())
    etat_conv = {"actif": False}

    async def basculer_conversation():
        if etat_conv["actif"]:
            ui.run_javascript("window.__convArreter()")
            etat_conv["actif"] = False
            bouton_conv.text = "Démarrer la conversation vocale"
            bouton_conv.props("icon=mic color=primary")
            ui.notify("Conversation arrêtée : le micro est fermé.", type="info")
            return
        if not await _valide(
            "Conversation vocale",
            "Le micro reste ouvert tant que tu ne l'arrêtes pas : tu parles, Jarvis répond à voix haute, puis il t'écoute de nouveau. La reconnaissance vocale est faite par ton "
            "navigateur (Chrome, Edge ou Safari), qui peut envoyer ta voix à son éditeur. Jarvis lui-même n'enregistre rien. Tu peux arrêter à tout moment avec le même bouton.",
            "Démarrer",
        ):
            return
        if not await ui.run_javascript("window.__voix && window.__voix.actif"):
            ui.notify("Astuce : active la voix (bouton en haut) pour que Jarvis réponde à voix haute.", type="info")
        resultat = await ui.run_javascript("window.__convDemarrer()")
        if resultat in ("ok", "deja"):
            etat_conv["actif"] = True
            bouton_conv.text = "Arrêter la conversation"
            bouton_conv.props("icon=mic_off color=negative")
            ui.notify("Je t'écoute… parle quand tu veux.", type="positive")
        else:
            raisons = {
                "non_supporte": "Ce navigateur ne sait pas écouter en continu. Utilise Chrome, Edge ou Safari.",
                "non_securise": "Le micro demande une adresse sécurisée : il marche sur l'ordinateur (localhost) mais pas en http depuis le téléphone.",
            }
            ui.notify(raisons.get(resultat, "Le micro n'a pas pu démarrer."), type="warning")

    micro_accepte = {"ok": False}

    async def ecouter():
        if not micro_accepte["ok"]:
            if not await _valide(
                "Parler à Jarvis",
                "Ton navigateur va te demander l'accès au micro. La reconnaissance vocale est faite par ton navigateur (Chrome, Edge ou Safari) : "
                "il peut envoyer ta voix au service vocal de son éditeur. Jarvis lui-même n'enregistre rien.",
                "Parler",
            ):
                return
            micro_accepte["ok"] = True
        ui.notify("Je t'écoute…", type="info")
        r = await ui.run_javascript("window.__ecouter()", timeout=40)
        if r and r.get("texte"):
            champ.value = r["texte"]
            await demander()
        else:
            raisons = {
                "non_supporte": "Ce navigateur ne sait pas écouter. Utilise Chrome, Edge ou Safari, ou tape ta question.",
                "non_securise": "Le micro demande une adresse sécurisée : il marche sur l'ordinateur (localhost) mais pas sur http://adresse-du-PC depuis le téléphone. Tape ta question, ou utilise le clavier vocal du téléphone.",
                "not-allowed": "Le micro est refusé : autorise-le dans les réglages du site de ton navigateur.",
                "aucun": "Je n'ai rien entendu. Réessaie.",
            }
            ui.notify(raisons.get((r or {}).get("erreur"), "Le micro n'a pas fonctionné. Tape ta question."), type="warning")

    with ui.row().classes("w-full items-center no-wrap"):
        champ = ui.input(placeholder="Ex. : quel est le tarif pour une toiture ?").classes("grow").props("outlined dense").on("keydown.enter", demander)
        ui.button(icon="mic", on_click=ecouter).props("round color=secondary").tooltip("Parler à Jarvis (micro)")
        ui.button(icon="send", on_click=demander).props("round color=primary").tooltip("Demander")
    bouton_conv = ui.button("Démarrer la conversation vocale", icon="mic", on_click=basculer_conversation).props("color=primary no-caps").classes("w-full mt-2")
    ui.button("Télécharger l'application sur mon téléphone", icon="download", on_click=_installer_ecran_accueil).props("color=orange no-caps").classes("w-full")
    zones.bandeau_alertes(reglages, local)

    async def init_conv():
        if await ui.run_javascript("!!(window.__conv && window.__conv.actif)"):
            etat_conv["actif"] = True
            bouton_conv.text = "Arrêter la conversation"
            bouton_conv.props("icon=mic_off color=negative")

    async def annoncer():
        alertes = zones.textes_alertes(reglages)
        if alertes and not await ui.run_javascript("(window.__alertesDites ? true : (window.__alertesDites = true, false))"):
            ui.notify(" ".join(alertes), type="warning", multi_line=True, close_button=True, timeout=12000)
            await _dire(" ".join(alertes), local)

    ui.timer(0.5, init_conv, once=True)
    ui.timer(2.0, annoncer, once=True)
    _zone_connexions(reglages, rafraichir)


def _zone_connexions(reglages: dict, rafraichir) -> None:
    ui.label("Connexions").classes("text-lg font-bold mt-4")
    ui.label("Tu connectes toi-même chaque service, avec le minimum d'autorisations. Jarvis ne peut ni envoyer, ni supprimer, ni partager.").classes("text-sm text-gray-600")
    services = [
        ("gmail", "Gmail", "mail", "Lire tes mails et leurs pièces jointes (lecture seule)"),
        ("agenda", "Agenda Google", "event", "Lire tes prochains rendez-vous (lecture seule)"),
    ]
    for cle, nom, icone, droit in services:
        with ui.card().classes("w-full").props("flat bordered"):
            with ui.row().classes("items-center w-full justify-between no-wrap"):
                with ui.column().classes("gap-0"):
                    ui.label(nom).classes("font-bold")
                    ui.label(droit).classes("text-xs text-gray-600")
                if google_acces.jeton_present(cle):
                    ui.badge("Connecté", color="positive")

                    async def retirer(c=cle, n=nom):
                        if await _valide(f"Déconnecter {n}", "Le jeton sera supprimé de cet ordinateur. Tu pourras te reconnecter quand tu veux.", "Oui, déconnecter"):
                            google_acces.deconnecter(c)
                            ui.notify("Jeton supprimé de cet ordinateur.", type="info")
                            rafraichir()

                    ui.button(icon="link_off", on_click=retirer).props("flat round dense").tooltip("Déconnecter")
                else:

                    async def connecter(c=cle, n=nom, d=droit):
                        await _connecter_google(c, n, d, rafraichir)

                    ui.button("Connecter", icon="login", on_click=connecter).props("color=primary dense no-caps")
            if google_acces.jeton_present(cle) and cle == "agenda":
                _liste_rdv("Prochains rendez-vous Google", agenda.evenements_google)

    _zone_drives(reglages, rafraichir)

    with ui.card().classes("w-full").props("flat bordered"):
        with ui.row().classes("items-center w-full justify-between no-wrap"):
            with ui.column().classes("gap-0"):
                ui.label("Calendly").classes("font-bold")
                ui.label("Lire tes prochains rendez-vous (lecture seule, avec ton jeton personnel Calendly)").classes("text-xs text-gray-600")
            if agenda.calendly_present():
                ui.badge("Connecté", color="positive")

                async def retirer_calendly():
                    if await _valide("Déconnecter Calendly", "Le jeton sera supprimé de cet ordinateur.", "Oui, déconnecter"):
                        agenda.calendly_retirer()
                        rafraichir()

                ui.button(icon="link_off", on_click=retirer_calendly).props("flat round dense").tooltip("Déconnecter")
            else:

                async def connecter_calendly():
                    with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
                        ui.label("Connecter Calendly").classes("text-lg font-bold")
                        ui.markdown(
                            "Dans Calendly : **Intégrations › API et webhooks › Jetons d'accès personnels**, crée un jeton et colle-le ici.\n\n"
                            "Il est rangé dans le coffre sécurisé de Windows (jamais dans un fichier) et sert à **lire** tes rendez-vous."
                        )
                        jeton = ui.input("Jeton personnel Calendly", password=True, password_toggle_button=True).classes("w-full")
                        with ui.row().classes("justify-end w-full"):
                            ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                            ui.button("Enregistrer", on_click=lambda: fenetre.submit(jeton.value)).props("color=primary no-caps")
                    valeur = await fenetre
                    if not valeur:
                        return
                    try:
                        agenda.calendly_enregistrer(valeur)
                        await run.io_bound(agenda.rendez_vous_calendly, 1)  # vérifie que le jeton fonctionne
                        ui.notify("Calendly est connecté.", type="positive")
                    except Exception as erreur:
                        agenda.calendly_retirer()
                        ui.notify(f"Jeton refusé ({type(erreur).__name__}). Vérifie-le et réessaie.", type="negative")
                    rafraichir()

                ui.button("Connecter", icon="login", on_click=connecter_calendly).props("color=primary dense no-caps")
        if agenda.calendly_present():
            _liste_rdv("Prochains rendez-vous Calendly", agenda.rendez_vous_calendly)

    activer = bool(reglages.get("rangement_automatique_drive"))

    async def basculer(e):
        if e.value and not await _valide(
            "Activer le rangement automatique", "Jarvis copiera automatiquement tes nouveaux devis, factures et photos dans TON Drive (un seul dossier dédié). Rien n'est supprimé. Tu peux désactiver quand tu veux.", "Activer"
        ):
            interrupteur.value = False
            return
        ecrire_valeur("rangement_automatique_drive", bool(e.value))

    interrupteur = ui.switch("Ranger automatiquement mes devis et factures dans mon Drive", value=activer, on_change=basculer)
    if not _drive_connecte():
        ui.label("Connecte d'abord un Google Drive pour que le rangement automatique fonctionne.").classes("text-sm text-orange-700")


def _drive_connecte() -> bool:
    return any(d["connecte"] for d in drives.lister(charger_reglages()))


def _zone_drives(reglages: dict, rafraichir) -> None:
    """Plusieurs Drive Google : chacun a son jeton ; Jarvis passe au suivant quand l'un est plein."""
    with ui.card().classes("w-full").props("flat bordered"):
        ui.label("Google Drive").classes("font-bold")
        ui.label("Écrire seulement dans le dossier que Jarvis crée (aucun autre fichier visible). Ajoute plusieurs Drive : quand l'un est plein, Jarvis passe au suivant.").classes("text-xs text-gray-600")
        for d in drives.lister(reglages):
            with ui.row().classes("items-center w-full justify-between no-wrap"):
                ui.label(d["nom"]).classes("grow")

                async def renommer(did=d["id"], ancien=d["nom"]):
                    nom = await _saisie("Renommer ce Drive", "Nom", ancien, "Renommer")
                    if nom:
                        drives.renommer(reglages, did, nom)
                        rafraichir()

                ui.button(icon="edit", on_click=renommer).props("flat round dense").tooltip("Renommer")
                if d["connecte"]:
                    ui.badge("Connecté", color="positive")

                    async def retirer(did=d["id"], nom=d["nom"]):
                        if await _valide(f"Retirer « {nom} »", "Jarvis n'utilisera plus ce Drive et son jeton est effacé de cet ordinateur. Aucun fichier n'est supprimé dans le Drive.", "Oui, retirer"):
                            drives.retirer(reglages, did)
                            rafraichir()

                    ui.button(icon="link_off", on_click=retirer).props("flat round dense").tooltip("Retirer ce Drive")
                else:

                    async def connecter(did=d["id"], nom=d["nom"]):
                        await _connecter_google(did, nom, "Écrire seulement dans les fichiers que Jarvis crée", rafraichir)

                    ui.button("Connecter", icon="login", on_click=connecter).props("color=primary dense no-caps")

        async def ajouter():
            nom = await _saisie("Ajouter un Drive", "Nom (ex. Drive du bureau)", "", "Ajouter")
            if nom:
                drives.ajouter(reglages, nom)
                rafraichir()

        ui.button("Ajouter un Drive", icon="add_to_drive", on_click=ajouter).props("flat no-caps")


def _liste_rdv(titre: str, source) -> None:
    zone = ui.column().classes("gap-0 w-full")

    async def charger():
        try:
            rdv = await run.io_bound(source)
        except Exception as e:
            with zone:
                ui.label(f"Lecture impossible : {type(e).__name__}").classes("text-sm text-orange-700")
            return
        with zone:
            ui.label(titre).classes("text-sm font-bold mt-2")
            for r in rdv or []:
                ui.label(f"{r['debut'][:16].replace('T', ' ')} · {r['titre']}").classes("text-sm")
            if not rdv:
                ui.label("Aucun rendez-vous à venir.").classes("text-sm text-gray-600")

    ui.timer(0.3, charger, once=True)


async def _connecter_google(service: str, nom: str, droit: str, rafraichir) -> None:
    """Connecte un service Google. Première fois : assistant pas à pas. Ensuite : simple confirmation puis fenêtre Google."""
    r = charger_reglages()
    base = service.split(":")[0]
    fichier = Path(r["fichier_client_google"]).exists()
    deja = any(google_acces.jeton_present(x["id"]) for x in drives.lister(r) if x["id"].split(":")[0] == base) if base == "drive" else google_acces.jeton_present(base)
    if fichier and deja:
        if not await _valide(f"Connecter « {nom} »", f"La fenêtre de Google va s'ouvrir. Choisis ton compte et clique « Autoriser ».\n\nDroit demandé : {droit}.", "Continuer vers Google"):
            return
        await _lancer_connexion(r, service, nom, rafraichir)
        return
    await _assistant(r, service, nom, fichier, deja, rafraichir)


async def _lancer_connexion(r: dict, service: str, nom: str, rafraichir) -> bool:
    ui.notify("Choisis ton compte dans la fenêtre Google…", type="info")
    try:
        await run.io_bound(google_acces.connecter, r, service)
    except Exception as erreur:
        ui.notify(f"Connexion impossible ({type(erreur).__name__}). Réessaie.", type="negative")
        return False
    ui.notify(f"{nom} est connecté.", type="positive")
    rafraichir()
    return True


async def _assistant(r: dict, service: str, nom: str, fichier: bool, deja: bool, rafraichir) -> None:
    """Assistant : un bouton « Ouvrir Google », un bouton « Suivant » à chaque étape, puis le dépôt du fichier et la connexion."""
    liste = assistant_google.etapes(service, fichier, deja)
    etat = {"i": 0}
    with ui.dialog().props("persistent") as fenetre, ui.card().classes("w-full max-w-md"):

        @ui.refreshable
        def corps():
            e = liste[etat["i"]]
            ui.label(f"Étape {etat['i'] + 1} sur {len(liste)}").classes("text-xs text-gray-500")
            ui.linear_progress(value=(etat["i"] + 1) / len(liste), show_value=False).props("rounded size=8px")
            ui.label(e["titre"]).classes("text-lg font-bold mt-2")
            ui.label(e["texte"]).classes("text-base")
            if e.get("url"):
                ui.button("Ouvrir Google", icon="open_in_new", on_click=lambda u=e["url"]: ui.navigate.to(u, new_tab=True)).props("color=primary no-caps").classes("mt-2")
            if e.get("depot"):

                async def chercher():
                    trouve = assistant_google.chercher_dans_telechargements()
                    if not trouve:
                        ui.notify("Je ne trouve pas ton fichier. Dépose-le avec le bouton en dessous.", type="warning")
                        return
                    assistant_google.ranger_fichier(charger_reglages(), trouve)
                    ui.notify("Fichier trouvé et rangé.", type="positive")
                    suivant()

                async def depose(ev):
                    chemin = await _recevoir(ev, "jarvis-cle-")
                    try:
                        assistant_google.ranger_fichier(charger_reglages(), chemin)
                    except ValueError as erreur:
                        ui.notify(str(erreur), type="warning")
                        return
                    finally:
                        chemin.unlink(missing_ok=True)
                    ui.notify("Fichier rangé.", type="positive")
                    suivant()

                ui.button("Chercher mon fichier", icon="search", on_click=chercher).props("color=primary no-caps").classes("mt-2")
                ui.upload(label="Déposer mon fichier", auto_upload=True, on_upload=depose).props('accept=".json" flat bordered').classes("w-full")
            with ui.row().classes("justify-between w-full mt-3"):
                with ui.row().classes("gap-1"):
                    ui.button("Fermer", on_click=fenetre.close).props("flat no-caps")
                    if etat["i"] > 0:
                        ui.button("Retour", on_click=lambda: (etat.update(i=etat["i"] - 1), corps.refresh())).props("flat no-caps")
                if e.get("connecter"):

                    async def connecter_final():
                        if await _lancer_connexion(charger_reglages(), service, nom, rafraichir):
                            fenetre.close()

                    ui.button("Connecter", icon="login", on_click=connecter_final).props("color=positive no-caps")
                elif not e.get("depot"):
                    ui.button("Suivant", icon="arrow_forward", on_click=lambda: suivant()).props("color=primary no-caps")

        def suivant():
            if etat["i"] < len(liste) - 1:
                etat["i"] += 1
                corps.refresh()

        corps()
    fenetre.open()


# ───────────────────────────── Chantiers ─────────────────────────────
async def _rangement_auto(reglages: dict, chantier: Path, role: str, fichier: Path) -> None:
    """Rangement automatique dans le Drive : seulement si Drive est connecté ET si l'utilisateur a activé l'option (c'est sa validation)."""
    if not (reglages.get("rangement_automatique_drive") and _drive_connecte() and fichier.exists()):
        return
    try:
        from . import drive

        await run.io_bound(drive.envoyer_fichier, reglages, chantier, dossiers.nom_role(reglages, role), fichier)
        ui.notify("Rangé aussi dans ton Drive.", type="positive")
    except Exception as e:
        ui.notify(f"Le rangement dans le Drive a échoué ({type(e).__name__}). Le dossier reste bien sur ton ordinateur.", type="warning")


def _zone_depot(reglages: dict, rafraichir) -> None:
    ui.label("Lire un devis ou un papier reçu").classes("text-lg font-bold")
    ui.label("PDF ou photo : Jarvis lit le montant, la TVA, l'adresse et les infos clés, tu vérifies et corriges. La lecture se fait sur cet ordinateur, rien n'est envoyé ailleurs.").classes("text-sm text-gray-600")
    type_doc = ui.radio({"devis": "C'est un devis (nouveau chantier)", "facture": "C'est une facture (pour un chantier existant)"}, value="devis").props("inline")
    zone = ui.column().classes("w-full")

    async def recu(e):
        chemin = await _recevoir(e, "jarvis-depot-")
        ui.notify("Lecture en cours…", type="info")
        zone.clear()
        try:
            from .lecture import lire_document

            devis = extraire_devis(await run.io_bound(lire_document, chemin, reglages["langue_ocr"]))
        except Exception as erreur:
            ui.notify(f"Lecture impossible ({type(erreur).__name__}). Vérifie que le fichier est bien un PDF ou une photo lisible.", type="negative")
            return
        with zone:
            _fiche_lecture(reglages, devis, chemin, type_doc.value, rafraichir)

    ui.upload(label="Touche ici pour choisir un fichier (PDF, JPG, PNG)", auto_upload=True, on_upload=recu, max_file_size=30_000_000).props(f'accept="{EXTENSIONS_DEPOT}" flat bordered').classes("w-full")


def _fiche_lecture(reglages: dict, devis: Devis, chemin: Path, type_doc: str, rafraichir) -> None:
    """Résultat de la lecture : champs modifiables, puis création du dossier (devis) ou rangement de la facture, après validation."""
    manque = champs_manquants(devis)
    with ui.card().classes("w-full"):
        ui.label("Ce que Jarvis a trouvé (vérifie et corrige)").classes("font-bold")
        if manque:
            ui.label("À compléter : " + ", ".join(manque)).classes("text-orange-700 text-sm")
        champs = {}
        for cle, nom in (("numero", "Numéro"), ("date_devis", "Date (AAAA-MM-JJ)"), ("client", "Client"), ("client_adresse", "Adresse du client"), ("chantier_adresse", "Adresse du chantier"), ("total_ht", "Total HT (€)"), ("tva", "TVA (€)"), ("total_ttc", "Total TTC (€)")):
            valeur = getattr(devis, cle)
            champs[cle] = ui.input(nom, value="" if valeur is None else str(valeur)).classes("w-full")
        ui.label("Coordonnées lues : " + (", ".join(devis.emails + devis.telephones) or "aucune")).classes("text-sm text-gray-600")

        if type_doc == "devis":
            titre = ui.input("Titre du chantier (facultatif)").classes("w-full")

            async def creer():
                try:
                    for cle in ("total_ht", "tva", "total_ttc"):
                        texte = champs[cle].value.replace(",", ".").replace(" ", "")
                        setattr(devis, cle, float(texte) if texte else None)
                except ValueError:
                    ui.notify("Un montant n'est pas un nombre : corrige-le avant de continuer.", type="warning")
                    return
                for cle in ("numero", "date_devis", "client", "client_adresse", "chantier_adresse"):
                    setattr(devis, cle, champs[cle].value.strip() or None)
                if not await _valide("Créer le dossier du chantier", f"Jarvis va créer un dossier pour « {devis.client or 'Client'} » dans {reglages['dossier_des_chantiers']}.", "Créer le dossier"):
                    return
                dossier = dossiers.creer_dossier(reglages, devis, chemin, titre.value.strip() or None)
                ui.notify(f"Dossier créé : {dossier.name}", type="positive")
                await _rangement_auto(reglages, dossier, "devis", dossier / dossiers.nom_role(reglages, "devis") / chemin.name)
                rafraichir()

            ui.button("Créer le dossier de ce chantier", icon="create_new_folder", on_click=creer).props("color=primary no-caps")
        else:
            liste = dossiers.lister_chantiers(reglages)
            if not liste:
                ui.label("Aucun chantier pour le moment : dépose d'abord un devis.").classes("text-sm")
                return
            choix = ui.select({str(p): p.name for p in liste}, label="Chantier concerné", value=str(liste[0])).classes("w-full")

            async def ranger():
                chantier = Path(choix.value)
                sous = dossiers.nom_role(reglages, "factures")
                if not await _valide("Ranger la facture", f"Copier cette facture dans « {chantier.name} », dossier « {sous} » ?", "Ranger"):
                    return
                destination = dossiers.ajouter_fichier(reglages, chantier, sous, chemin)
                ui.notify("Facture rangée.", type="positive")
                await _rangement_auto(reglages, chantier, "factures", destination)
                rafraichir()

            ui.button("Ranger cette facture", icon="receipt_long", on_click=ranger).props("color=primary no-caps")


# ───────────────────────────── Rangement ─────────────────────────────
def _zone_rangement(reglages: dict, rafraichir) -> None:
    ui.label("Rangement : les dossiers de chaque chantier").classes("text-lg font-bold")
    ui.label("Renomme un dossier avec le crayon, ou ajoute-en autant que tu veux. Les noms sont gardés dans reglages.yaml. Rien n'est supprimé.").classes("text-sm text-gray-600")
    noms: list[str] = list(reglages["sous_dossiers"])
    roles = {0: "reçoit les devis", 1: "photos AVANT", 2: "photos APRÈS", 3: "reçoit les factures"}
    for i, nom in enumerate(noms):
        with ui.row().classes("items-center w-full justify-between border rounded p-2 no-wrap"):
            ui.icon("folder").classes("text-xl")
            ui.label(nom).classes("grow")
            if i in roles:
                ui.badge(roles[i], color="grey")

            async def renommer(ancien=nom, rang=i):
                saisie = await _saisie("Renommer le dossier", "Nouveau nom", ancien, "Renommer")
                if not saisie:
                    return
                nouveau = dossiers.nom_sur(saisie)
                if nouveau == ancien:
                    return
                if nouveau in noms:
                    ui.notify("Ce nom existe déjà.", type="warning")
                    return
                n = len(dossiers.lister_chantiers(reglages))
                if not await _valide("Renommer", f"Renommer « {ancien} » en « {nouveau} » ?\nCela renomme aussi le dossier dans tes {n} chantier(s) existant(s). Rien n'est supprimé.", "Renommer"):
                    return
                dossiers.renommer_sous_dossier(reglages, ancien, nouveau)
                nouvelle = list(noms)
                nouvelle[rang] = nouveau
                ecrire_liste("sous_dossiers", nouvelle)
                ui.notify("Dossier renommé.", type="positive")
                rafraichir()

            ui.button(icon="edit", on_click=renommer).props("flat round dense").tooltip("Renommer")

    async def ajouter():
        saisie = await _saisie("Ajouter un dossier", "Nom du dossier", "", "Ajouter")
        if not saisie:
            return
        nouveau = dossiers.nom_sur(saisie)
        if nouveau in noms:
            ui.notify("Ce nom existe déjà.", type="warning")
            return
        ecrire_liste("sous_dossiers", noms + [nouveau])
        dossiers.ajouter_sous_dossier(reglages, nouveau)
        ui.notify("Dossier ajouté.", type="positive")
        rafraichir()

    ui.button("Ajouter un dossier", icon="create_new_folder", on_click=ajouter).props("color=primary no-caps")


# ───────────────────────────── Contacts et Entreprise ─────────────────────────────
def _champs_fiche(fiche: dict, valeurs: dict, donnees: dict, sauver, rafraichir, libelles_gauche: dict) -> None:
    """Champs de base (libellé renommable au crayon) puis cases personnalisées (libellé renommable, supprimables après validation)."""
    for cle, libelle in libelles_gauche.items():
        with ui.row().classes("items-center w-full no-wrap gap-1"):
            champ = ui.textarea(libelle, value=valeurs.get(cle, ""), on_change=lambda e, k=cle: (valeurs.__setitem__(k, e.value), sauver())).props("autogrow dense outlined").classes("grow")

            async def renommer(k=cle, ancien=libelle):
                nom = await _saisie("Renommer ce champ", "Nouveau nom", ancien, "Renommer")
                if nom:
                    contacts.renommer_libelle(donnees, k, nom)
                    sauver()
                    rafraichir()

            ui.button(icon="edit", on_click=renommer).props("flat round dense").tooltip("Renommer ce champ")
    for cid, extra in list(fiche.get("extras", {}).items()):
        with ui.row().classes("items-center w-full no-wrap gap-1"):
            ui.textarea(extra["libelle"], value=extra["valeur"], on_change=lambda e, x=extra: (x.__setitem__("valeur", e.value), sauver())).props("autogrow dense outlined").classes("grow")

            async def renommer_case(c=cid, ancien=extra["libelle"]):
                nom = await _saisie("Renommer cette case", "Nouveau nom", ancien, "Renommer")
                if nom:
                    contacts.renommer_case(fiche, c, nom)
                    sauver()
                    rafraichir()

            async def retirer_case(c=cid, nom=extra["libelle"]):
                if await _valide("Supprimer cette case", f"Supprimer la case « {nom} » et son contenu de cette fiche ?", "Oui, supprimer"):
                    contacts.retirer_case(fiche, c)
                    sauver()
                    rafraichir()

            ui.button(icon="edit", on_click=renommer_case).props("flat round dense").tooltip("Renommer cette case")
            ui.button(icon="delete_outline", on_click=retirer_case).props("flat round dense").tooltip("Supprimer cette case")

    async def ajouter_case():
        nom = await _saisie("Ajouter une case", "Nom de la case (ex. Code portail)", "", "Ajouter")
        if nom:
            contacts.ajouter_case(fiche, nom)
            sauver()
            rafraichir()

    ui.button("Ajouter une case", icon="add", on_click=ajouter_case).props("flat dense no-caps")


def _zone_contacts(reglages: dict, rafraichir) -> None:
    ui.label("Contacts").classes("text-lg font-bold")
    ui.label("Clients, collaborateurs et autres contacts, reliés à tes chantiers. Tout reste sur cet ordinateur et se modifie quand tu veux.").classes("text-sm text-gray-600")
    d = contacts.charger_contacts(reglages)
    chantiers = {p.name: p.name for p in dossiers.lister_chantiers(reglages)}
    recherche = ui.input(placeholder="Rechercher un contact").props("outlined dense clearable").classes("w-full")
    zone = ui.column().classes("w-full")

    def sauver():
        contacts.sauver_contacts(reglages, d)

    @ui.refreshable
    def liste():
        trouves = contacts.rechercher(d, recherche.value or "")
        for type_, titre in d["types"].items():
            with ui.row().classes("items-center gap-1 mt-2"):
                ui.label(titre).classes("font-bold")

                async def renommer_type(t=type_, ancien=titre):
                    nom = await _saisie("Renommer la rubrique", "Nouveau nom", ancien, "Renommer")
                    if nom:
                        d["types"][t] = nom
                        sauver()
                        liste.refresh()

                ui.button(icon="edit", on_click=renommer_type).props("flat round dense size=sm").tooltip("Renommer la rubrique")
            for fiche in [c for c in trouves if c["type"] == type_]:
                nom = fiche["valeurs"].get("nom") or "(sans nom)"
                with ui.expansion(nom, icon="person").classes("w-full border rounded"):
                    _champs_fiche(fiche, fiche["valeurs"], d, sauver, liste.refresh, d["libelles"])
                    ui.select(chantiers, label="Chantiers reliés", multiple=True, value=[c for c in fiche.get("chantiers", []) if c in chantiers], on_change=lambda e, f=fiche: (f.__setitem__("chantiers", list(e.value)), sauver())).props("use-chips").classes("w-full")

                    async def retirer(f=fiche, n=nom):
                        if await _valide("Supprimer ce contact", f"Supprimer la fiche de « {n} » ? Les chantiers ne sont pas touchés.", "Oui, supprimer"):
                            contacts.retirer_contact(reglages, f["id"])
                            d["contacts"] = [c for c in d["contacts"] if c["id"] != f["id"]]
                            liste.refresh()

                    ui.button("Supprimer ce contact", icon="delete_outline", on_click=retirer).props("flat dense no-caps color=negative")
            if not any(c["type"] == type_ for c in trouves):
                ui.label("Aucune fiche.").classes("text-xs text-gray-500")

    recherche.on_value_change(lambda _e: liste.refresh())
    with zone:
        liste()

    async def ajouter():
        with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
            ui.label("Ajouter un contact").classes("text-lg font-bold")
            type_ = ui.select(d["types"], value="client", label="Rubrique").classes("w-full")
            nom = ui.input(d["libelles"]["nom"]).classes("w-full")
            with ui.row().classes("justify-end w-full"):
                ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                ui.button("Ajouter", on_click=lambda: fenetre.submit((type_.value, nom.value))).props("color=primary no-caps")
        res = await fenetre
        if res and res[1].strip():
            contacts.ajouter_contact(reglages, res[0], res[1].strip())
            rafraichir()

    ui.button("Ajouter un contact", icon="person_add", on_click=ajouter).props("color=primary no-caps")


def _zone_entreprise(reglages: dict, rafraichir) -> None:
    ui.label("Mon entreprise").classes("text-lg font-bold")
    ui.label("Ces informations servent en haut de tes devis (PDF). Elles restent sur cet ordinateur.").classes("text-sm text-gray-600")
    zones.bouton_logo(reglages, rafraichir)
    d = contacts.charger_entreprise(reglages)
    _champs_fiche(d, d["valeurs"], d, lambda: contacts.sauver_entreprise(reglages, d), rafraichir, d["libelles"])


def charger_comptabilite_vehicules(reglages: dict) -> list[str]:
    return list(comptabilite.charger(reglages)["vehicules"])


# ───────────────────────────── Comptabilité ─────────────────────────────
def _zone_comptabilite(reglages: dict, rafraichir) -> None:
    import datetime as dt

    ui.label("Dépenses et entrées (comptabilité)").classes("text-lg font-bold")
    ui.label("Entrées et dépenses mois par mois, solde, factures clients à payer et TVA récupérable sur tes achats. Tout reste sur cet ordinateur.").classes("text-sm text-gray-600")
    ui.label(comptabilite.RAPPEL_JUSTIFICATIFS).classes("text-sm font-bold text-orange-800 border border-orange-300 rounded p-2 bg-orange-50")
    mois = ui.input("Mois (AAAA-MM)", value=dt.date.today().strftime("%Y-%m")).classes("w-full").props("dense")
    zone = ui.column().classes("w-full")

    @ui.refreshable
    def bilan():
        m = (mois.value or "").strip()
        try:
            r = comptabilite.resume_mois(reglages, m)
        except Exception:
            ui.label("Écris le mois comme 2026-03.").classes("text-orange-700")
            return
        with ui.card().classes("w-full"):
            ui.label(f"Mois {m}").classes("font-bold")
            ui.label(f"Entrées : {devis_prepare.eur(r['entrees'])}   ·   Dépenses : {devis_prepare.eur(r['depenses'])}   ·   Solde du mois : {devis_prepare.eur(r['solde'])}")
            ui.label(f"Solde total : {devis_prepare.eur(comptabilite.solde_total(reglages))}").classes("text-sm text-gray-700")
            ui.label(f"TVA collectée : {devis_prepare.eur(r['tva_collectee'])}   ·   TVA récupérable sur les achats justifiés : {devis_prepare.eur(r['tva_recuperable'])}").classes("text-sm")
            if r["sans_justificatif"]:
                ui.label(f"⚠ {len(r['sans_justificatif'])} dépense(s) sans justificatif : TVA à justifier {devis_prepare.eur(r['tva_a_justifier'])} (pas récupérable tant qu'il manque la facture).").classes("text-sm text-orange-700")
            ui.label("Indicatif : fais valider ces chiffres par ton comptable.").classes("text-xs text-gray-500")
        zones.bloc_couts(reglages, m, rafraichir)
        for e in comptabilite.ecritures_du_mois(reglages, m):
            with ui.row().classes("items-center w-full justify-between border rounded p-2 no-wrap"):
                ui.label(f"{e['date']} · {'＋' if e['sens'] == 'entree' else '－'} {devis_prepare.eur(e['montant_ttc'])} · {e['libelle']}" + (f" ({e['tiers']})" if e["tiers"] else "")).classes("grow text-sm")
                if e["sens"] == "depense":
                    if e["justificatif"]:
                        ui.badge("justificatif ✓", color="positive")
                    else:

                        async def joindre_fichier(ev, eid=e["id"]):
                            chemin = await _recevoir(ev, "jarvis-justif-")
                            comptabilite.ajouter_justificatif(reglages, eid, chemin)
                            ui.notify("Justificatif rangé.", type="positive")
                            rafraichir()

                        ui.upload(label="Ajouter le justificatif", auto_upload=True, on_upload=joindre_fichier).props('accept=".pdf,.jpg,.jpeg,.png" flat bordered dense').classes("w-48")

                async def retirer(eid=e["id"], lib=e["libelle"]):
                    if await _valide("Retirer cette ligne", f"Retirer « {lib} » de la liste ? Le fichier justificatif, s'il existe, reste sur ton ordinateur.", "Retirer"):
                        comptabilite.retirer_ecriture(reglages, eid)
                        rafraichir()

                ui.button(icon="delete_outline", on_click=retirer).props("flat round dense").tooltip("Retirer de la liste")

    with zone:
        bilan()
    mois.on_value_change(lambda _e: bilan.refresh())

    async def ajouter():
        with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
            ui.label("Ajouter une entrée ou une dépense").classes("text-lg font-bold")
            sens = ui.toggle({"entree": "Entrée", "depense": "Dépense"}, value="depense")
            date = ui.input("Date (AAAA-MM-JJ)", value=dt.date.today().isoformat()).classes("w-full")
            libelle = ui.input("Libellé (ex. Achat de tuiles)").classes("w-full")
            montant = ui.number("Montant TTC (€)", min=0, format="%.2f").classes("w-full")
            taux = ui.select({str(t): f"{t} %" for t in comptabilite.TAUX_TVA}, value="20.0", label="Taux de TVA").classes("w-full")
            tiers = ui.input("Fournisseur ou client").classes("w-full")
            categorie = ui.select(["", *comptabilite.CATEGORIES_VEHICULE, "Matériel", "Sous-traitance", "Formation", "Ventes"], value="", label="Catégorie (ex. Gasoil)").classes("w-full")
            vehicule = ui.select(["", *charger_comptabilite_vehicules(reglages)], value="", label="Véhicule concerné (gasoil, entretien…)", with_input=True, new_value_mode="add-unique").classes("w-full")
            with ui.row().classes("justify-end w-full"):
                ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                ui.button("Enregistrer", on_click=lambda: fenetre.submit((sens.value, date.value, libelle.value, montant.value, taux.value, tiers.value, categorie.value or "", vehicule.value or ""))).props("color=primary no-caps")
        res = await fenetre
        if not res:
            return
        try:
            comptabilite.ajouter_ecriture(reglages, res[1].strip(), res[0], res[2] or "Sans libellé", float(res[3] or 0), float(res[4]), categorie=res[6], tiers=res[5] or "", vehicule=res[7])
            if res[7]:
                comptabilite.ajouter_vehicule(reglages, res[7])
        except ValueError as erreur:
            ui.notify(f"Vérifie la ligne : {erreur}", type="warning")
            return
        ui.notify("Ligne enregistrée.", type="positive")
        rafraichir()

    ui.button("Ajouter une entrée ou une dépense", icon="add", on_click=ajouter).props("color=primary no-caps")

    ui.separator().classes("my-3")
    ui.label("Factures clients à payer").classes("font-bold")
    for f in comptabilite.a_payer(reglages):
        with ui.row().classes("items-center w-full justify-between border rounded p-2 no-wrap"):
            ui.label(f"{f['client']} · facture {f['numero']} · {devis_prepare.eur(f['montant_ttc'])} · échéance {f['echeance']}" + (f" · EN RETARD de {f['retard_jours']} jours" if f["retard_jours"] else "")).classes("grow text-sm" + (" text-red-700" if f["retard_jours"] else ""))

            async def payee(fid=f["id"], num=f["numero"]):
                if await _valide("Facture payée", f"Marquer la facture {num} comme payée ? Une entrée du même montant sera ajoutée à ta comptabilité.", "Oui, elle est payée"):
                    comptabilite.marquer_payee(reglages, fid)
                    rafraichir()

            ui.button("Payée", icon="check", on_click=payee).props("flat dense no-caps color=positive")
    if not comptabilite.a_payer(reglages):
        ui.label("Aucune facture en attente.").classes("text-sm text-gray-600")

    async def nouvelle_facture():
        with ui.dialog() as fenetre, ui.card().classes("w-full max-w-md"):
            ui.label("Facture client à payer").classes("text-lg font-bold")
            client = ui.input("Client").classes("w-full")
            numero = ui.input("Numéro de facture").classes("w-full")
            montant = ui.number("Montant TTC (€)", min=0, format="%.2f").classes("w-full")
            date = ui.input("Date de la facture (AAAA-MM-JJ)", value=dt.date.today().isoformat()).classes("w-full")
            echeance = ui.input("Échéance (AAAA-MM-JJ)", value=(dt.date.today() + dt.timedelta(days=30)).isoformat()).classes("w-full")
            with ui.row().classes("justify-end w-full"):
                ui.button("Annuler", on_click=lambda: fenetre.submit(None)).props("flat no-caps")
                ui.button("Enregistrer", on_click=lambda: fenetre.submit((client.value, numero.value, montant.value, date.value, echeance.value))).props("color=primary no-caps")
        res = await fenetre
        if not res:
            return
        try:
            comptabilite.ajouter_facture(reglages, res[0] or "Client", res[1] or "sans numéro", float(res[2] or 0), res[3].strip(), res[4].strip())
        except ValueError as erreur:
            ui.notify(f"Vérifie la facture : {erreur}", type="warning")
            return
        rafraichir()

    ui.button("Ajouter une facture à payer", icon="receipt_long", on_click=nouvelle_facture).props("flat no-caps")


# ───────────────────────────── Employés ─────────────────────────────
# ───────────────────────────── Former mon Jarvis ─────────────────────────────
def _zone_formation(reglages: dict, rafraichir) -> None:
    ui.label("Former mon Jarvis").classes("text-lg font-bold")
    ui.label(
        "Dépose tes documents : PDF, photos, textes, tarifs, devis types. Jarvis les garde dans une base sur cet ordinateur, "
        "s'en sert pour répondre, cite le document d'origine, et dit qu'il ne sait pas plutôt que d'inventer."
    ).classes("text-sm text-gray-600")

    async def recu(e):
        chemin = await _recevoir(e, "jarvis-formation-")
        ui.notify(f"Lecture de « {chemin.name} »…", type="info")
        try:
            n = await run.io_bound(connaissances.ajouter, reglages, chemin)
            ui.notify(f"« {chemin.name} » ajouté : {n} passage(s) retenu(s).", type="positive")
        except Exception as erreur:
            ui.notify(f"Ajout impossible : {erreur if isinstance(erreur, ValueError) else type(erreur).__name__}", type="negative")
        rafraichir()

    zones.bloc_references(reglages, rafraichir)
    with ui.card().classes("w-full").props("flat bordered"):
        ui.label("Former mon Jarvis avec les données de mon entreprise").classes("font-bold")
        ui.markdown(
            "Remplis d'abord ces rubriques, chacune dans son onglet : **Entreprise**, **Équipe** (formations), **Contacts** (clients), **Chantiers** (devis, photos, suivi), "
            "**Matériel**, **Dépenses et entrées** (véhicules, paies). Puis clique ci-dessous : Jarvis les apprend (dans la mémoire de ce client seulement). Ensuite il sait répondre, par exemple : « qui travaille sur le chantier "
            "Dupont ? », « quel est le montant du devis de Mme Martin ? » ou « combien de TVA puis-je récupérer ce mois-ci ? ». Relance cette synchronisation après avoir ajouté des données."
        ).classes("text-sm")

        async def apprendre():
            if not await _valide("Mettre à jour la mémoire", "Jarvis va relire les données de ce client (entreprise, employés, contacts, chantiers, comptabilité) et remplacer ses anciens textes automatiques. Tes propres documents ne sont pas touchés.", "Mettre à jour"):
                return
            resultat = await run.io_bound(synchro_memoire.synchroniser, reglages)
            appris = [f"{r} ({n})" for r, n in resultat.items() if n]
            vides = [r for r, n in resultat.items() if not n]
            ui.notify("Appris : " + (", ".join(appris) or "rien pour le moment") + (f". À remplir : {', '.join(vides)}." if vides else "."), type="positive" if appris else "warning", multi_line=True)
            rafraichir()

        ui.button("Ajouter mes données à la mémoire de Jarvis", icon="psychology", on_click=apprendre).props("color=primary no-caps")
    ui.upload(label="Touche ici pour ajouter un document", auto_upload=True, multiple=True, on_upload=recu, max_file_size=40_000_000).props(f'accept="{EXTENSIONS_CONNAISSANCES}" flat bordered').classes("w-full")
    docs = connaissances.lister(reglages)
    if not docs:
        ui.label("Aucun document pour le moment : Jarvis répondra « je ne sais pas ».").classes("text-orange-700 text-sm")
    for d in docs:
        with ui.row().classes("items-center w-full justify-between border rounded p-2 no-wrap"):
            ui.icon("description")
            ui.label(f"{d['nom']} · {d['passages']} passage(s)").classes("grow")

            async def retirer(doc=d):
                if await _valide("Retirer ce document", f"Retirer « {doc['nom']} » de la base de Jarvis ? Seule la copie gardée par Jarvis est effacée, ton fichier d'origine n'est pas touché.", "Retirer"):
                    connaissances.retirer(reglages, doc["id"])
                    rafraichir()

            ui.button(icon="delete_outline", on_click=retirer).props("flat round dense").tooltip("Retirer de la base")


def _zone_aide(reglages: dict, local: bool) -> None:
    ui.markdown(
        "### Confidentialité\n"
        "- Tout est lu et traité **sur ton ordinateur** (docling pour les PDF, PaddleOCR pour les photos, une base SQLite pour tes documents).\n"
        "- Rien n'est envoyé à un serveur extérieur, sauf ce que tu valides : Google (Gmail, Drive, agenda), Calendly, et la voix Henri de Microsoft si tu l'actives.\n"
        "- Le journal ne contient **aucun contenu** (ni texte de devis, ni nom, ni adresse).\n"
        "- Rien n'est envoyé, supprimé ni partagé sans ta validation. Le bouton WhatsApp ouvre le message ; c'est toi qui envoies.\n"
        "- Aucun mot de passe ni jeton dans les fichiers : les jetons sont dans le coffre sécurisé de Windows, supprimables avec les boutons de déconnexion.\n\n"
        "### Utiliser Jarvis depuis ton téléphone\n"
        "Dans `reglages.yaml`, mets `acces_telephone: true`, relance Jarvis, puis ouvre sur ton téléphone (même Wi-Fi) l'adresse affichée par Jarvis et saisis le code à 6 chiffres.\n\n"
        "Jarvis est un outil d'organisation : il ne remplace ni un artisan, ni un comptable, ni un conseil juridique. Aucun gain n'est promis."
    )
    if local and reglages.get("acces_telephone"):
        ui.label(f"Adresse pour le téléphone : http://{_adresse_reseau()}:{reglages.get('port_interface', 8080)}  ·  Code d'accès : {CODE_ACCES}").classes("font-bold")


# ───────────────────────────── Pages ─────────────────────────────
def page_principale(request: Request) -> None:
    reglages = charger_reglages()
    local = _local(request)
    _tete_application()
    ui.colors(primary="#0f766e")
    if not local:
        if not reglages.get("acces_telephone"):
            ui.label("L'accès depuis un autre appareil est désactivé. Active « acces_telephone » dans reglages.yaml sur le PC.").classes("p-4")
            return
        if not app.storage.browser.get("acces_ok"):
            with ui.card().classes("absolute-center w-80"):
                ui.label("Code d'accès Jarvis").classes("text-lg font-bold")
                ui.label("Saisis le code à 6 chiffres affiché sur l'ordinateur.").classes("text-sm")
                saisie = ui.input("Code").props("inputmode=numeric maxlength=6").classes("w-full")

                def verifier():
                    if secrets.compare_digest(saisie.value.strip(), CODE_ACCES):
                        app.storage.browser["acces_ok"] = True
                        ui.navigate.reload()
                    else:
                        ui.notify("Code incorrect.", type="negative")

                ui.button("Entrer", on_click=verifier).props("color=primary").classes("w-full")
            return

    memoire = {"onglet": "Accueil"}  # l'onglet ouvert est gardé quand la page se rafraîchit (ex. après avoir créé un devis)

    @ui.refreshable
    def contenu() -> None:
        r = charger_reglages()
        with ui.tabs(value=memoire["onglet"], on_change=lambda e: memoire.update(onglet=e.value)).classes("w-full").props("dense scrollable") as onglets:
            t1 = ui.tab("Accueil", icon="home")
            t2 = ui.tab("Chantiers", icon="construction")
            t3 = ui.tab("Devis", icon="description")
            t4 = ui.tab("Rangement", icon="folder")
            t9 = ui.tab("Dépenses et entrées", icon="account_balance")
            t10 = ui.tab("Équipe", icon="badge")
            t11 = ui.tab("Matériel", icon="hardware")
            t7 = ui.tab("Contacts", icon="contacts")
            t8 = ui.tab("Entreprise", icon="business")
            t5 = ui.tab("Former mon Jarvis", icon="school")
            t6 = ui.tab("Aide", icon="help")
        with ui.tab_panels(onglets, value=memoire["onglet"]).classes("w-full"):
            with ui.tab_panel(t1):
                _zone_accueil(r, contenu.refresh, local)
            with ui.tab_panel(t2):
                _zone_depot(r, contenu.refresh)
                zones.zone_chantiers(r, contenu.refresh, local)
            with ui.tab_panel(t3):
                zones.zone_devis(r, contenu.refresh, local)
            with ui.tab_panel(t4):
                _zone_rangement(r, contenu.refresh)
            with ui.tab_panel(t9):
                _zone_comptabilite(r, contenu.refresh)
            with ui.tab_panel(t10):
                zones.zone_employes(r, contenu.refresh)
            with ui.tab_panel(t11):
                zones.zone_materiel(r, contenu.refresh, local)
            with ui.tab_panel(t7):
                _zone_contacts(r, contenu.refresh)
            with ui.tab_panel(t8):
                _zone_entreprise(r, contenu.refresh)
            with ui.tab_panel(t5):
                _zone_formation(r, contenu.refresh)
            with ui.tab_panel(t6):
                _zone_aide(r, local)

    _barre_haut(local)
    with ui.column().classes("w-full max-w-3xl mx-auto p-2"):
        contenu()


async def voix(request: Request, texte: str = "") -> Response:
    """Voix Henri (Microsoft, via edge-tts) : réservée à cet ordinateur ; le texte lu est envoyé au service vocal de Microsoft."""
    if not _local(request) or not texte.strip():
        return Response(status_code=403)
    import edge_tts

    audio = b""
    async for morceau in edge_tts.Communicate(texte[:600], VOIX_HENRI).stream():
        if morceau["type"] == "audio":
            audio += morceau["data"]
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


def enregistrer_pages() -> None:
    """Déclare la page « / » et la voix (appelée au démarrage, et par les tests)."""
    ui.page("/")(page_principale)
    app.add_api_route("/voix", voix, methods=["GET"])


def demarrer(ouvrir_navigateur: bool = True) -> None:
    """Lance l'interface. Par défaut, seul cet ordinateur peut l'ouvrir (127.0.0.1)."""
    reglages = charger_reglages()
    enregistrer_pages()
    app.add_static_files("/static", str(STATIQUE))
    ouvert_au_reseau = bool(reglages.get("acces_telephone"))
    port = int(reglages.get("port_interface", 8080))
    if ouvert_au_reseau:
        print(f"Accès depuis le téléphone : http://{_adresse_reseau()}:{port}  ·  code d'accès : {CODE_ACCES}")
    ui.run(
        host="0.0.0.0" if ouvert_au_reseau else "127.0.0.1",
        port=port,
        title="Jarvis Chantiers",
        favicon=str(STATIQUE / "icone-192.png"),
        show=ouvrir_navigateur,
        reload=False,
        storage_secret=secrets.token_hex(16),  # en mémoire seulement : les sessions se réinitialisent à chaque démarrage
        language="fr",
    )


if __name__ in {"__main__", "__mp_main__"}:
    demarrer()
