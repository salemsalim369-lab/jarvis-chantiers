# Jarvis Chantiers

Un assistant **local** pour gérer tes devis de travaux, dans ton navigateur (ordinateur et téléphone) : il lit un devis (PDF ou photo), crée **un dossier par chantier** avec son suivi, range tes photos **avant / après**, prépare tes devis en PDF, garde tes contacts et ton entreprise, et **répond à tes questions en citant tes propres documents** (ou dit « je ne sais pas »).

Un outil d'organisation, proposé par la communauté NAHNAH AI. Aucune promesse de gain : on apprend la technique.

## Démarrer : un seul fichier
**Double-clique sur `Jarvis.bat`.** La première fois il installe tout (5 à 15 minutes), ensuite il ouvre Jarvis dans ton navigateur. La fenêtre reste ouverte s'il y a une erreur.

## Ce que ça fait
- **Cerveau holographique** : un vrai cerveau humain en particules bleu-cyan dont des neurones s'allument (modèle `brain.glb` de [hieudoanm/brain.three.js](https://github.com/hieudoanm/brain.three.js), MIT). Petit dans un carré sur l'accueil ; un clic l'agrandit en plein écran, un autre le réduit. Il tourne doucement, s'incline pour « oui », tourne pour « non », ses lumières accélèrent quand Jarvis réfléchit, il pulse avec la voix.
- **Voix française « Henri »** de Microsoft (bouton pour l'activer et la couper) et **micro** pour parler à Jarvis. Sans clé payante.
- **Connexions** : Gmail (lecture seule), Google Drive (plusieurs Drive, Jarvis passe au suivant quand l'un est plein), Agenda Google (lecture seule), Calendly (lecture seule). Un assistant pas à pas t'aide à te connecter, sans mot technique.
- **Chantiers** : dépose un devis ou une facture (PDF ou photo, lus sur ton ordinateur), liste avec avancement, ouvrir le dossier, photos avant et après.
- **Devis** : Jarvis calcule les totaux et prépare un PDF ; un bouton ouvre WhatsApp avec le message prêt (c'est toi qui envoies).
- **Rangement** : renomme tes dossiers avec le crayon, ajoute-en autant que tu veux.
- **Contacts et Entreprise** : fiches reliées aux chantiers, cases personnalisées et champs renommables.
- **Former mon Jarvis** : dépose tes tarifs et documents ; Jarvis cite la source ou dit qu'il ne sait pas.
- **Application web** : bouton « Installer sur l'écran d'accueil ».

## Confidentialité
- Tout est traité **sur ton ordinateur**. Rien n'est envoyé à NAHNAH.
- Sorties possibles, seulement si tu les actives : Google (après ta connexion), Calendly, la voix Henri (le texte lu est envoyé à Microsoft), le micro (reconnaissance faite par ton navigateur).
- Rien n'est envoyé, supprimé ni partagé sans ta validation.
- **Aucune clé ni aucun jeton dans l'application ni sur GitHub** : chaque client crée sa propre clé Google (gratuite) avec l'assistant ; les jetons sont dans le coffre sécurisé de Windows.
- Journal sans contenu.

## Sur téléphone
Mets `acces_telephone: true` dans `reglages.yaml`, relance, puis ouvre l'adresse affichée (même Wi-Fi) et saisis le code à 6 chiffres. Le micro et l'installation complète demandent une adresse sécurisée (https) : sur le téléphone en http, tape ta question ou utilise le clavier vocal du téléphone.

## Tests
`.venv\Scripts\python.exe -m pytest tests` (les devis des tests sont fictifs).

## Licences et auteurs
Code de Jarvis Chantiers : Apache 2.0 (`LICENSE`). Licences d'origine dans `LICENCES-ORIGINE/`, auteurs cités dans `NOTICE`. Jarvis Chantiers est indépendant d'OpenJarvis, docling, PaddleOCR, NiceGUI, three.js, Microsoft et Google.
