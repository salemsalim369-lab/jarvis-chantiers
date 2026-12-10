// Service worker de Jarvis Chantiers : rend l'application installable (« Installer sur l'écran d'accueil »).
// Il ne met RIEN en cache : les documents et les données restent sur l'ordinateur de l'utilisateur et ne sont jamais copiés ici.
self.addEventListener("install", (e) => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {
  // Pas de gestion hors ligne : les requêtes passent telles quelles vers le serveur local de Jarvis.
});
