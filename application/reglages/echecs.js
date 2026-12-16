/*
 * MorseN'Chess – onglet Échecs (version Dobot)
 * - Plateau jouable, règles vérifiées par chess.js
 * - Coup traduit en morse (ce que le visiteur tapera sur la Raspberry Pi)
 * - Le coup est découpé en déplacements de pièces, envoyés à pi/serveur.py
 * Utilise depuis index.html : etat, api(), logLocal(), posCase(), atteignable()
 */

const jeu = new Chess();
const FILES = "abcdefgh";
const PLEIN = { k:"♚", q:"♛", r:"♜", b:"♝", n:"♞", p:"♟" };
const CONTOUR = { k:"♔", q:"♕", r:"♖", b:"♗", n:"♘", p:"♙" };
const MORSE = { A:".-", B:"-...", C:"-.-.", D:"-..", E:".", F:"..-.", G:"--.", H:"....",
  1:".----", 2:"..---", 3:"...--", 4:"....-", 5:".....", 6:"-....", 7:"--...", 8:"---.." };

let selection = null, cibles = [], dernier = null, horsPortee = new Set(), sigPortee = "";
const $e = id => document.getElementById(id);

// ---------- Plateau ----------
function dessiner() {
  const pl = $e("plateau");
  pl.innerHTML = "";
  pl.classList.toggle("test", $e("modeTest").checked);
  const roiEchec = jeu.in_check() ? trouverRoi(jeu.turn()) : null;
  for (let r = 8; r >= 1; r--) for (let f = 0; f < 8; f++) {
    const sq = FILES[f] + r, p = jeu.get(sq);
    const d = document.createElement("div");
    d.className = "sq " + ((f + r) % 2 ? "l" : "d");
    if (dernier && (sq === dernier.from || sq === dernier.to)) d.classList.add("der");
    if (sq === selection) d.classList.add("sel");
    if (sq === roiEchec) d.classList.add("echec");
    if (horsPortee.has(sq)) d.classList.add("horsportee");
    const cb = cibles.find(m => m.to === sq);
    if (cb) d.classList.add("cible", ...(cb.captured ? ["prise"] : []));
    let h = "";
    if (f === 0) h += `<span class="co rk">${r}</span>`;
    if (r === 1) h += `<span class="co fi">${FILES[f]}</span>`;
    if (p) h += `<span class="pc ${p.color}"><i class="f">${PLEIN[p.type]}</i><i class="o">${CONTOUR[p.type]}</i></span>`;
    d.innerHTML = h;
    d.onclick = () => clic(sq);
    d.title = sq.toUpperCase() + (horsPortee.has(sq) ? " — hors de portée du Dobot" : "");
    pl.appendChild(d);
  }
  majPanneau();
}

function trouverRoi(c) {
  for (let r = 1; r <= 8; r++) for (const f of FILES) { const p = jeu.get(f + r); if (p && p.type === "k" && p.color === c) return f + r; }
}

function occupe() { return !!(etat?.tache && !etat.tache.fini); }

function clic(sq) {
  if ($e("modeTest").checked) {
    caseChoisie = sq.toUpperCase(); if ($e("caseMesure")) $e("caseMesure").value = caseChoisie;   // prête à être enregistrée
    if (etat?.connecte && !occupe()) api("aller", { case: sq }).catch(() => {});
    return;
  }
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

// Appelée à chaque rafraîchissement par index.html
function majEchecs() {
  $e("btnBras").disabled = !dernier || !etat?.connecte || occupe();
  // cases hors de portée (recalculées si le calibrage change)
  const c = etat?.calib;
  if (c) {
    const sig = JSON.stringify([c.A1, c.H1, c.A8, etat.portee]);
    if (sig !== sigPortee) {
      sigPortee = sig;
      horsPortee = new Set();
      for (let f = 0; f < 8; f++) for (let r = 0; r < 8; r++) if (!atteignable(...posCase(c, f, r))) horsPortee.add(FILES[f] + (r + 1));
      dessiner();
      return;
    }
  }
  // avancement du coup en cours
  const t = etat?.tache;
  if (t && t.libelle.startsWith("Coup")) {
    $e("etapes").innerHTML = t.etapes.map((e, k) =>
      `<li class="${k < t.etape ? "ok" : k === t.etape ? (t.fini && t.erreur ? "ko" : t.fini ? "ok" : "go") : ""}">${e}</li>`).join("");
  }
}

// ---------- Exécution sur le Dobot ----------
// Découpe un coup en déplacements physiques de pièces
function deplacements(m) {
  const d = [];
  if (m.captured) d.push([m.flags.includes("e") ? m.to[0] + m.from[1] : m.to, "defausse"]);   // prise (en passant comprise)
  d.push([m.from, m.to]);
  if (m.flags.includes("k")) d.push(["h" + m.from[1], "f" + m.from[1]]);   // petit roque
  if (m.flags.includes("q")) d.push(["a" + m.from[1], "d" + m.from[1]]);   // grand roque
  return d;
}

// Cases occupées avant le dernier coup : le bras tourne sa pince pour éviter ces pièces
function occupeesAvant() {
  const der = jeu.undo(), l = [];
  for (const f of FILES) for (let r = 1; r <= 8; r++) if (jeu.get(f + r)) l.push(f + r);
  if (der) jeu.move(der);
  return l;
}

async function executerSurBras(m) {
  if (!etat?.connecte) return logLocal("Connecte le Dobot (ou la simulation) pour jouer le coup.", "err");
  try {
    await api("coup", { deplacements: deplacements(m), occupees: occupeesAvant(), libelle: `Coup ${m.from.toUpperCase()} → ${m.to.toUpperCase()}` });
    if (m.promotion) logLocal("Promotion : remplace le pion par une dame à la main.", "info");
  } catch {}
}

// ---------- Boutons ----------
$e("btnNouv").onclick = () => { api("nouvelle_partie", {}).catch(() => {}); jeu.reset(); dernier = null; selection = null; cibles = []; $e("etapes").innerHTML = ""; dessiner(); };
$e("btnAnnul").onclick = () => { jeu.undo(); const h = jeu.history({ verbose: true }); dernier = h[h.length - 1] || null; selection = null; cibles = []; dessiner(); };
$e("btnBras").onclick = () => dernier && executerSurBras(dernier);
$e("modeTest").onchange = () => { selection = null; cibles = []; dessiner(); };

dessiner();
