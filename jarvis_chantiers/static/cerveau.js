// Cerveau holographique de Jarvis : un vrai cerveau humain fait de particules lumineuses bleu-cyan, dont des neurones s'allument.
//
// Origine (voir NOTICE et LICENCES-ORIGINE/) :
//  - la forme vient de « brain.glb » du dépôt hieudoanm/brain.three.js (licence MIT, Copyright (c) 2026 Hieu Doan) ;
//  - l'idée de poser des particules directement sur la surface du cerveau vient du même dépôt, lui-même inspiré de bytezpro/threejs-brain-animation ;
//  - le dessin (particules, neurones, balayage hologramme, états) est réécrit ici avec three.js (MIT). Aucun service payant.
//
// États (window.jarvisCerveau.etat(nom)) :
//   repos     : il tourne doucement et respire
//   reflexion : ses lumières accélèrent (Jarvis réfléchit)
//   oui       : il s'incline de haut en bas
//   non       : il tourne de gauche à droite
//   parle     : il pulse au rythme de la voix (parler(urlAudio) ou voix du navigateur)
// Petit et discret dans un carré ; un clic l'agrandit en plein écran, un autre clic (ou Échap) le remet en petit.
// Léger sur téléphone : moins de particules, résolution limitée, pause quand il est caché.
import * as THREE from "/static/vendor/three.module.min.js";

// Le carré est construit après le chargement de la page (et reconstruit quand elle se rafraîchit) : on le surveille.
let moteur = null;
function verifier() {
  const el = document.getElementById("cerveau");
  if (!el || el.querySelector("canvas") || el.classList.contains("sans-webgl")) return;
  if (!moteur) moteur = demarrer(el) || { attacher() {} };
  else moteur.attacher(el);
}
new MutationObserver(verifier).observe(document.documentElement, { childList: true, subtree: true });
verifier();

// Un clic sur le carré : plein écran ; un autre clic : petit. (Échap aussi.)
document.addEventListener("click", (e) => {
  const el = e.target.closest && e.target.closest("#cerveau");
  if (el) el.classList.toggle("plein");
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { const el = document.getElementById("cerveau"); if (el) el.classList.remove("plein"); }
});

