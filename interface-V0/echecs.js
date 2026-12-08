/*
 * MorseN'Chess – onglet Échecs
 * - Plateau jouable (règles vérifiées par chess.js)
 * - Traduction du coup en morse (ce que le visiteur tapera plus tard)
 * - Apprentissage : on mémorise, pour chaque case, les 6 angles du bras
 * - Exécution : Haut -> case départ -> Haut -> case arrivée -> Haut
 * Utilise depuis index.html : writer, angles, maj(), envoyer(), log()
 */

const jeu = new Chess();
const FILES = "abcdefgh";
const PLEIN = { k:"♚", q:"♛", r:"♜", b:"♝", n:"♞", p:"♟" };
const CONTOUR = { k:"♔", q:"♕", r:"♖", b:"♗", n:"♘", p:"♙" };
const MORSE = { A:".-", B:"-...", C:"-.-.", D:"-..", E:".", F:"..-.", G:"--.", H:"....",
  1:".----", 2:"..---", 3:"...--", 4:"....-", 5:".....", 6:"-....", 7:"--...", 8:"---.." };

let selection = null, cibles = [], dernier = null;
let apprentissage = false, caseAppr = null;
let poses = {};                 // { "e2":[90,..], "haut":[..], "defausse":[..] }
let sequenceEnCours = false, attente = null;

try { poses = JSON.parse(localStorage.getItem("poses") || "{}"); } catch { poses = {}; }
function sauverPoses() { try { localStorage.setItem("poses", JSON.stringify(poses)); } catch {} }

const $e = id => document.getElementById(id);

// ---------- Plateau ----------
function dessiner() {
  const pl = $e("plateau");
  pl.innerHTML = "";
  const roiEchec = jeu.in_check() ? trouverRoi(jeu.turn()) : null;
  for (let r = 8; r >= 1; r--) for (let f = 0; f < 8; f++) {
    const sq = FILES[f] + r, p = jeu.get(sq);
    const d = document.createElement("div");
    d.className = "sq " + ((f + r) % 2 ? "l" : "d");
    if (dernier && (sq === dernier.from || sq === dernier.to)) d.classList.add("der");
    if (sq === selection) d.classList.add("sel");
    if (sq === roiEchec) d.classList.add("echec");
    const cb = cibles.find(m => m.to === sq);
    if (cb) d.classList.add("cible", ...(cb.captured ? ["prise"] : []));
    if (apprentissage && sq === caseAppr) d.classList.add("apprsel");
    let h = "";
    if (f === 0) h += `<span class="co rk">${r}</span>`;
    if (r === 1) h += `<span class="co fi">${FILES[f]}</span>`;
    if (p) h += `<span class="pc ${p.color}"><i class="f">${PLEIN[p.type]}</i><i class="o">${CONTOUR[p.type]}</i></span>`;
    if (apprentissage && poses[sq]) h += '<span class="appris"></span>';
    d.innerHTML = h;
    d.onclick = () => clic(sq);
    d.title = sq.toUpperCase();
    pl.appendChild(d);
  }
  majPanneau();
}

function trouverRoi(c) {
  for (let r = 1; r <= 8; r++) for (const f of FILES) { const p = jeu.get(f + r); if (p && p.type === "k" && p.color === c) return f + r; }
}

function clic(sq) {
  if (apprentissage) { caseAppr = sq; dessiner(); return; }
  if (sequenceEnCours) return;
  if (selection && cibles.some(m => m.to === sq)) return jouer(selection, sq);
  const p = jeu.get(sq);
  if (p && p.color === jeu.turn() && sq !== selection) { selection = sq; cibles = jeu.moves({ square: sq, verbose: true }); }
  else { selection = null; cibles = []; }
  dessiner();
}

function jouer(from, to) {
  const m = jeu.move({ from, to, promotion: "q" });
  selection = null; cibles = [];
  if (!m) return dessiner();
  dernier = m;
  $e("etapes").innerHTML = "";
  dessiner();
  if ($e("auto").checked) executerSurBras(m);
}

