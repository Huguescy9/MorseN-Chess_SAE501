// Vue 3D du bras (three.js r147, script classique : marche aussi en file://)
// Index i (0 à 5, comme servo_test.ino) = servo n° i+1 affiché et sur la photo.
//   1 : rotation de la base           2 : épaule (bras inférieur)
//   3 : coude, via la biellette       4 : rotation du tube sur lui-même
//   5 : poignet (bascule l'outil)     6 : rotation de l'outil (aimant)
// Unité : cm. À 90° (repos), chaque articulation est à son angle « zéro ».
(function () {
  const zone = document.getElementById("vue3d");
  if (!zone || !window.THREE) return;

  // Sens de rotation de chaque servo (mettre -1 si le modèle tourne à l'envers du vrai bras)
  const SENS = [1, -1, 1, -1, 1, 1];
  // Pose du vrai bras quand tous les servos sont à 90° (photos) : bras inférieur penché vers
  // l'arrière (~60° depuis la verticale), tube remontant vers l'avant (~50° au-dessus de l'horizontale).
  // Décalage en degrés ajouté à chaque articulation (servo 3 : angle absolu du tube).
  const DECALAGE = [0, 60, 50, 0, 0, 0];
  // Relevés sur le vrai bras : [angle du servo, angle réel de l'articulation en degrés].
  // La biellette et le montage ne transmettent pas le mouvement de façon proportionnelle :
  // on interpole entre ces points.
  //  - Servo 2 : inclinaison du bras inférieur depuis la verticale (+ = penché vers l'arrière).
  //    10° : à plat vers l'arrière · 90° : penché en arrière · 170° : vers l'avant, ~30° au-dessus de l'horizontale
  //  - Servo 3 (servo 2 à 90°) : angle du tube au-dessus de l'horizontale.
  const COURBE = {
    1: [[10, 90], [90, 60], [170, -60]],
    2: [[10, -12], [90, 50], [170, 90]],
  };
  function interpoler(c, a) {
    if (a <= c[0][0]) return c[0][1];
    for (let k = 1; k < c.length; k++) {
      if (a <= c[k][0]) { const [a0, t0] = c[k - 1], [a1, t1] = c[k]; return t0 + (t1 - t0) * (a - a0) / (a1 - a0); }
    }
    return c[c.length - 1][1];
  }

  const W = () => zone.clientWidth, H = () => zone.clientHeight;
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setSize(W(), H());
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputEncoding = THREE.sRGBEncoding;
  zone.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, W() / H(), 0.05, 500);
  camera.position.set(40, 30, 52);
  const ctrl = new THREE.OrbitControls(camera, renderer.domElement);
  ctrl.target.set(6, 14, 0);
  ctrl.enableDamping = true;
  ctrl.minDistance = 0.4; ctrl.maxDistance = 150; ctrl.zoomSpeed = 1.5;
  ctrl.maxPolarAngle = Math.PI * 0.49;
  ctrl.update();
  // Souris façon Blender (clic gauche ou clic molette) :
  //   glisser = orbite · Maj + glisser = déplacer la vue · Ctrl + glisser = zoom
  renderer.domElement.addEventListener("pointerdown", e => {
    // (en mode ROTATE, OrbitControls passe lui-même en déplacement quand Maj est enfoncée)
    const mode = e.ctrlKey ? THREE.MOUSE.DOLLY : THREE.MOUSE.ROTATE;
    ctrl.mouseButtons.LEFT = ctrl.mouseButtons.MIDDLE = mode;
  }, true);
  renderer.domElement.addEventListener("mousedown", e => { if (e.button === 1) e.preventDefault(); });  // pas de défilement auto du navigateur

  // Point de la scène sous la souris (null si on vise le vide)
  const ray = new THREE.Raycaster(), souris = new THREE.Vector2();
  function pointSous(e) {
    const r = renderer.domElement.getBoundingClientRect();
    souris.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(souris, camera);
    const hit = ray.intersectObjects(scene.children, true).find(h => h.object.isMesh && h.object.visible);
    return hit ? hit.point : null;
  }
  // Molette : zoom vers le point visé (comme Blender « zoom to mouse position »)
  zone.addEventListener("wheel", e => {
    e.preventDefault(); e.stopPropagation();
    const f = Math.pow(0.9, -Math.sign(e.deltaY) * Math.min(3, Math.abs(e.deltaY) / 100 || 1));
    let P = pointSous(e);
    if (!P) {  // dans le vide : point à la distance de la cible, dans la direction de la souris
      P = ray.ray.at(camera.position.distanceTo(ctrl.target), new THREE.Vector3());
    }
    if (f < 1 && camera.position.distanceTo(P) * f < 0.4) return;   // trop près
    if (f > 1 && camera.position.distanceTo(ctrl.target) * f > ctrl.maxDistance) return;
    camera.position.sub(P).multiplyScalar(f).add(P);
    ctrl.target.sub(P).multiplyScalar(f).add(P);
  }, { capture: true, passive: false });
  // Clic molette (sans glisser) : la vue se recentre en douceur sur le point cliqué
  let clicM = null, anim = null;
  renderer.domElement.addEventListener("pointerdown", e => { if (e.button === 1) clicM = [e.clientX, e.clientY]; });
  renderer.domElement.addEventListener("pointerup", e => {
    if (e.button !== 1 || !clicM) return;
    const bouge = Math.hypot(e.clientX - clicM[0], e.clientY - clicM[1]); clicM = null;
    if (bouge > 4) return;                         // c'était une orbite, pas un clic
    const P = pointSous(e); if (!P) return;
    const d = P.clone().sub(ctrl.target), t0 = performance.now();
    const cam0 = camera.position.clone(), tgt0 = ctrl.target.clone();
    anim = () => {
      const k = Math.min(1, (performance.now() - t0) / 300), s = k * k * (3 - 2 * k);
      camera.position.copy(cam0).addScaledVector(d, s); ctrl.target.copy(tgt0).addScaledVector(d, s);
      if (k >= 1) anim = null;
    };
  });

  // ----- Lumières -----
  scene.add(new THREE.HemisphereLight(0xfff4e0, 0x202228, 0.9));
  const sol = new THREE.DirectionalLight(0xffffff, 0.9);
  sol.position.set(20, 40, 18);
  sol.castShadow = true;
  sol.shadow.mapSize.set(2048, 2048);
  Object.assign(sol.shadow.camera, { left: -30, right: 30, top: 30, bottom: -30 });
  scene.add(sol);
  const contre = new THREE.DirectionalLight(0xd9a54a, 0.35);
  contre.position.set(-25, 15, -20);
  scene.add(contre);

  // ----- Matériaux -----
  const alu = new THREE.MeshStandardMaterial({ color: 0xb8bcc2, metalness: 0.5, roughness: 0.35 });
  const aluClair = new THREE.MeshStandardMaterial({ color: 0xd4d7db, metalness: 0.55, roughness: 0.25 });
  const noir = new THREE.MeshStandardMaterial({ color: 0x17181b, metalness: 0.2, roughness: 0.55 });
  const vis = new THREE.MeshStandardMaterial({ color: 0x8a8d92, metalness: 1, roughness: 0.3 });
  const bois = new THREE.MeshStandardMaterial({ color: 0x6b5236, roughness: 0.85 });

  const laitonMat = () => new THREE.MeshStandardMaterial({ color: 0xb08d3a, metalness: 0.8, roughness: 0.3 });
  function boite(w, h, d, mat, x = 0, y = 0, z = 0) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
    m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; return m;
  }
  function cyl(r, h, mat, seg = 32) {
    const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, seg), mat);
    m.castShadow = m.receiveShadow = true; return m;
  }

  // Servo métallique type MG996R : boîtier noir, pattes, palonnier alu sur l'axe.
  // L'axe de sortie est sur l'axe local +Z (ou celui donné), centré à l'origine du groupe.
  const servos = [];
  function servo(axe = "z", taille = 1) {
    const g = new THREE.Group(), corps = new THREE.Group();
    corps.scale.setScalar(taille);
    corps.add(boite(4.1, 2, 4, noir, -1, 0, -2.2));           // boîtier (axe décalé vers un bout)
    corps.add(boite(5.5, 0.25, 0.25, noir, -1, 0.85, -1.6));  // pattes de fixation
    corps.add(boite(5.5, 0.25, 0.25, noir, -1, -0.85, -1.6));
    const h = cyl(1.1, 0.35, aluClair); h.rotation.x = Math.PI / 2; h.position.z = -0.05; corps.add(h);
    const v = cyl(0.3, 0.2, vis, 12); v.rotation.x = Math.PI / 2; v.position.z = 0.2; corps.add(v);
    if (axe === "y") corps.rotation.x = -Math.PI / 2;
    if (axe === "x") corps.rotation.y = Math.PI / 2;
    g.add(corps);
    servos.push(corps);
    return g;
  }

  // Micro-servo MG90S debout : boîtier étroit et allongé, axe de sortie vers le bas (-Y).
  function microServo() {
    const g = new THREE.Group(), corps = new THREE.Group();
    corps.add(boite(1.25, 2.3, 2.4, noir, 0, 1.15, 0.45));            // boîtier (axe décalé vers un bout)
    corps.add(boite(1.25, 0.2, 3.3, noir, 0, 0.55, 0.45));            // pattes de fixation
    const h = cyl(0.55, 0.25, aluClair, 20); h.position.y = -0.12; corps.add(h);   // palonnier
    g.add(corps); servos.push(corps);
    return g;
  }

  // Équerre en U : deux flasques alu reliées par une traverse
  function etrier(longueur, ecart, epaisseur = 0.25, largeur = 2.6) {
    const g = new THREE.Group();
    [-1, 1].forEach(s => {
      const f = boite(largeur, longueur, epaisseur, alu, 0, longueur / 2, s * ecart / 2);
      g.add(f);
      for (let k = 1; k < 4; k++) {            // trous décoratifs
        const t = cyl(0.28, epaisseur + 0.02, noir, 12);
        t.rotation.x = Math.PI / 2; t.position.set(0, longueur * k / 4, s * ecart / 2); g.add(t);
      }
    });
    g.add(boite(largeur, 0.25, ecart, alu, 0, 0.12, 0));
    return g;
  }

  // ----- Table -----
  const table = boite(60, 1.2, 40, bois, 0, -0.6, 0);
  table.castShadow = false; scene.add(table);

  // ----- Chaîne cinématique -----
  const joints = [];
  const racine = new THREE.Group(); scene.add(racine);

  // D'après les photos du vrai bras :
  //   base : servo 1 (axe vertical) ; de chaque côté, servo 2 (épaule) et servo 3,
  //   qui pilote le coude à distance par une biellette (parallélogramme) ;
  //   au coude : servo 4, dans l'axe du tube, fait tourner le tube sur lui-même ;
  //   au bout du tube : servo 5 (MG90S, poignet) et servo 6 (MG90S, rotation de l'outil).

  // Socle fixe + servo 1 (axe vertical)
  racine.add(boite(10, 0.4, 8, alu, 0, 0.2, 0));
  [[-4.3, -3.3], [4.3, -3.3], [-4.3, 3.3], [4.3, 3.3]].forEach(([x, z]) => { const p = cyl(0.35, 0.25, vis, 12); p.position.set(x, 0.5, z); racine.add(p); });
  const moyeu = cyl(1.2, 0.8, alu); moyeu.position.y = 0.8; racine.add(moyeu);
  const j0 = new THREE.Group(); j0.position.y = 1.2; racine.add(j0); joints.push({ g: j0, axe: "y" });
  const plateau = cyl(3, 0.35, aluClair); plateau.position.y = 0.2; j0.add(plateau);
  // Servo 1 posé AU-DESSUS du plateau (il tourne avec la base), axe de sortie vers le bas
  const s0 = servo("y"); s0.position.set(0, 0.5, 0); s0.rotation.x = Math.PI; j0.add(s0);

  // Flasques de la base tournante, qui portent les servos 2 et 3
  const YS = 5.4, ZS = 3.3, XS = 1.8;             // hauteur, demi-écartement et avancée de l'axe d'épaule
  // Flasques TRIANGULAIRES (comme sur le vrai bras) : base large sur le plateau, pointe à l'avant
  // qui porte l'axe d'épaule.
  const tri = new THREE.Shape();
  tri.moveTo(-3.2, 0.4); tri.lineTo(3.4, 0.4); tri.lineTo(XS + 1.3, YS + 0.6);
  tri.absarc(XS, YS, 1.3, 0.5, Math.PI - 0.2, false); tri.lineTo(-3.2, 0.4);
  const triGeo = new THREE.ExtrudeGeometry(tri, { depth: 0.25, bevelEnabled: false });
  [-1, 1].forEach(k => {
    const f = new THREE.Mesh(triGeo, alu); f.castShadow = f.receiveShadow = true;
    f.position.z = k * (ZS - 0.9) - 0.125; j0.add(f);
    const t = cyl(0.35, 0.3, noir, 12); t.rotation.x = Math.PI / 2; t.position.set(-0.6, 2, k * (ZS - 0.9)); j0.add(t);  // trou d'allègement
  });
  // Boîtiers tournés vers l'extérieur, axes de sortie vers l'intérieur (comme sur le vrai bras)
  const s1 = servo("z"); s1.position.set(XS, YS, ZS); s1.rotation.y = Math.PI; j0.add(s1);    // servo 2, à gauche vu de face
  const s2 = servo("z"); s2.position.set(XS, YS, -ZS); j0.add(s2);                             // servo 3, à droite vu de face (côté biellette)

  // Servo 2 : épaule -> bras inférieur (vertical à 90°)
  const L1 = 10.5;
  const j1 = new THREE.Group(); j1.position.set(XS, YS, 0); j0.add(j1); joints.push({ g: j1, axe: "z" });
  j1.add(etrier(L1, 4.4));

  // Servo 3 : orientation du bras supérieur. Grâce au parallélogramme, elle est absolue :
  // le tube garde son inclinaison quand l'épaule bouge.
  const j2 = new THREE.Group(); j2.position.set(0, L1, 0); j1.add(j2); joints.push({ g: j2, axe: "z", absolu: true });
  const C = 2.6, ZB = -(ZS - 0.6);                 // longueur des manivelles, plan de la biellette
  j2.add(boite(C + 1.2, 1, 0.3, alu, -(C - 1.2) / 2, 0, ZB));        // levier du coude
  const manivelle = new THREE.Group(); manivelle.position.set(XS, YS, ZB); j0.add(manivelle);
  manivelle.add(boite(C + 1.2, 1, 0.3, alu, -(C - 1.2) / 2, 0, 0)); // manivelle du servo 3
  const biellette = cyl(0.3, 1, aluClair, 16); j0.add(biellette);
  const rotule = () => { const r = cyl(0.55, 0.5, vis, 16); r.rotation.x = Math.PI / 2; return r; };
  const rA = rotule(), rB = rotule(); j0.add(rA, rB);

  // Structure du coude : palier + plaque arrière. La biellette s'accroche au levier de cette structure.
  // Servo 4 fixé DERRIÈRE le coude, boîtier vers le bas ; son axe traverse jusqu'au tube (+X).
  const palier = cyl(0.7, 0.8, vis, 16); palier.rotation.x = Math.PI / 2; palier.position.z = ZB; j2.add(palier);
  j2.add(boite(0.3, 3, 4.8, alu, -1.5, 0, 0));                       // plaque arrière (porte le servo 4)
  const s3 = servo("x"); s3.position.set(-1.4, 0, 0); s3.rotation.x = Math.PI / 2; j2.add(s3);
  // Berceau du servo 4 : fond + joues latérales + longerons jusqu'au palier avant traversé par l'axe
  j2.add(boite(4.6, 0.25, 3, alu, -3.6, -3.25, 0));                  // fond du berceau
  [-1, 1].forEach(k => {
    j2.add(boite(4.6, 2.4, 0.25, alu, -3.6, -2.05, k * 1.15));       // joues du berceau
    j2.add(boite(3.4, 0.7, 0.25, alu, 0.1, -1.1, k * 1.7));          // longerons bas
    j2.add(boite(3.4, 0.7, 0.25, alu, 0.1, 1.1, k * 1.7));           // longerons hauts
  });
  j2.add(boite(0.3, 3, 3.6, alu, 1.75, 0, 0));                       // palier avant
  const bague = cyl(0.55, 0.5, vis, 16); bague.rotation.z = Math.PI / 2; bague.position.x = 2; j2.add(bague);
  const axe4 = cyl(0.3, 3.8, laitonMat(), 12); axe4.rotation.z = Math.PI / 2; axe4.position.x = 0.5; j2.add(axe4);
  const j3 = new THREE.Group(); j3.position.x = 2.4; j2.add(j3); joints.push({ g: j3, axe: "x" });
  j3.add(boite(0.8, 1.6, 1.6, laitonMat(), 0.4, 0, 0));              // coupleur laiton
  const LT = 13;
  const tube = cyl(1.05, LT, aluClair); tube.rotation.z = -Math.PI / 2; tube.position.x = 0.8 + LT / 2; j3.add(tube);

  // Bout du tube : chape + servo 5 (poignet, MG90S)
  const XB = 0.8 + LT;
  j3.add(boite(1, 3, 4.2, alu, XB + 0.5, 0, 0));
  [-1, 1].forEach(s => j3.add(boite(3.2, 2.6, 0.25, alu, XB + 2, 0, s * 2)));
  const s4 = servo("z", 0.55); s4.position.set(XB + 2.6, 0, 2.2); s4.rotation.y = Math.PI; j3.add(s4);   // boîtier à l'extérieur
  const j4 = new THREE.Group(); j4.position.set(XB + 2.6, 0, 0); j3.add(j4); joints.push({ g: j4, axe: "z" });

  // Poignet : cage (2 flasques + entretoises laiton) qui pivote dans la chape du tube (servo 5).
  // Le servo 6 (MG90S, étroit et allongé) est tenu debout dans la cage, axe vers le bas -> outil.
  [-1, 1].forEach(k => {
    j4.add(boite(0.25, 3.4, 2.9, alu, k * 0.8, 1, 0));                        // flasques de la cage
    [-1, 1].forEach(m => { const e = cyl(0.22, 1.6, laitonMat(), 12); e.rotation.z = Math.PI / 2; e.position.set(0, k > 0 ? 2.55 : -0.55, m * 1.15); j4.add(e); });  // entretoises
    const pivot = cyl(0.35, 0.8, vis, 12); pivot.rotation.x = Math.PI / 2; pivot.position.z = k * 1.7; j4.add(pivot);  // axes dans la chape
  });
  const s5 = microServo(); s5.position.set(0, -0.2, 0); j4.add(s5);
  const j5 = new THREE.Group(); j5.position.y = -0.9; j4.add(j5); joints.push({ g: j5, axe: "y" });
  const axe6 = cyl(0.2, 0.6, laitonMat(), 12); axe6.position.y = 0.35; j5.add(axe6);

  // Outil : disques empilés + aimant (à venir)
  [0, 0.5, 1].forEach((dy, k) => { const d = cyl(1.7 - k * 0.15, 0.2, aluClair); d.position.y = -dy; j5.add(d); });
  const ecrou = cyl(0.45, 1.6, vis, 6); ecrou.position.y = -0.6; j5.add(ecrou);
  const aimant = new THREE.Group(); aimant.position.y = -1.8; j5.add(aimant);
  const disque = cyl(1.4, 0.7, new THREE.MeshStandardMaterial({ color: 0xd9a54a, metalness: 0.4, roughness: 0.4, transparent: true, opacity: 0.55 }));
  aimant.add(disque);
  const bord = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.CylinderGeometry(1.4, 1.4, 0.7, 24)), new THREE.LineDashedMaterial({ color: 0xd9a54a, dashSize: 0.3, gapSize: 0.2 }));
  bord.computeLineDistances(); aimant.add(bord);

  // Biellette : recalculée à chaque image dans le repère de la base tournante
  const tmpQ = new THREE.Quaternion(), haut = new THREE.Vector3(0, 1, 0);
  // r3 : angle de la manivelle (servo 3) ; rt : angle réel du tube (levier du coude).
  function majBiellette(r1, r3, rt) {
    manivelle.rotation.z = r3;
    const zb = ZB - 0.35;
    const A = new THREE.Vector3(XS - C * Math.cos(r3), YS - C * Math.sin(r3), zb);
    const B = new THREE.Vector3(XS - L1 * Math.sin(r1) - C * Math.cos(rt), YS + L1 * Math.cos(r1) - C * Math.sin(rt), zb);
    const d = B.clone().sub(A);
    biellette.scale.y = d.length();
    biellette.position.copy(A).add(B).multiplyScalar(0.5);
    biellette.quaternion.copy(tmpQ.setFromUnitVectors(haut, d.normalize()));
    rA.position.copy(A); rB.position.copy(B);
  }

  // ----- Électronique (option) : Arduino Uno + breadboard + câbles des servos -----
  const elec = new THREE.Group(); elec.visible = false; scene.add(elec);
  const mat = c => new THREE.MeshStandardMaterial({ color: c, roughness: 0.6, metalness: 0.1 });
  const PINS_SERVO = [3, 5, 6, 9, 10, 11];

  // Breadboard (vue du dessus : texture avec trous et rails rouge/bleu)
  const BB = new THREE.Vector3(-13, 0, -7);           // centre
  const tex = (() => {
    const c = document.createElement("canvas"); c.width = 1024; c.height = 340;
    const x = c.getContext("2d");
    x.fillStyle = "#f2f0ea"; x.fillRect(0, 0, 1024, 340);
    x.fillStyle = "#cfccc4"; x.fillRect(0, 160, 1024, 20);             // rainure centrale
    [[8, "#d33"], [52, "#36c"], [288, "#d33"], [332, "#36c"]].forEach(([y, col]) => { x.fillStyle = col; x.fillRect(20, y, 984, 3); });
    x.fillStyle = "#555";
    const trou = (px, py) => x.fillRect(px - 3, py - 3, 6, 6);
    for (let i = 0; i < 60; i++) {
      const px = 30 + i * 16.3;
      [22, 38, 302, 318].forEach(py => { if (i % 6 !== 5) trou(px, py); });
      for (let r = 0; r < 5; r++) { trou(px, 70 + r * 17); trou(px, 196 + r * 17); }
    }
    return new THREE.CanvasTexture(c);
  })();
  const bbW = 16.5, bbD = 5.5;
  const bb = new THREE.Mesh(new THREE.BoxGeometry(bbW, 0.9, bbD), [mat(0xeeece6), mat(0xeeece6), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.8 }), mat(0xeeece6), mat(0xeeece6), mat(0xeeece6)]);
  bb.position.copy(BB).setY(0.45); bb.castShadow = bb.receiveShadow = true; elec.add(bb);
  const yBB = 0.92;
  const colX = k => BB.x - bbW / 2 + 0.5 + k * 0.263;  // colonne k (0..59)
  const rangZ = r => BB.z - bbD / 2 + bbD * (70 + r * 17) / 340;          // rangées a..e (0..4) puis f..j (5..9 -> +126 px)
  const rangZ2 = r => BB.z - bbD / 2 + bbD * (196 + r * 17) / 340;
  const railZ = py => BB.z - bbD / 2 + bbD * py / 340;                    // rails : 22/38 (haut), 302/318 (bas)

  // Arduino Uno
  const UNO = new THREE.Vector3(-13, 0, 5);
  const uno = new THREE.Group(); uno.position.copy(UNO); elec.add(uno);
  uno.add(boite(7.6, 0.4, 6.2, new THREE.MeshStandardMaterial({ color: 0xdfe6ea, transparent: true, opacity: 0.45 }), 0, 0.2, 0)); // support plexi
  // --- Carte Arduino Uno R3 : sérigraphie (texture canvas) + composants en relief ---
  // Implantation relevée sur une photo de face de l'Uno R3 (USB à gauche, broches numériques en haut).
  // Repère local : x ∈ [-3.45, 3.45] (USB/jack côté -x), z ∈ [-2.65, 2.65] (broches numériques côté -z).
  const PX = 200, px = x => (x + 3.45) * PX, pz = z => (z + 2.65) * PX;
  const xD = n => 3.0 - n * 0.254 - (n > 7 ? 0.25 : 0);                 // D0 (droite) .. D13
  const NOMS_ALIM = ["IOREF", "RESET", "3.3V", "5V", "GND", "GND", "Vin"];
  const xAlim = k => -0.35 + k * 0.254;                                 // IOREF .. Vin
  const xA = k => 1.67 + k * 0.26;                                      // A0 .. A5
  const ZH = 2.45;                                                      // rangées de barrettes (±)
  const sergraphie = (() => {
    const c = document.createElement("canvas"); c.width = 6.9 * PX; c.height = 5.3 * PX;
    const g = c.getContext("2d");
    // contour de l'Uno (encoche côté droit) sur fond transparent
    g.fillStyle = "#005a61";
    g.beginPath();
    g.moveTo(0, 0); g.lineTo(px(3.1), 0); g.lineTo(px(3.45), pz(-2.3)); g.lineTo(px(3.45), pz(2.0)); g.lineTo(px(3.1), c.height); g.lineTo(0, c.height); g.closePath(); g.fill();
    // pistes
    g.strokeStyle = "rgba(110,200,195,0.22)"; g.lineWidth = 5; g.lineJoin = "round";
    const piste = pts => { g.beginPath(); pts.forEach(([x, z], i) => i ? g.lineTo(px(x), pz(z)) : g.moveTo(px(x), pz(z))); g.stroke(); };
    piste([[-1.5, -0.9], [-0.6, -0.9], [-0.3, -0.4], [0.2, 0.2]]); piste([[-1.6, 0.05], [-0.8, 0.05], [-0.4, 0.5]]);
    piste([[-2.7, 0.75], [-2.0, 0.75], [-1.7, 1.2]]); piste([[-3.0, 1.8], [-2.3, 1.4], [-1.3, 1.4], [-0.6, 2.0]]);
    // vias
    g.fillStyle = "rgba(200,230,225,0.55)";
    for (let i = 0; i < 70; i++) { const x = -3 + ((i * 37) % 60) / 10, z = -2 + ((i * 53) % 40) / 10; g.beginPath(); g.arc(px(x), pz(z), 6, 0, 7); g.fill(); }

    g.fillStyle = "#fff"; g.strokeStyle = "#fff"; g.textAlign = "center"; g.textBaseline = "middle";
    const txt = (t, x, z, taille, rot = 0, poids = 700) => { g.save(); g.translate(px(x), pz(z)); g.rotate(rot); g.font = `${poids} ${taille}px "Arial Black", Arial, sans-serif`; g.fillText(t, 0, 0); g.restore(); };
    const encadre = (t, x, z, taille, fond = false) => {
      g.font = `700 ${taille}px Arial, sans-serif`; const w = g.measureText(t).width + 24, h = taille + 14;
      if (fond) { g.fillRect(px(x) - w / 2, pz(z) - h / 2, w, h); g.fillStyle = "#005a61"; txt(t, x, z, taille); g.fillStyle = "#fff"; }
      else { g.lineWidth = 4; g.strokeRect(px(x) - w / 2, pz(z) - h / 2, w, h); txt(t, x, z, taille); }
    };
    const V = -Math.PI / 2;
    // broches numériques (texte vertical sous la barrette)
    for (let n = 0; n < 14; n++) txt(([3, 5, 6, 9, 10, 11].includes(n) ? "~" : "") + n, xD(n), -2.0, 34, V);
    { // GND sur fond blanc, vertical (ne déborde pas sur le 13), texte centré au pixel près
      const xg = xD(13) - 0.254, cx = px(xg), cy = pz(-1.95);
      g.fillRect(cx - 18, cy - 50, 36, 100);
      g.save(); g.translate(cx, cy); g.rotate(V); g.textAlign = "center"; g.font = '700 22px "Arial Black", Arial, sans-serif';
      g.textBaseline = "alphabetic"; const m = g.measureText("GND");
      g.fillStyle = "#005a61"; g.fillText("GND", 0, (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2);
      g.restore(); g.fillStyle = "#fff"; g.textBaseline = "middle"; }
    txt("AREF", xD(13) - 0.508, -1.95, 26, V);
    txt("TX→", xD(1), -1.62, 22, V); txt("RX←", xD(0), -1.62, 22, V);
    g.fillRect(px(-0.9), pz(-1.73) - 2, px(2.9) - px(-0.9), 4);                 // trait "DIGITAL - PWM~"
    g.fillStyle = "#005a61"; g.fillRect(px(-0.05) - 190, pz(-1.73) - 22, 380, 44); g.fillStyle = "#fff";
    txt("DIGITAL - PWM~", -0.05, -1.73, 34);
    // alimentation + analogique (texte vertical au-dessus de la barrette du bas)
    NOMS_ALIM.forEach((t, k) => t === "GND" && k === 4 ? encadre("GND", xAlim(4) + 0.127, 1.98, 24, true) : t !== "GND" && txt(t, xAlim(k), 1.98, 22, V));
    for (let k = 0; k < 6; k++) txt("A" + k, xA(k), 1.98, 30, V);
    const xG = xAlim(1) - 0.14, xDr = xA(5) + 0.16;   // trait en équerre qui encadre RESET..A5 jusqu'à la barrette
    g.fillRect(px(xG), pz(1.64) - 2, px(xDr) - px(xG), 4);
    [xG, xDr].forEach(x => g.fillRect(px(x) - 2, pz(1.64) - 2, 4, (2.28 - 1.64) * PX));
    g.fillStyle = "#005a61"; g.fillRect(px(0.95) - 100, pz(1.64) - 22, 200, 44); g.fillRect(px(2.3) - 150, pz(1.64) - 22, 300, 44); g.fillStyle = "#fff";
    txt("POWER", 0.95, 1.64, 30); txt("ANALOG IN", 2.3, 1.64, 30);
    // logo (∞ avec - et +), nom, version
    g.lineWidth = 22;
    [[-0.08, "−"], [0.98, "+"]].forEach(([dx, s]) => { const cx = px(0.45) + (dx - 0.45) * 105 - 0, cy = pz(-1.18); g.beginPath(); g.arc(px(0.45) + (dx < 0.45 ? -55 : 55), cy, 50, 0, 7); g.stroke(); txt(s, (px(0.45) + (dx < 0.45 ? -55 : 55)) / PX - 3.45, -1.18, 64, 0, 900); });
    txt("®", 0.98, -1.5, 26);
    txt("ARDUINO", 0.45, -0.67, 58, 0, 900);
    g.lineWidth = 4; g.strokeRect(px(0.39) - 140, pz(-0.21) - 34, 280, 68);
    g.fillRect(px(0.39) - 140, pz(-0.21) - 34, 140, 68); g.fillStyle = "#005a61"; txt("UNO", 0.39 - 0.35, -0.21, 46, 0, 900); g.fillStyle = "#fff"; txt("R3", 0.39 + 0.35, -0.21, 46, 0, 900);
    txt("ARDUINO.CC", 1.9, 0.25, 22);
    // repères
    txt("RESET", -3.25, -2.36, 20, V); txt("ICSP", 3.05, -0.85, 22); txt("JP2", -1.35, -1.4, 18, V);
    txt("L", -0.55, -1.55, 26); txt("TX", -0.9, -0.95, 26); txt("RX", -0.9, -0.72, 26); txt("ON", 2.95, -0.95, 26);
    txt("RST_EN", -0.55, -0.05, 16, V);
    // empreintes : puce DIP, quartz, condensateurs
    g.lineWidth = 4; g.strokeRect(px(1.2 - 1.85), pz(1.0 - 0.52), 3.7 * PX, 1.04 * PX);
    // trous de fixation
    [[-1.3, -2.48], [3.15, -1.0], [3.15, 1.85], [-1.25, 2.5]].forEach(([x, z]) => { g.fillStyle = "#c9b27a"; g.beginPath(); g.arc(px(x), pz(z), 30, 0, 7); g.fill(); g.fillStyle = "#1c1c1c"; g.beginPath(); g.arc(px(x), pz(z), 19, 0, 7); g.fill(); });
    // pastilles CMS (petits composants)
    const cms = (x, z, w = 0.16, d = 0.09) => { g.fillStyle = "#c8c3b5"; g.fillRect(px(x - w / 2), pz(z - d / 2), w * PX, d * PX); g.fillStyle = "#2a2a2a"; g.fillRect(px(x - w / 4), pz(z - d / 2), w / 2 * PX, d * PX); };
    [[-2.6, -1.7], [-2.6, -1.45], [-2.0, -1.2], [-2.0, -0.9], [-0.4, -0.35], [-0.6, 0.1], [-0.35, 0.1], [-0.1, 0.1], [-1.9, 0.1],
     [0.95, 0.35], [1.4, 0.5], [2.1, 0.3], [2.6, -0.4], [2.6, -0.2], [-0.4, 0.7], [-1.0, 0.85], [-0.9, 1.15], [-2.25, 0.5], [-2.25, 1.0]].forEach(([x, z]) => cms(x, z));
    const t = new THREE.CanvasTexture(c); t.anisotropy = 8; return t;
  })();
  const pcb = boite(6.9, 0.16, 5.3, mat(0x005f66), 0, 0.48, 0); uno.add(pcb);
  const dessus = new THREE.Mesh(new THREE.PlaneGeometry(6.9, 5.3), new THREE.MeshStandardMaterial({ map: sergraphie, roughness: 0.65 }));
  dessus.rotation.x = -Math.PI / 2; dessus.position.y = 0.565; dessus.receiveShadow = true; uno.add(dessus);

  // Barrettes femelles avec leurs trous
  const trouMat = mat(0x2b2b2b);
  const barrette = (x0, x1, z) => {
    const a = Math.min(x0, x1), b = Math.max(x0, x1);
    uno.add(boite(b - a + 0.25, 0.85, 0.25, noir, (a + b) / 2, 0.98, z));
    for (let x = a; x <= b + 1e-6; x += 0.254) uno.add(boite(0.1, 0.02, 0.1, trouMat, x, 1.415, z));
  };
  barrette(xD(0), xD(7), -ZH); barrette(xD(8), xD(13) - 0.254 * 4, -ZH);        // D8..D13 + GND, AREF, SDA, SCL
  barrette(xAlim(0) - 0.254, xAlim(6), ZH); barrette(xA(0), xA(5), ZH);          // NC, IOREF..Vin | A0..A5

  // ATmega328P (DIP 28) dans son support, avec ses pattes et l'encoche
  uno.add(boite(3.7, 0.14, 1.0, noir, 1.2, 0.63, 1.0));                          // support
  uno.add(boite(3.55, 0.32, 0.72, mat(0x1d1d1f), 1.2, 0.86, 1.0));               // boîtier
  for (let k = 0; k < 14; k++) [-1, 1].forEach(s => uno.add(boite(0.09, 0.28, 0.1, vis, 1.2 - 1.65 + k * 0.254, 0.78, 1.0 + s * 0.41)));
  const encoche = cyl(0.1, 0.02, mat(0x0c0c0c), 16); encoche.position.set(1.2 + 1.7, 1.03, 1.0); uno.add(encoche);
  [0.55, 1.85].forEach(x => { const p = cyl(0.11, 0.02, mat(0x0c0c0c), 16); p.position.set(x, 1.03, 1.0); uno.add(p); });
  // ATmega16U2 (QFN, convertisseur USB) + ICSP du 16U2 + JP2
  uno.add(boite(0.55, 0.12, 0.55, mat(0x222225), -1.47, 0.62, -0.88));
  uno.add(boite(0.75, 0.5, 0.5, noir, -1.564, 0.81, -2.0));   // 3 colonnes le long de la barrette x 2 rangées, à côté du texte AREF
  for (let i = 0; i < 3; i++) [-1, 1].forEach(s => uno.add(boite(0.05, 0.3, 0.05, laitonMat(), -1.31 - i * 0.254, 1.18, -2.0 + s * 0.12)));
  // Quartz 16 MHz (HC-49 couché, ovale)
  const quartz = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.95, 20), mat(0xc8ccd0)); quartz.material.metalness = 0.9; quartz.material.roughness = 0.25;
  quartz.scale.set(1, 1, 0.55); quartz.rotation.z = Math.PI / 2; quartz.position.set(-1.64, 0.69, 0.04); uno.add(quartz);
  // Condensateurs électrolytiques CMS 47 µF / 25 V (corps alu + socle noir)
  [-1.68, -0.91].forEach(x => {
    uno.add(boite(0.66, 0.12, 0.66, noir, x, 0.62, 1.72));
    const cp = cyl(0.3, 0.55, mat(0xc9ccd0), 24); cp.material.metalness = 0.7; cp.position.set(x, 0.93, 1.72); uno.add(cp);
    const tete = cyl(0.3, 0.01, mat(0x2a2a2a), 24); tete.position.set(x, 1.21, 1.72); uno.add(tete);
  });
  // Régulateur 5 V (SOT-223) + petit régulateur 3.3 V
  uno.add(boite(0.65, 0.18, 0.7, noir, -2.72, 0.66, 0.75)); uno.add(boite(0.3, 0.06, 0.25, vis, -2.72, 0.6, 0.3));
  uno.add(boite(0.3, 0.12, 0.25, noir, -1.68, 0.63, 0.95));
  // Bouton reset, USB-B (dépasse du bord), jack d'alimentation (dépasse aussi)
  uno.add(boite(0.55, 0.22, 0.55, vis, -2.93, 0.67, -2.36));
  const bp = cyl(0.16, 0.18, mat(0xe6e0cc), 16); bp.position.set(-2.93, 0.86, -2.36); uno.add(bp);
  const usb = boite(1.7, 1.1, 1.2, new THREE.MeshStandardMaterial({ color: 0xb9bcc0, metalness: 0.9, roughness: 0.3 }), -3.4, 1.11, -1.18); uno.add(usb);
  uno.add(boite(0.05, 0.6, 0.75, noir, -4.26, 1.11, -1.18));                     // ouverture USB
  uno.add(boite(1.5, 1.05, 0.9, mat(0x141414), -3.06, 1.08, 1.8));
  const trouJack = cyl(0.22, 0.05, mat(0x050505), 16); trouJack.rotation.z = Math.PI / 2; trouJack.position.set(-3.82, 1.08, 1.8); uno.add(trouJack);
  // ICSP du 328P (2×3 à droite)
  uno.add(boite(0.5, 0.5, 0.75, noir, 3.05, 0.81, -0.25));
  for (let i = 0; i < 3; i++) [-1, 1].forEach(s => uno.add(boite(0.05, 0.3, 0.05, laitonMat(), 3.05 + s * 0.12, 1.18, -0.5 + i * 0.25)));
  // LED (ON verte allumée, L / TX / RX éteintes)
  const ledMat = (c, on) => new THREE.MeshStandardMaterial({ color: c, emissive: on ? c : 0x000000, emissiveIntensity: on ? 1.2 : 0 });
  uno.add(boite(0.16, 0.08, 0.1, ledMat(0x44ff66, true), 2.6, 0.6, -0.95));      // ON
  [[-0.75, -1.55], [-0.75, -0.95], [-0.75, -0.72]].forEach(([x, z]) => uno.add(boite(0.16, 0.08, 0.1, ledMat(0xfff4d8, false), x, 0.6, z)));
  // Position (monde) d'une broche numérique Dn et des broches 5V / GND
  const pinD = n => new THREE.Vector3(UNO.x + xD(n), 1.45, UNO.z - ZH);
  const pin5V = new THREE.Vector3(UNO.x + xAlim(3), 1.45, UNO.z + ZH), pinGND = new THREE.Vector3(UNO.x + xAlim(4), 1.45, UNO.z + ZH);
  // Câbles : USB (PC) et alimentation externe
  const cableFixe = (pts, col, r = 0.12) => { const m = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 40, r, 8), mat(col)); m.castShadow = true; elec.add(m); };
  cableFixe([new THREE.Vector3(UNO.x - 3.9, 1.05, UNO.z - 1.2), new THREE.Vector3(UNO.x - 7, 0.3, UNO.z - 1), new THREE.Vector3(UNO.x - 12, 0.3, UNO.z + 3)], 0x9a9ea4, 0.25);
  cableFixe([new THREE.Vector3(UNO.x - 3.7, 1.05, UNO.z + 1.9), new THREE.Vector3(UNO.x - 7, 0.3, UNO.z + 3), new THREE.Vector3(UNO.x - 10, 0.3, UNO.z + 9)], 0x1a1a1a, 0.25);

  // Fils Dupont : signal Arduino -> breadboard (colonne du servo), 5V/GND -> rails
  const fil = (a, b, col, h = 2) => {
    const m1 = a.clone().lerp(b, 0.3).setY(Math.max(a.y, b.y) + h), m2 = a.clone().lerp(b, 0.7).setY(Math.max(a.y, b.y) + h);
    cableFixe([a, a.clone().setY(a.y + 0.6), m1, m2, b.clone().setY(b.y + 0.6), b], col, 0.07);
  };
  const COLS = [8, 16, 24, 32, 40, 48];                                 // colonne de chaque servo sur la breadboard
  const COULEUR_SIGNAL = [0xffcc00, 0xff8800, 0x33bb55, 0x3388ff, 0xaa55ee, 0xffffff];
  PINS_SERVO.forEach((p, i) => fil(pinD(p), new THREE.Vector3(colX(COLS[i]), yBB, rangZ2(4)), COULEUR_SIGNAL[i], 2.5));
  fil(pin5V, new THREE.Vector3(colX(2), yBB, railZ(302)), 0xdd2222, 3);
  fil(pinGND, new THREE.Vector3(colX(3), yBB, railZ(318)), 0x111111, 3);

  // Câbles des servos (marron/rouge/orange), recalculés à chaque image car ils suivent le bras
  const COUL_SERVO = [0x5a3a22, 0xcc2222, 0xff8a1a];
  const nappes = servos.map(() => COUL_SERVO.map(c => { const m = new THREE.Mesh(new THREE.BufferGeometry(), mat(c)); m.castShadow = true; elec.add(m); return m; }));
  const pS = new THREE.Vector3();
  function majCables() {
    servos.forEach((s, i) => {
      s.getWorldPosition(pS);
      // marron -> rail GND, rouge -> rail +5V, orange (signal) -> colonne du servo (fil Dupont vers l'Arduino)
      const fins = [railZ(318), railZ(302), rangZ2(2)].map((z, k) => new THREE.Vector3(colX(COLS[i] + (k < 2 ? 2 + k : 0)), yBB, z));
      nappes[i].forEach((m, k) => {
        const dz = (k - 1) * 0.13;
        const a = pS.clone().add(new THREE.Vector3(0, 0, dz));
        const b = fins[k];
        const mid = a.clone().lerp(b, 0.5); mid.y = Math.max(0.35 + k * 0.1, Math.min(a.y, 4) * 0.4);
        const pts = [a, a.clone().lerp(mid, 0.4).setY(Math.max(a.y - 1.5, mid.y + 0.5)), mid, b.clone().setY(b.y + 1.2), b];
        m.geometry.dispose();
        m.geometry = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 32, 0.08, 6);
      });
    });
  }

  // ----- Étiquettes des servos -----
  function etiquette(txt) {
    const c = document.createElement("canvas"); c.width = c.height = 64;
    const x = c.getContext("2d");
    x.fillStyle = "#d9a54a"; x.beginPath(); x.arc(32, 32, 28, 0, 7); x.fill();
    x.fillStyle = "#1b1306"; x.font = "800 34px Manrope, sans-serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText(txt, 32, 34);
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false }));
    sp.scale.set(1.6, 1.6, 1); sp.renderOrder = 10; return sp;
  }
  [s0, s1, s2, s3, s4, s5].forEach((s, i) => {
    const e = etiquette(String(i + 1));
    if (i === 0) e.position.set(0, -4.6, 0);          // servo 1 retourné
    else if (i === 3) e.position.set(0, 0, -2.6);     // servo 4 basculé de 90°
    else if (i === 5) e.position.set(1.6, 2.2, 0);    // servo 6 (dans la cage du poignet)
    else e.position.set(0, i > 3 ? 1.8 : 2.4, 0);
    s.add(e);
  });

  // ----- Pilotage -----
  const cible = [90, 90, 90, 90, 90, 90], actuel = cible.slice();
  let actif = -1;
  const halo = new THREE.Color(0xd9a54a);

  const COUPLAGE = 0.9;   // part de l'inclinaison du bras inférieur reportée sur le tube (calée sur la photo servos 2 et 3 à 170°)
  // Pose le modèle pour des angles servo donnés (degrés)
  function poser(deg) {
    const r = deg.map((a, i) => {
      if (COURBE[i]) return THREE.MathUtils.degToRad(interpoler(COURBE[i], a));
      return THREE.MathUtils.degToRad((a - 90) * SENS[i] + DECALAGE[i]);
    });
    // Le tube n'est PAS maintenu par un vrai parallélogramme : quand le bras inférieur avance
    // (servo 2), le tube suit et s'incline d'autant (relevé : servos 2 et 3 à 170° -> tube ~30° sous l'horizontale).
    const manivelleServo3 = r[2];
    r[2] += COUPLAGE * (r[1] - THREE.MathUtils.degToRad(interpoler(COURBE[1], 90)));
    joints.forEach((j, i) => {
      j.g.rotation.set(0, 0, 0);
      j.g.rotation[j.axe] = j.absolu ? r[i] - r[1] : r[i];   // coude : angle du tube dans le repère de la base
    });
    majBiellette(r[1], manivelleServo3, r[2]);
  }

  // Anti-collision : plus petit angle du servo 3 qui garde le poignet et l'outil au-dessus de la table
  const MARGE_SOL = 1.2, boiteOutil = new THREE.Box3();
  function hauteurOutil(deg) {
    poser(deg); racine.updateMatrixWorld(true);
    return boiteOutil.setFromObject(j4).min.y;
  }
  function minServo3(deg) {
    const d = deg.slice();
    const a0 = Math.round(d[2]);
    d[2] = a0; if (hauteurOutil(d) >= MARGE_SOL) return a0;
    // angle sûr le plus proche, d'un côté ou de l'autre
    for (let e = 1; e <= 160; e++) for (const a of [a0 + e, a0 - e]) {
      if (a < 10 || a > 170) continue;
      d[2] = a; if (hauteurOutil(d) >= MARGE_SOL) return a;
    }
    return a0;
  }

  function appliquer() {
    actuel.forEach((_, i) => actuel[i] += (cible[i] - actuel[i]) * 0.15);
    poser(actuel);
    if (elec.visible) { racine.updateMatrixWorld(true); majCables(); }
    servos.forEach((s, i) => s.children[0].material.emissive?.set(i === actif ? halo : 0x000000));
  }
  // Chaque servo a son propre matériau pour pouvoir le surligner seul
  servos.forEach(s => { const m = noir.clone(); s.children[0].material = m; m.emissiveIntensity = 0.35; });

  window.bras3d = {
    // Si la pince toucherait la table, le servo 3 est relevé et l'interface prévenue (onCorrection)
    angle(i, a) {
      cible[i] = a;
      const min = minServo3(cible);
      poser(actuel);
      if (cible[2] !== min) { cible[2] = min; window.bras3d.onCorrection?.(2, min); }
    },
    surbrillance(i) { actif = i; },
    electronique(on) { elec.visible = on; if (on) { camera.position.set(30, 34, 48); ctrl.target.set(-4, 8, 0); } else this.vue(); },
    vue() { camera.position.set(40, 30, 52); ctrl.target.set(6, 14, 0); },
  };

  new ResizeObserver(() => { renderer.setSize(W(), H()); camera.aspect = W() / H(); camera.updateProjectionMatrix(); }).observe(zone);
  (function boucle() {
    requestAnimationFrame(boucle);
    if (zone.offsetParent === null) return;   // onglet caché : on ne dessine pas
    if (anim) anim(); appliquer(); ctrl.update(); renderer.render(scene, camera);
  })();
})();
