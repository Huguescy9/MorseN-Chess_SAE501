"""Test des trajectoires du bras en simulation (aucun matériel) : python3 test_trajets.py"""
import math, time
import serveur, dobot

journal = []
class Espion(dobot.DobotSimule):
    def __init__(self):
        dobot.DobotSimule.__init__(self); self.vitesse_mm_s = 5000.0
    def vitesse(self, p): pass
    def aller(self, x, y, z, r=0.0, mode=dobot.MOVJ):
        journal.append(("aller", (self.p["x"], self.p["y"], self.p["z"]), (x, y, z), mode))
        dobot.DobotSimule.aller(self, x, y, z, r, mode)
    def outil(self, actif, type_outil="pince"):
        journal.append(("pince", "fermer" if actif else "ouvrir", (self.p["x"], self.p["y"], self.p["z"])))

serveur.charger_calib()
hors = []
for f in "abcdefgh":
    for rg in "12345678":
        x, y = serveur.position_case(f + rg)
        try:
            for z in (serveur.calib["z_haut"], serveur.calib["z_prise"]): dobot.verifier_atteignable(x, y, z)
        except dobot.ErreurDobot:
            hors.append((f + rg).upper())
print("Avec calibration.json actuel (case {:.1f} mm) : {} cases hors de portée : {}".format(serveur.taille_case(), len(hors), " ".join(hors)))
# Plus grande case pour laquelle les 64 cases sont atteignables (plateau centré devant le Dobot)
def plateau(s, x0, zp=-40.0, zh=20.0):
    d = 3.5 * s
    c = dict(serveur.CALIB_DEFAUT); c.update({"A1": [x0, d], "H1": [x0, -d], "A8": [x0 + 7 * s, d], "H8": [x0 + 7 * s, -d], "z_prise": zp, "z_haut": zh})
    return c
def tout_atteignable(c):
    serveur.calib = c
    for f in "abcdefgh":
        for rg in "12345678":
            x, y = serveur.position_case(f + rg)
            for z in (c["z_haut"], c["z_prise"]):
                try: dobot.verifier_atteignable(x, y, z)
                except dobot.ErreurDobot: return False
    return True
meilleur = None
for s10 in range(150, 320, 5):
    s = s10 / 10
    for x0 in range(120, 260, 2):
        if tout_atteignable(plateau(s, x0)): meilleur = (s, x0); break
print("Plus grande case atteignable partout (z_prise=-40, z_haut=20) : {} mm, rangée 1 à x={} mm du Dobot".format(*meilleur) if meilleur else "aucune")
s, x0 = meilleur
serveur.calib = plateau(s - 1, x0 + 3)   # plateau de test, un peu sous la limite
serveur.bras = Espion(); serveur.recale = True
c = serveur.calib
zh, zp = c["z_haut"], c["z_prise"]
print("Calibrage : A1={} H1={} A8={} case={:.1f} mm, z_prise={} z_haut={}".format(c["A1"], c["H1"], c["A8"], serveur.taille_case(), zp, zh))

def jouer(plan):
    del journal[:]
    serveur.api("/api/coup", {"deplacements": plan, "libelle": "test"})
    while not serveur.tache["fini"]: time.sleep(0.01)
    assert not serveur.tache["erreur"], serveur.tache["erreur"]
    return list(journal)

def verifier(j, nom):
    ok = True
    for e in j:
        if e[0] != "aller": continue
        (x0, y0, z0), (x1, y1, z1), mode = e[1], e[2], e[3]
        horiz = math.hypot(x1 - x0, y1 - y0)
        if mode == dobot.MOVJ and serveur.z_min_articulaire((x0, y0, z0), (x1, y1, z1)) < zh - 1:
            print("  ERREUR : la courbe du mouvement articulaire descend sous la hauteur sûre", e); ok = False
        if horiz > 0.5 and min(z0, z1) < zh - 0.5:
            print("  ERREUR : déplacement horizontal à basse hauteur", e); ok = False
        if horiz <= 0.5 and abs(z1 - z0) > 0.5 and mode != dobot.MOVL:
            print("  ERREUR : montée/descente pas en ligne droite", e); ok = False
    for e in j:
        if e[0] == "pince" and abs(e[2][2] - zp) > 0.5:
            print("  ERREUR : pince actionnée hors de la hauteur de prise", e); ok = False
    seq = []
    for e in j:
        if e[0] == "pince": seq.append(e[1])
        elif abs(e[2][2] - zp) < 0.5: seq.append("descendre")
        elif e[3] == dobot.MOVL: seq.append("monter")
        else: seq.append("se déplacer" + (" (articulaire)" if e[3] == dobot.MOVJ else ""))
    print("{} : {}".format(nom, "OK" if ok else "ÉCHEC"))
    print("   " + " > ".join(seq))
    return ok

r = all([
    verifier(jouer([["g1", "f3"]]), "Coup simple G1→F3"),
    verifier(jouer([["d5", "defausse"], ["e4", "d5"]]), "Prise E4xD5 (pièce prise vers la défausse)"),
    verifier(jouer([["e1", "g1"], ["h1", "f1"]]), "Petit roque"),
    verifier(jouer([["a1", "h1"]]), "Grande traversée A1→H1 (près de la base)"),
    verifier(jouer([["a8", "h1"]]), "Diagonale A8→H1"),
])
serveur.api("/api/nouvelle_partie", {})
places = []
for k in range(3):
    jouer([["d5", "defausse"], ["e4", "d5"]])
    places.append(tuple(round(v, 1) for v in [e for e in journal if e[0] == "pince" and e[1] == "ouvrir"][0][2][:2]))
print("Places de défausse pour 3 prises : {} -> {}".format(places, "toutes différentes" if len(set(places)) == 3 else "ERREUR : même place"))
print("RÉSULTAT GLOBAL :", "OK" if r and len(set(places)) == 3 else "ÉCHEC")