// ---------- Panneau ----------
function morseHTML(txt) {
  return [...txt].map(c => `<div class="mc"><div class="sig">${[...MORSE[c]].map(s => `<b class="${s === "." ? "p" : "t"}"></b>`).join("")}</div><span>${c}</span></div>`).join("");
}

function majPanneau() {
  const t = jeu.turn();
  const st = jeu.in_checkmate() ? "Échec et mat" : jeu.in_stalemate() ? "Pat" : jeu.in_draw() ? "Nulle" : jeu.in_check() ? "Échec" : "";
  $e("trait").innerHTML = `<span class="pion ${t}"></span>Trait aux ${t === "w" ? "blancs" : "noirs"}${st ? ` · <span class="statut">${st}</span>` : ""}`;
  if (dernier) {
    const a = dernier.from.toUpperCase(), b = dernier.to.toUpperCase();
    $e("coup").innerHTML = `${a}<span class="fl">→</span>${b}`;
    $e("morse").innerHTML = morseHTML(a) + '<div class="msep"></div>' + morseHTML(b);
  } else {
    $e("coup").innerHTML = '<span class="vide">Clique une pièce, puis sa case d\'arrivée.</span>';
    $e("morse").innerHTML = "";
  }
  const h = jeu.history();
  $e("histo").innerHTML = h.length
    ? h.reduce((s, c, k) => s + (k % 2 === 0 ? `<span class="n">${k / 2 + 1}.</span><span>${c}</span>` : `<span>${c}</span>`), "") + (h.length % 2 ? "<span></span>" : "")
    : '<span class="vide" style="grid-column:1/-1">Aucun coup joué.</span>';
  majEchecs();
}

// Activation des boutons (appelée aussi par index.html à la connexion)
function majEchecs() {
  const co = !!writer;
  $e("btnBras").disabled = !dernier || sequenceEnCours || !co;
  const n = Object.keys(poses).filter(k => /^[a-h][1-8]$/.test(k)).length;
  $e("jaugeAppr").style.width = (n / 64 * 100) + "%";
  $e("nbAppr").textContent = n;
  $e("poseHaut").classList.toggle("ok", !!poses.haut);
  $e("poseDef").classList.toggle("ok", !!poses.defausse);
  const s = caseAppr;
  $e("caseAppr").innerHTML = s
    ? `Case <b>${s.toUpperCase()}</b> — ${poses[s] ? "mémorisée : " + poses[s].join(" · ") : "pas encore apprise"}`
    : "Clique une case du plateau pour commencer.";
  $e("btnMemo").disabled = !s || !co;
  $e("btnAller").disabled = !s || !poses[s] || !co;
  $e("btnOubli").disabled = !s || !poses[s];
  $e("poseHaut").disabled = $e("poseDef").disabled = !co;
}

function memoriser(nom) {
  poses[nom] = angles.slice();
  sauverPoses();
  log(`Position « ${nom.toUpperCase()} » mémorisée : ${poses[nom].join(", ")}`, "info");
  dessiner();
}

// ---------- Exécution sur le bras ----------
// Envoie "i a" et attend la réponse "Servo i -> a deg"
function commande(i, a) {
  return new Promise((ok, ko) => {
    attente = { i, ok, ko, t: setTimeout(() => { attente = null; ko(new Error("pas de réponse de la carte")); }, 20000) };
    envoyer(`${i + 1} ${a}`, i);
  });
}

// Appelé par index.html pour chaque ligne reçue
function surLigne(l) {
  if (!attente) return;
  const m = l.match(/^Servo (\d) -> /);
  if (m && m[1] - 1 === attente.i) { clearTimeout(attente.t); const a = attente; attente = null; a.ok(); }
  else if (/^ARRET|Refuse|Erreur/.test(l)) { clearTimeout(attente.t); const a = attente; attente = null; a.ko(new Error(l)); }
}

