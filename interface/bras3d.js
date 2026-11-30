// Vue 3D du bras (three.js r147, script classique : marche aussi en file://)
// Index i (0 à 5, comme servo_test.ino) = servo n° i+1 affiché et sur la photo.
//   1 : rotation de la base      2 : épaule        3 : coude
//   4 : inclinaison du tube      5 : rotation du bout du tube
//   6 : poignet (lève / baisse l'aimant)
// Unité : cm. À 90° (repos), chaque articulation est à son angle « zéro ».
(function () {
  const zone = document.getElementById("vue3d");
  if (!zone || !window.THREE) return;

  // Sens de rotation de chaque servo (mettre -1 si le modèle tourne à l'envers du vrai bras)
  const SENS = [1, -1, 1, -1, 1, 1];

  const W = () => zone.clientWidth, H = () => zone.clientHeight;
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setSize(W(), H());
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputEncoding = THREE.sRGBEncoding;
  zone.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, W() / H(), 0.5, 500);
  camera.position.set(40, 30, 52);
  const ctrl = new THREE.OrbitControls(camera, renderer.domElement);
  ctrl.target.set(6, 14, 0);
  ctrl.enableDamping = true;
  ctrl.minDistance = 12; ctrl.maxDistance = 120;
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
  function servo(axe = "z") {
    const g = new THREE.Group(), corps = new THREE.Group();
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

  // Socle + servo 0 (axe vertical)
  racine.add(boite(9, 0.4, 7, alu, 0, 0.2, 0));
  [[-3.8, -2.8], [3.8, -2.8], [-3.8, 2.8], [3.8, 2.8]].forEach(([x, z]) => { const p = cyl(0.35, 0.25, vis, 12); p.position.set(x, 0.5, z); racine.add(p); });
  // Servo 1 couché sous le plateau, axe de sortie vertical au centre du socle
  const s0 = servo("y"); s0.position.set(0, 4.6, 0); racine.add(s0);
  [-1, 1].forEach(k => racine.add(boite(4.6, 4.4, 0.25, alu, -1, 2.6, k * 1.25)));
  const j0 = new THREE.Group(); j0.position.y = 4.8; racine.add(j0); joints.push({ g: j0, axe: "y" });
  const plateau = cyl(2.6, 0.35, aluClair); plateau.position.y = 0.2; j0.add(plateau);

  // Support + servo 1 (épaule, axe horizontal Z)
  j0.add(etrier(2.6, 4.8));
  const s1 = servo("z"); s1.position.set(0, 3.2, 2.3); j0.add(s1);
  const j1 = new THREE.Group(); j1.position.set(0, 3.2, 0); j0.add(j1); joints.push({ g: j1, axe: "z" });

  // Bras 1 vers servo 2 (coude)
  const L1 = 10.5;
  const b1 = etrier(L1, 5); j1.add(b1);
  const s2 = servo("z"); s2.position.set(0, L1, 2.4); j1.add(s2);
  const j2 = new THREE.Group(); j2.position.set(0, L1, 0); j1.add(j2); joints.push({ g: j2, axe: "z" });

  // Bras 2 vers servo 3
  const L2 = 8.5;
  j2.add(etrier(L2, 4.6, 0.25, 2.4));
  const s3 = servo("z"); s3.position.set(0, L2, 2.2); j2.add(s3);
  const j3 = new THREE.Group(); j3.position.set(0, L2, 0); j2.add(j3); joints.push({ g: j3, axe: "z" });

  // Tube alu horizontal (+X) vers servo 4
  const LT = 13;
  const mors = boite(3, 2.6, 4.2, alu, 1.2, 0, 0); j3.add(mors);
  const tube = cyl(1.05, LT, aluClair); tube.rotation.z = -Math.PI / 2; tube.position.x = 2.5 + LT / 2; j3.add(tube);
  const j4 = new THREE.Group(); j4.position.x = 2.5 + LT; j3.add(j4); joints.push({ g: j4, axe: "x" });

  // Servo 4 : fait tourner le bout sur l'axe du tube
  const s4 = servo("x"); s4.position.set(-0.4, 0, 0); j4.add(s4);
  const bride = boite(1, 3.2, 4.6, alu, 0.6, 0, 0); j4.add(bride);
  const s5 = servo("z"); s5.position.set(3, 0, 2.5); j4.add(s5);
  [-1, 1].forEach(s => j4.add(boite(3.4, 2.4, 0.25, alu, 2.2, 0, s * 2.4)));
  const j5 = new THREE.Group(); j5.position.set(3, 0, 0); j4.add(j5); joints.push({ g: j5, axe: "z" });

  // Poignet + aimant (à venir)
  j5.add(etrier(3.6, 4.2, 0.25, 2).rotateZ(Math.PI));
  const aimant = new THREE.Group(); aimant.position.y = -4.2; j5.add(aimant);
  const disque = cyl(1.6, 0.9, new THREE.MeshStandardMaterial({ color: 0xd9a54a, metalness: 0.4, roughness: 0.4, transparent: true, opacity: 0.55 }));
  aimant.add(disque);
  const bord = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.CylinderGeometry(1.6, 1.6, 0.9, 24)), new THREE.LineDashedMaterial({ color: 0xd9a54a, dashSize: 0.3, gapSize: 0.2 }));
  bord.computeLineDistances(); aimant.add(bord);

  // ----- Étiquettes des servos -----
  function etiquette(txt) {
    const c = document.createElement("canvas"); c.width = c.height = 64;
    const x = c.getContext("2d");
    x.fillStyle = "#d9a54a"; x.beginPath(); x.arc(32, 32, 28, 0, 7); x.fill();
    x.fillStyle = "#1b1306"; x.font = "800 34px Manrope, sans-serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText(txt, 32, 34);
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false }));
    sp.scale.set(1.6, 1.6, 1); sp.renderOrder = 10; return sp;
  }
  [s0, s1, s2, s3, s4, s5].forEach((s, i) => { const e = etiquette(String(i + 1)); e.position.set(0, 2.4, 0); s.add(e); });

  // ----- Pilotage -----
  const cible = [90, 90, 90, 90, 90, 90], actuel = cible.slice();
  let actif = -1;
  const halo = new THREE.Color(0xd9a54a);

  function appliquer() {
    joints.forEach((j, i) => {
      actuel[i] += (cible[i] - actuel[i]) * 0.15;
      const r = THREE.MathUtils.degToRad(actuel[i] - 90) * SENS[i];
      j.g.rotation.set(0, 0, 0);
      j.g.rotation[j.axe] = r;
    });
    servos.forEach((s, i) => s.children[0].material.emissive?.set(i === actif ? halo : 0x000000));
  }
  // Chaque servo a son propre matériau pour pouvoir le surligner seul
  servos.forEach(s => { const m = noir.clone(); s.children[0].material = m; m.emissiveIntensity = 0.35; });

  window.bras3d = {
    angle(i, a) { cible[i] = a; },
    surbrillance(i) { actif = i; },
    vue() { camera.position.set(40, 30, 52); ctrl.target.set(6, 14, 0); },
  };

  new ResizeObserver(() => { renderer.setSize(W(), H()); camera.aspect = W() / H(); camera.updateProjectionMatrix(); }).observe(zone);
  (function boucle() {
    requestAnimationFrame(boucle);
    if (zone.offsetParent === null) return;   // onglet caché : on ne dessine pas
    appliquer(); ctrl.update(); renderer.render(scene, camera);
  })();
})();
