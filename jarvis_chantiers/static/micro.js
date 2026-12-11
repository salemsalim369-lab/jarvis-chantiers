// Gros micro de Jarvis : simple, moderne, sans bibliothèque. Il remplace le cerveau animé.
// États (window.jarvisCerveau.etat(nom)) :
//   "repos"     veille : lueur douce
//   "ecoute"    Jarvis t'écoute : des ondes pulsent autour du micro
//   "reflexion" Jarvis réfléchit : un anneau tourne
//   "parle"     Jarvis répond : des ondes sortent, au rythme de sa voix (le micro pulse avec le son)
//   "oui" / "non" : retour au calme (écoute si la conversation est ouverte, sinon veille)
// Même interface que l'ancien cerveau : etat, parler(url), parlerNavigateur(texte), couper().
// Touche le micro : démarre ou arrête la conversation vocale continue (évènement « jarvis_micro_clic »).
(function () {
  "use strict";
  const reduit = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const LEGENDES = {
    repos: "Touche le micro pour parler à Jarvis",
    ecoute: "Je t'écoute… parle quand tu veux",
    reflexion: "Je réfléchis…",
    parle: "Jarvis répond…",
  };

  const css = `
  .jm { position:relative; width:100%; aspect-ratio:1/1; display:grid; place-items:center; --n:0; user-select:none; -webkit-tap-highlight-color:transparent; }
  .jm-fond { position:absolute; inset:0; border-radius:50%; background:radial-gradient(circle, rgba(34,211,238,.22) 0%, rgba(15,118,110,.10) 45%, transparent 70%); animation:jm-respire 4.5s ease-in-out infinite; }
  .jm-onde { position:absolute; inset:18%; border-radius:50%; border:2px solid rgba(34,211,238,.55); opacity:0; transform:scale(1); pointer-events:none; }
  .jm-anneau { position:absolute; inset:14%; border-radius:50%; opacity:0; pointer-events:none;
    background:conic-gradient(from 0deg, rgba(34,211,238,0) 0deg, rgba(34,211,238,.95) 300deg, rgba(34,211,238,0) 360deg);
    -webkit-mask:radial-gradient(farthest-side, transparent calc(100% - 7px), #000 calc(100% - 6px)); mask:radial-gradient(farthest-side, transparent calc(100% - 7px), #000 calc(100% - 6px)); }
  .jm-disque { position:relative; width:52%; aspect-ratio:1/1; border-radius:50%; display:grid; place-items:center; cursor:pointer; border:0; padding:0; color:#ecfeff;
    background:linear-gradient(145deg, #0f766e, #0e7490); box-shadow:0 0 26px rgba(34,211,238,.45), inset 0 0 14px rgba(255,255,255,.12);
    transform:scale(calc(1 + var(--n) * .14)); transition:transform .06s linear, box-shadow .3s; outline:none; }
  .jm-disque:focus-visible { box-shadow:0 0 0 4px rgba(250,204,21,.8), 0 0 26px rgba(34,211,238,.45); }
  .jm-disque svg { width:46%; height:46%; }
  .jm-legende { margin-top:6px; text-align:center; font:500 .95rem system-ui, sans-serif; color:#475569; min-height:1.4em; }
  .jm[data-etat="repos"] .jm-disque { box-shadow:0 0 18px rgba(34,211,238,.3); }
  .jm[data-etat="ecoute"] .jm-onde { animation:jm-pulse 1.9s ease-out infinite; }
  .jm[data-etat="ecoute"] .jm-onde:nth-child(2) { animation-delay:.63s; }
  .jm[data-etat="ecoute"] .jm-onde:nth-child(3) { animation-delay:1.26s; }
  .jm[data-etat="reflexion"] .jm-anneau { opacity:1; animation:jm-tourne 1.1s linear infinite; }
  .jm[data-etat="reflexion"] .jm-fond { animation-duration:2s; }
  .jm[data-etat="parle"] .jm-onde { opacity:calc(.25 + var(--n) * .6); transform:scale(calc(1 + var(--n) * .55)); border-color:rgba(52,211,153,.7); }
  .jm[data-etat="parle"] .jm-onde:nth-child(2) { transform:scale(calc(1 + var(--n) * .85)); opacity:calc(.18 + var(--n) * .45); }
  .jm[data-etat="parle"] .jm-onde:nth-child(3) { transform:scale(calc(1 + var(--n) * 1.15)); opacity:calc(.1 + var(--n) * .3); }
  .jm[data-etat="parle"] .jm-fond { animation:none; transform:scale(calc(1 + var(--n) * .25)); }
  @keyframes jm-respire { 0%,100% { opacity:.55; transform:scale(.96); } 50% { opacity:1; transform:scale(1.04); } }
  @keyframes jm-pulse { 0% { opacity:.7; transform:scale(.9); } 100% { opacity:0; transform:scale(1.55); } }
  @keyframes jm-tourne { to { transform:rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { .jm *, .jm { animation-duration:6s !important; } }
  `;
  const style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  let etatNom = "repos", niveau = 0, cible = 0;
  let audio = null, analyseur = null, donnees = null, ctxAudio = null, voixNavigateur = false, tParle = 0;
  const racines = new Set();

  const conversationOuverte = () => !!(window.__conv && window.__conv.actif);

  function appliquer() {
    racines.forEach((r) => {
      if (!r.isConnected) { racines.delete(r); return; }
      r.dataset.etat = etatNom;
      const l = r._legende;
      if (l) l.textContent = LEGENDES[etatNom];
    });
  }

  function etat(nom) {
    if (nom === "oui" || nom === "non" || nom === "repos") nom = conversationOuverte() ? "ecoute" : "repos";
    const avant = etatNom;
    if (nom === "parle" && avant !== "parle") window.dispatchEvent(new Event("jarvis-parole-debut"));
    if (avant === "parle" && nom !== "parle") window.dispatchEvent(new Event("jarvis-parole-fin"));
    etatNom = nom;
    if (nom !== "parle") cible = 0;
    appliquer();
  }

  function fin() { audio = null; analyseur = null; voixNavigateur = false; if (etatNom === "parle") etat("repos"); }

  function parler(url) {
    couper();
    audio = new Audio(url);
    audio.crossOrigin = "anonymous";
    try {
      ctxAudio = ctxAudio || new (window.AudioContext || window.webkitAudioContext)();
      if (ctxAudio.state === "suspended") ctxAudio.resume();
      const src = ctxAudio.createMediaElementSource(audio);
      analyseur = ctxAudio.createAnalyser(); analyseur.fftSize = 256;
      donnees = new Uint8Array(analyseur.frequencyBinCount);
      src.connect(analyseur); analyseur.connect(ctxAudio.destination);
    } catch (e) { analyseur = null; }
    audio.onended = audio.onerror = fin;
    etat("parle"); tParle = 0;
    audio.play().catch(fin);
  }

  function parlerNavigateur(texte) {
    couper();
    if (!("speechSynthesis" in window)) return false;
    const u = new SpeechSynthesisUtterance(texte);
    const voix = speechSynthesis.getVoices();
    u.voice = voix.find((v) => /henri/i.test(v.name) && /^fr/i.test(v.lang)) || voix.find((v) => /^fr/i.test(v.lang)) || null;
    u.lang = "fr-FR";
    voixNavigateur = true;
    u.onend = u.onerror = fin;
    etat("parle"); tParle = 0;
    speechSynthesis.speak(u);
    return true;
  }

  function couper() {
    if (audio) { audio.pause(); audio = null; }
    analyseur = null;
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    voixNavigateur = false;
    if (etatNom === "parle") etat("repos");
  }

  // Le micro suit le volume de la voix de Jarvis ; quand il se tait, il revient au calme.
  let dernier = performance.now();
  function boucle(t) {
    requestAnimationFrame(boucle);
    const dt = Math.min((t - dernier) / 1000, 0.05);
    dernier = t;
    if (etatNom === "parle") {
      tParle += dt;
      if (analyseur && donnees) {
        analyseur.getByteFrequencyData(donnees);
        let s = 0; for (let i = 2; i < 40; i++) s += donnees[i];
        cible = Math.min(1, (s / 38) / 95);
      } else if (voixNavigateur || audio) {
        cible = 0.35 + 0.35 * Math.abs(Math.sin(tParle * 9)) * (0.6 + 0.4 * Math.sin(tParle * 2.3));
      }
    } else {
      cible = 0;
    }
    niveau += (cible - niveau) * (1 - Math.exp(-(cible > niveau ? 18 : 7) * dt));
    const v = reduit ? niveau * 0.4 : niveau;
    racines.forEach((r) => r.style.setProperty("--n", v.toFixed(3)));
  }
  requestAnimationFrame(boucle);

  const ICONE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="2.5" width="6" height="12" rx="3" fill="currentColor" fill-opacity=".18"/><path d="M5 11.5a7 7 0 0 0 14 0M12 18.5V22M8.5 22h7"/></svg>';

  function monter(hote) {
    if (hote.dataset.micro) return;
    hote.dataset.micro = "1";
    hote.innerHTML =
      '<div class="jm" data-etat="repos"><div class="jm-fond"></div><div class="jm-onde"></div><div class="jm-onde"></div><div class="jm-onde"></div><div class="jm-anneau"></div>' +
      '<button type="button" class="jm-disque" aria-label="Parler à Jarvis : démarrer ou arrêter la conversation vocale">' + ICONE + "</button></div>" +
      '<div class="jm-legende" aria-live="polite"></div>';
    const racine = hote.querySelector(".jm");
    racine._legende = hote.querySelector(".jm-legende");
    racines.add(racine);
    hote.querySelector(".jm-disque").addEventListener("click", () => {
      if (typeof emitEvent === "function") emitEvent("jarvis_micro_clic", 1);
    });
    appliquer();
  }

  function chercher() { document.querySelectorAll("#jarvis-micro").forEach(monter); }
  new MutationObserver(chercher).observe(document.documentElement, { childList: true, subtree: true });
  chercher();

  window.jarvisCerveau = window.jarvisMicro = { etat, parler, parlerNavigateur, couper, actif: true };
})();