async function allerPose(p) {
  for (let i = 0; i < p.length; i++) if (angles[i] !== p[i]) await commande(i, p[i]);
}

// Découpe un coup en déplacements physiques de pièces
function deplacements(m) {
  const d = [];
  if (m.captured) d.push([m.flags.includes("e") ? m.to[0] + m.from[1] : m.to, "defausse"]);
  d.push([m.from, m.to]);
  if (m.flags.includes("k")) d.push(["h" + m.from[1], "f" + m.from[1]]);   // petit roque
  if (m.flags.includes("q")) d.push(["a" + m.from[1], "d" + m.from[1]]);   // grand roque
  return d;
}

async function executerSurBras(m) {
  if (!writer) return log("Connecte l'Arduino pour faire jouer le bras.", "err");
  const dep = deplacements(m);
  const manque = [...new Set(dep.flat().concat("haut"))].filter(k => !poses[k]);
  if (manque.length) return log("Positions à apprendre d'abord : " + manque.map(k => k.toUpperCase()).join(", "), "err");

  const nomPose = k => k === "defausse" ? "la défausse" : k.toUpperCase();
  const etapes = [];
  dep.forEach(([a, b]) => etapes.push(
    ["Lever le bras", "haut"], [`Descendre sur ${nomPose(a)}`, a], ["Saisir la pièce — aimant à venir", null],
    ["Lever le bras", "haut"], [`Descendre sur ${nomPose(b)}`, b], ["Lâcher la pièce", null]));
  etapes.push(["Position haute", "haut"]);
  $e("etapes").innerHTML = etapes.map(e => `<li>${e[0]}</li>`).join("");
  const li = $e("etapes").children;

  sequenceEnCours = true; majEchecs();
  log(`Bras : coup ${m.from.toUpperCase()} → ${m.to.toUpperCase()}`, "info");
  try {
    for (let k = 0; k < etapes.length; k++) {
      li[k].className = "go";
      if (etapes[k][1]) await allerPose(poses[etapes[k][1]]);
      li[k].className = "ok";
    }
    log("Bras : coup terminé.", "info");
  } catch (e) { log("Séquence interrompue : " + e.message, "err"); }
  sequenceEnCours = false; majEchecs();
  if (m.promotion) log("Promotion : remplace le pion par une dame à la main.", "info");
}

// ---------- Boutons ----------
$e("btnNouv").onclick = () => { jeu.reset(); dernier = null; selection = null; cibles = []; $e("etapes").innerHTML = ""; dessiner(); };
$e("btnAnnul").onclick = () => { jeu.undo(); const h = jeu.history({ verbose: true }); dernier = h[h.length - 1] || null; selection = null; cibles = []; $e("etapes").innerHTML = ""; dessiner(); };
$e("btnBras").onclick = () => dernier && executerSurBras(dernier);
$e("modeAppr").onchange = e => { apprentissage = e.target.checked; $e("apprZone").hidden = !apprentissage; selection = null; cibles = []; dessiner(); };
$e("btnMemo").onclick = () => caseAppr && memoriser(caseAppr);
$e("btnAller").onclick = async () => { try { await allerPose(poses[caseAppr]); } catch (e) { log(e.message, "err"); } };
$e("btnOubli").onclick = () => { delete poses[caseAppr]; sauverPoses(); dessiner(); };
$e("poseHaut").onclick = () => memoriser("haut");
$e("poseDef").onclick = () => memoriser("defausse");
$e("btnExport").onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(poses, null, 1)], { type: "application/json" }));
  Object.assign(document.createElement("a"), { href: url, download: "positions_bras.json" }).click();
};
$e("btnImport").onclick = () => $e("fichier").click();
$e("fichier").onchange = async e => {
  try { poses = JSON.parse(await e.target.files[0].text()); sauverPoses(); log("Positions importées.", "info"); dessiner(); }
  catch { log("Fichier de positions invalide.", "err"); }
};

dessiner();