function demarrer(el) {
  const mobile = Math.min(window.innerWidth, window.innerHeight) < 700 || (navigator.hardwareConcurrency || 4) <= 4;
  const reduit = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const NB_POINTS = mobile ? 3200 : 9000;
  const NB_LIENS = mobile ? 500 : 1400;

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: false, alpha: true, powerPreference: "low-power" });
  } catch (e) {
    el.classList.add("sans-webgl"); // appareil sans WebGL : une image fixe remplace l'animation
    window.jarvisCerveau = { etat() {}, parler() {}, parlerNavigateur() {}, couper() {}, actif: false };
    return null;
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, mobile ? 1.5 : 2));
  let cadre = el;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 30);
  camera.position.set(0, 0.05, 2.7);

  let graine = 20260;
  const alea = () => ((graine = (graine * 1664525 + 1013904223) >>> 0) / 4294967296);

  const uniformes = {
    uTemps: { value: 0 }, uPulse: { value: 0 }, uScan: { value: 0 }, uPixel: { value: renderer.getPixelRatio() },
    uCyan: { value: new THREE.Color("#22d3ee") }, uBleu: { value: new THREE.Color("#3b82f6") }, uBlanc: { value: new THREE.Color("#c8f6ff") },
  };

  const exterieur = new THREE.Group(); // reçoit l'inclinaison (oui) et le balancement (non)
  const interieur = new THREE.Group(); // tourne doucement sur lui-même
  interieur.rotation.y = Math.PI / 2; // le cerveau du modèle est long selon X : on le tourne pour le voir de trois quarts
  exterieur.add(interieur);
  scene.add(exterieur);

  // ---------- Lecture du modèle de cerveau (fichier GLB sans compression) ----------
  function lireGLB(buf) {
    const dv = new DataView(buf);
    if (dv.getUint32(0, true) !== 0x46546c67) throw new Error("GLB invalide");
    let off = 12, json = null, bin = null;
    while (off < buf.byteLength) {
      const len = dv.getUint32(off, true), type = dv.getUint32(off + 4, true);
      const data = buf.slice(off + 8, off + 8 + len);
      if (type === 0x4e4f534a) json = JSON.parse(new TextDecoder().decode(data));
      else if (type === 0x004e4942) bin = data;
      off += 8 + len;
    }
    const prim = json.meshes[0].primitives[0];
    const acc = (i) => { const a = json.accessors[i], v = json.bufferViews[a.bufferView]; return { a, off: (v.byteOffset || 0) + (a.byteOffset || 0) }; };
    const p = acc(prim.attributes.POSITION), ix = acc(prim.indices);
    const pos = new Float32Array(bin, p.off, p.a.count * 3);
    const idx = ix.a.componentType === 5125 ? new Uint32Array(bin, ix.off, ix.a.count) : new Uint16Array(bin, ix.off, ix.a.count);
    return { pos, idx };
  }

  // ---------- Particules posées sur la surface (triangles tirés selon leur aire) ----------
  function echantillonner(pos, idx, n) {
    const nt = idx.length / 3, cumul = new Float32Array(nt);
    let total = 0;
    for (let t = 0; t < nt; t++) {
      const a = idx[t * 3] * 3, b = idx[t * 3 + 1] * 3, c = idx[t * 3 + 2] * 3;
      const ux = pos[b] - pos[a], uy = pos[b + 1] - pos[a + 1], uz = pos[b + 2] - pos[a + 2];
      const vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2];
      total += 0.5 * Math.hypot(uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx);
      cumul[t] = total;
    }
    const sortie = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const r = alea() * total;
      let lo = 0, hi = nt - 1;
      while (lo < hi) { const m = (lo + hi) >> 1; if (cumul[m] < r) lo = m + 1; else hi = m; }
      const a = idx[lo * 3] * 3, b = idx[lo * 3 + 1] * 3, c = idx[lo * 3 + 2] * 3;
      let u = alea(), v = alea();
      if (u + v > 1) { u = 1 - u; v = 1 - v; }
      const w = 1 - u - v;
      for (let k = 0; k < 3; k++) sortie[i * 3 + k] = pos[a + k] * w + pos[b + k] * u + pos[c + k] * v;
    }
    return sortie;
  }

  function construire(pos, idx) {
    const pts = echantillonner(pos, idx, NB_POINTS);
    const phase = new Float32Array(NB_POINTS), taille = new Float32Array(NB_POINTS);
    for (let i = 0; i < NB_POINTS; i++) { phase[i] = alea(); taille[i] = 0.55 + alea() * alea() * 1.6; }
    const gp = new THREE.BufferGeometry();
    gp.setAttribute("position", new THREE.BufferAttribute(pts, 3));
    gp.setAttribute("aPhase", new THREE.BufferAttribute(phase, 1));
    gp.setAttribute("aTaille", new THREE.BufferAttribute(taille, 1));
    const matP = new THREE.ShaderMaterial({
      uniforms: uniformes, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: `attribute float aPhase; attribute float aTaille; uniform float uTemps; uniform float uPulse; uniform float uScan; uniform float uPixel;
        varying float vL; varying float vF; varying float vMix;
        void main(){
          vec4 mv = modelViewMatrix * vec4(position,1.0);
          float eclair = pow(max(0.0, sin(uTemps*1.9 + aPhase*61.0)), 40.0);          // un neurone qui s'allume, par éclats
          float onde = 0.5 + 0.5*sin(uTemps*0.9 + position.y*7.0 + aPhase*6.2831);       // houle lumineuse
          float balayage = smoothstep(0.16, 0.0, abs(position.y - uScan));              // trait de lumière d'hologramme
          vF = eclair; vMix = fract(aPhase*7.0);
          vL = 0.36 + 0.30*onde + 1.0*eclair + 0.7*balayage + uPulse*0.6;
          gl_PointSize = (1.25*aTaille + 4.2*eclair + 1.6*balayage) * uPixel * (3.4 / -mv.z) * (1.0 + uPulse*0.7);
          gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `uniform vec3 uCyan; uniform vec3 uBleu; uniform vec3 uBlanc; varying float vL; varying float vF; varying float vMix;
        void main(){ float d = length(gl_PointCoord-0.5); if(d>0.5) discard;
          float a = smoothstep(0.5, 0.0, d); a *= a*1.4;
          vec3 c = mix(uBleu, uCyan, vMix); c = mix(c, uBlanc, clamp(vF*0.8, 0.0, 0.8));
          gl_FragColor = vec4(c*min(vL,1.15), a*min(vL,1.0)); }`,
    });
    interieur.add(new THREE.Points(gp, matP));

    // Liaisons très discrètes : quelques arêtes du modèle, où une impulsion voyage
    const nt = idx.length / 3, lignes = [], ph = [];
    for (let k = 0; k < NB_LIENS; k++) {
      const t = Math.floor(alea() * nt), e = Math.floor(alea() * 3);
      const a = idx[t * 3 + e] * 3, b = idx[t * 3 + ((e + 1) % 3)] * 3, p0 = alea();
      lignes.push(pos[a], pos[a + 1], pos[a + 2], pos[b], pos[b + 1], pos[b + 2]);
      ph.push(p0, p0 + 0.3);
    }
    const gl = new THREE.BufferGeometry();
    gl.setAttribute("position", new THREE.BufferAttribute(new Float32Array(lignes), 3));
    gl.setAttribute("aPhase", new THREE.BufferAttribute(new Float32Array(ph), 1));
    const matL = new THREE.ShaderMaterial({
      uniforms: uniformes, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: `attribute float aPhase; uniform float uTemps; uniform float uPulse; varying float vL;
        void main(){ float imp = pow(max(0.0, sin(uTemps*2.4 - aPhase*40.0)), 10.0); vL = 0.04 + 0.55*imp + uPulse*0.12;
          gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
      fragmentShader: `uniform vec3 uCyan; varying float vL; void main(){ gl_FragColor = vec4(uCyan*vL, vL); }`,
    });
    interieur.add(new THREE.LineSegments(gl, matL));
  }

  // Repli si le fichier du cerveau est introuvable : une forme simple de cerveau (deux hémisphères), pour ne jamais rester vide
  function formeDeSecours() {
    const pos = [], idx = [];
    const n = 24, m = 18;
    for (const sx of [-1, 1]) {
      const base = pos.length / 3;
      for (let i = 0; i <= m; i++) for (let j = 0; j <= n; j++) {
        const th = (i / m) * Math.PI, ph = (j / n) * Math.PI * 2;
        pos.push(sx * 0.33 + Math.sin(th) * Math.cos(ph) * 0.38, Math.cos(th) * 0.42, Math.sin(th) * Math.sin(ph) * 0.55);
      }
      for (let i = 0; i < m; i++) for (let j = 0; j < n; j++) {
        const a = base + i * (n + 1) + j, b = a + n + 1;
        idx.push(a, b, a + 1, b, b + 1, a + 1);
      }
    }
    return { pos: new Float32Array(pos), idx: new Uint32Array(idx) };
  }

  fetch("/static/brain.glb").then((r) => r.arrayBuffer()).then((b) => lireGLB(b)).catch(() => formeDeSecours()).then(({ pos, idx }) => construire(pos, idx));

  // ---------- États et mouvements ----------
  let etatNom = "repos", tEtat = 0;
  let vitesseLumiere = 0.7, vitesseCible = 0.7;
  let rotationY = 0, vitesseRot = 0.14, vitesseRotCible = 0.14;
  let tempsShader = 0, pulse = 0;
  let analyseur = null, donneesAudio = null, audio = null, ctxAudio = null, voixNavigateur = false;

  function etat(nom) {
    etatNom = nom; tEtat = 0;
    if (nom === "repos") { vitesseCible = 0.7; vitesseRotCible = 0.14; }
    if (nom === "reflexion") { vitesseCible = 3.8; vitesseRotCible = 0.5; }
    if (nom === "parle") { vitesseCible = 1.5; vitesseRotCible = 0.18; }
    if (nom === "oui" || nom === "non") { vitesseCible = 1.3; vitesseRotCible = 0.0; }
  }

  function parler(url) {
    couper();
    audio = new Audio(url);
    audio.crossOrigin = "anonymous";
    try {
      ctxAudio = ctxAudio || new (window.AudioContext || window.webkitAudioContext)();
      const src = ctxAudio.createMediaElementSource(audio);
      analyseur = ctxAudio.createAnalyser(); analyseur.fftSize = 256;
      donneesAudio = new Uint8Array(analyseur.frequencyBinCount);
      src.connect(analyseur); analyseur.connect(ctxAudio.destination);
    } catch (e) { analyseur = null; }
    audio.onended = audio.onerror = () => { audio = null; analyseur = null; if (etatNom === "parle") etat("repos"); };
    etat("parle");
    audio.play().catch(() => { audio = null; etat("repos"); });
  }

  function parlerNavigateur(texte) {
    couper();
    if (!("speechSynthesis" in window)) return false;
    const u = new SpeechSynthesisUtterance(texte);
    const voix = speechSynthesis.getVoices();
    u.voice = voix.find((v) => /henri/i.test(v.name) && /^fr/i.test(v.lang)) || voix.find((v) => /^fr/i.test(v.lang)) || null;
    u.lang = "fr-FR";
    voixNavigateur = true;
    u.onend = u.onerror = () => { voixNavigateur = false; if (etatNom === "parle") etat("repos"); };
    etat("parle");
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

  window.jarvisCerveau = { etat, parler, parlerNavigateur, couper, actif: true };

  // ---------- Taille et boucle (en pause si caché) ----------
  function redimensionner() {
    const w = cadre.clientWidth || 140, h = cadre.clientHeight || 140;
    renderer.setSize(w, h, false);
    renderer.domElement.style.width = "100%"; renderer.domElement.style.height = "100%";
    camera.aspect = w / h;
    camera.position.z = camera.aspect < 1 ? 2.7 / Math.max(camera.aspect, 0.55) * 0.95 : 2.7; // écran étroit : on recule pour tout voir
    camera.updateProjectionMatrix();
    uniformes.uPixel.value = renderer.getPixelRatio();
  }
  const ro = new ResizeObserver(redimensionner);
  let visible = true;
  const io = new IntersectionObserver((e) => { visible = e[0].isIntersecting; }, { threshold: 0.01 });
  function attacher(nouveau) {
    cadre = nouveau;
    cadre.appendChild(renderer.domElement);
    ro.disconnect(); io.disconnect(); ro.observe(cadre); io.observe(cadre);
    redimensionner();
  }
  attacher(el);

  const horloge = new THREE.Clock();
  const lisse = (a, b, k, dt) => a + (b - a) * (1 - Math.exp(-k * dt));

  function boucle() {
    requestAnimationFrame(boucle);
    if (!visible || document.hidden) { horloge.getDelta(); return; }
    const dt = Math.min(horloge.getDelta(), 0.05);
    tEtat += dt;
    const facteur = reduit ? 0.35 : 1;
    vitesseLumiere = lisse(vitesseLumiere, vitesseCible, 3, dt);
    vitesseRot = lisse(vitesseRot, vitesseRotCible, 2.5, dt);
    tempsShader += dt * vitesseLumiere * facteur;
    uniformes.uTemps.value = tempsShader;
    uniformes.uScan.value = -0.08 + Math.sin(tempsShader * 0.9) * 0.55; // le trait d'hologramme monte et descend

    let cible = 0;
    if (etatNom === "parle") {
      if (analyseur && donneesAudio) {
        analyseur.getByteFrequencyData(donneesAudio);
        let s = 0; for (let i = 2; i < 40; i++) s += donneesAudio[i];
        cible = Math.min(1, (s / 38) / 140);
      } else if (voixNavigateur) {
        cible = 0.35 + 0.35 * Math.abs(Math.sin(tEtat * 9)) * (0.6 + 0.4 * Math.sin(tEtat * 2.3));
      }
    }
    pulse = lisse(pulse, cible, 14, dt);
    uniformes.uPulse.value = pulse;
    exterieur.scale.setScalar((1 + 0.025 * Math.sin(horloge.elapsedTime * 0.9)) * (1 + pulse * 0.07));

    // « oui » = inclinaison de haut en bas ; « non » = balancement de gauche à droite
    let inclinaison = 0, lacet = 0;
    if (etatNom === "oui") {
      const d = 1.6, k = Math.min(tEtat / d, 1);
      inclinaison = Math.sin(k * Math.PI * 4) * 0.34 * (1 - k * 0.2);
      if (tEtat > d) etat("repos");
    } else if (etatNom === "non") {
      const d = 1.6, k = Math.min(tEtat / d, 1);
      lacet = Math.sin(k * Math.PI * 4) * 0.62 * (1 - k * 0.2);
      if (tEtat > d) etat("repos");
    }
    rotationY += dt * vitesseRot * facteur;
    exterieur.rotation.y = rotationY + lacet;
    exterieur.rotation.x = lisse(exterieur.rotation.x, inclinaison, 12, dt);
    renderer.render(scene, camera);
  }
  etat("repos");
  boucle();
  return { attacher };
}
