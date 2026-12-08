"""Plateau d'échecs MorseN'Chess pour impression 3D (STL en mm).
Zone de jeu 176 mm (8 cases de 22 mm) + bordure de 15 mm = 206 x 206 mm. A1 = coin foncé en bas à gauche.

  plateau_1_couleur.stl : une seule couleur ; cases foncées en relief de 0,6 mm
  multi_cadre.stl + multi_cases_claires.stl + multi_cases_foncees.stl :
      imprimante multicouleur (AMS, MMU...) : charger les 3 fichiers ensemble, une couleur chacun ;
      dessus parfaitement plat.
Chaque volume est fermé et aucun ne touche un autre par une simple arête (pas d'erreur au tranchage).
"""
import struct

CASE, N, BORD = 22.0, 8, 15.0
JEU = CASE * N                  # 176 mm
TOTAL = JEU + 2 * BORD          # 206 mm
EP = 3.0                        # épaisseur du plateau
RELIEF = 0.6                    # relief des cases foncées (version 1 couleur)
EP_CASE = 1.0                   # épaisseur des cases (version multicouleur)
JEU_CASE = 0.1                  # retrait de chaque case sur ses bords (les cases ne se touchent pas)


def quad(a, b, c, d):           # sommets dans le sens trigonométrique vus de l'extérieur
    return [(a, b, c), (a, c, d)]


def boite(x0, y0, z0, x1, y1, z1):
    P = lambda x, y, z: (x, y, z)
    return (quad(P(x0, y0, z0), P(x0, y1, z0), P(x1, y1, z0), P(x1, y0, z0)) +   # dessous
            quad(P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)) +   # dessus
            quad(P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)) +
            quad(P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)) +
            quad(P(x1, y1, z0), P(x0, y1, z0), P(x0, y1, z1), P(x1, y1, z1)) +
            quad(P(x0, y1, z0), P(x0, y0, z0), P(x0, y0, z1), P(x0, y1, z1)))


def bac(total, bord, ep, prof):
    """Plaque avec un logement carré au centre (le cadre) : un seul volume fermé."""
    o0, o1, i0, i1, zf = 0.0, total, bord, total - bord, ep - prof
    t = quad((o0, o0, 0), (o0, o1, 0), (o1, o1, 0), (o1, o0, 0))                 # dessous
    t += quad((o0, o0, 0), (o1, o0, 0), (o1, o0, ep), (o0, o0, ep))              # 4 côtés extérieurs
    t += quad((o1, o0, 0), (o1, o1, 0), (o1, o1, ep), (o1, o0, ep))
    t += quad((o1, o1, 0), (o0, o1, 0), (o0, o1, ep), (o1, o1, ep))
    t += quad((o0, o1, 0), (o0, o0, 0), (o0, o0, ep), (o0, o1, ep))
    O = [(o0, o0), (o1, o0), (o1, o1), (o0, o1)]
    I = [(i0, i0), (i1, i0), (i1, i1), (i0, i1)]
    for k in range(4):                                                            # dessus de la bordure
        a, b = O[k], O[(k + 1) % 4]; c, d = I[(k + 1) % 4], I[k]
        t += quad(a + (ep,), b + (ep,), c + (ep,), d + (ep,))
    for k in range(4):                                                            # parois du logement
        a, b = I[k], I[(k + 1) % 4]
        t += quad(b + (zf,), a + (zf,), a + (ep,), b + (ep,))
    t += quad((i0, i0, zf), (i1, i0, zf), (i1, i1, zf), (i0, i1, zf))             # fond du logement
    return t


def ecrire(nom, volumes):
    tris = [t for v in volumes for t in v]
    with open(nom, "wb") as f:
        f.write(b"MorseN'Chess plateau 206 mm".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            u = [b[i] - a[i] for i in range(3)]; v = [c[i] - a[i] for i in range(3)]
            n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            l = sum(x * x for x in n) ** 0.5 or 1.0
            f.write(struct.pack("<3f", *[x / l for x in n]))
            for s in (a, b, c):
                f.write(struct.pack("<3f", *s))
            f.write(b"\0\0")
    return volumes


def case(f, r, z0, z1, retrait):
    x0, y0 = BORD + f * CASE + retrait, BORD + r * CASE + retrait
    return boite(x0, y0, z0, x0 + CASE - 2 * retrait, y0 + CASE - 2 * retrait, z1)


fonce = lambda f, r: (f + r) % 2 == 0          # A1 foncée

fichiers = {
    # socle + cases foncées en relief, légèrement enfoncées dans le socle (fusion au tranchage)
    "plateau_1_couleur.stl": [boite(0, 0, 0, TOTAL, TOTAL, EP)] +
        [case(f, r, EP - 0.4, EP + RELIEF, 0.2) for f in range(N) for r in range(N) if fonce(f, r)],
    "multi_cadre.stl": [bac(TOTAL, BORD, EP, EP_CASE)],
    "multi_cases_claires.stl": [case(f, r, EP - EP_CASE, EP, JEU_CASE) for f in range(N) for r in range(N) if not fonce(f, r)],
    "multi_cases_foncees.stl": [case(f, r, EP - EP_CASE, EP, JEU_CASE) for f in range(N) for r in range(N) if fonce(f, r)],
}
for nom, vols in fichiers.items():
    ecrire(nom, vols)
    print(nom)
print("Plateau {:.0f} x {:.0f} mm, jeu {:.0f} mm, cases {:.0f} mm, bordure {:.0f} mm".format(TOTAL, TOTAL, JEU, CASE, BORD))
