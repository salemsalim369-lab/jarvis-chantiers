# Guide de Jarvis Chantiers (Windows)

Tout se passe **chez toi** : aucun document n'est envoyé à NAHNAH.

## 1. Installer et lancer
1. Décompresse le zip dans un dossier à toi (par exemple `C:\Jarvis-Chantiers`).
2. Double-clique sur **`Jarvis.bat`**.
3. Si Python manque, la fenêtre t'ouvre la page de téléchargement : installe **Python 3.12** en cochant « Add python.exe to PATH », puis double-clique de nouveau sur `Jarvis.bat`.
4. La première fois, prévois 5 à 15 minutes et environ 3 Go d'espace libre (docling et PaddleOCR téléchargent leurs modèles de lecture une seule fois). Ensuite, Jarvis s'ouvre en quelques secondes dans ton navigateur.
5. La fenêtre noire reste ouverte tant que tu utilises Jarvis. En cas d'erreur, elle reste ouverte avec un message (détails dans `installation.log`).

## 2. Premiers pas (sans Google)
- **Chantiers** : dépose un devis (PDF ou photo). Jarvis te montre ce qu'il a trouvé, tu corriges, puis tu crées le dossier. Ce qui n'est pas trouvé reste vide : il ne devine rien.
- **Devis** : prépare un devis, vérifie-le, ouvre le PDF, puis le bouton WhatsApp ouvre le message prêt (c'est toi qui envoies).
- **Former mon Jarvis** : dépose tes tarifs et documents, puis pose une question sur l'accueil.
- **Contacts**, **Entreprise**, **Rangement** : tout se renomme avec le petit crayon.

## 3. Connecter Google (facultatif)
Sur l'accueil, clique sur **Connecter** à côté de Gmail, Google Drive ou Agenda. Un assistant t'emmène étape par étape, avec des boutons : « Ouvrir Google », « Suivant », « Chercher mon fichier », puis « Connecter ». Tu crées **ta propre** clé gratuite : aucune clé n'est dans l'application. Droits demandés (les plus petits possibles) :
- Gmail : lecture seule (impossible d'envoyer, supprimer ou modifier un mail) ;
- Drive : écriture seulement dans les fichiers que Jarvis crée ;
- Agenda : lecture seule.

Tu peux ajouter **plusieurs Drive** (« Ajouter un Drive ») : Jarvis passe au suivant quand l'un est plein. Calendly : colle ton jeton personnel (lecture seule).

## 4. Voix et micro
- Bouton **Voix** en haut : active ou coupe la voix « Henri » de Microsoft. Sur l'ordinateur, le texte lu est envoyé au service vocal de Microsoft ; sur téléphone, c'est la voix du téléphone.
- Bouton **micro** : parle à Jarvis. Ton navigateur fait la reconnaissance vocale (Chrome, Edge ou Safari) et peut envoyer ta voix à son éditeur.

## 5. Utiliser Jarvis sur ton téléphone
1. Dans `reglages.yaml`, mets `acces_telephone: true` et relance `Jarvis.bat`.
2. Ouvre sur ton téléphone (même Wi-Fi) l'adresse affichée dans la fenêtre noire et saisis le code à 6 chiffres.
3. Bouton « Installer sur l'écran d'accueil » pour l'avoir comme une application.
4. Limite : le micro du navigateur exige une adresse sécurisée (https). Sur le téléphone en http, tape ta question ou utilise le clavier vocal du téléphone ; la voix de réponse fonctionne.

## 6. Retirer une connexion
Dans l'accueil, le bouton de déconnexion à côté de chaque service supprime le jeton de cet ordinateur. Pour retirer aussi l'autorisation côté Google : https://myaccount.google.com/permissions

## 7. Confidentialité, en clair
- Tout est lu et traité **sur ton ordinateur**.
- Rien n'est envoyé à un serveur extérieur, sauf ce que tu actives : Google (après ta connexion), Calendly, la voix Henri, le micro.
- Le journal (`journal.txt`) ne contient **aucun contenu**.
- Rien n'est envoyé, supprimé ni partagé sans ta validation. Aucun mot de passe ni jeton dans les fichiers.

## 8. Si quelque chose ne marche pas
- L'installation s'arrête : double-clique de nouveau sur `Jarvis.bat` ; vérifie ta connexion et l'espace disque.
- Un champ du devis est vide : c'est normal, corrige-le à la main.
- Jarvis organise des documents : il ne remplace ni un artisan, ni un comptable, ni un conseil juridique. Aucun gain n'est promis.

## 9. Licences
Apache 2.0 (`LICENSE`). Auteurs et licences des logiciels utilisés : `NOTICE` et `LICENCES-ORIGINE/`.
