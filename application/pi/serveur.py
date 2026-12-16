#!/usr/bin/env python3
"""
MorseN'Chess - serveur local de la Raspberry Pi (compatible Python 3.4).

  - sert l'application (index.html, assets/) sur http://127.0.0.1:8080, uniquement en local ;
  - POST /quit : bouton « Quitter l'application » (mode encadrant) ;
  - /api/... : pilotage du Dobot Magician, repris du travail du groupe
    (dépôt Huguescy9/MorseN-Chess_SAE501, dobot/serveur.py), mêmes commandes.

Ajouts pour jouer de vraies parties :
  - connexion automatique au Dobot dès qu'il est branché en USB (/dev/ttyUSB* ou /dev/ttyACM*) ;
  - un coup n'est accepté que si le bras a été recalé (« Origine ») depuis sa connexion ;
  - la défausse a des emplacements : chaque pièce prise est posée à côté de la précédente,
    jamais sur une autre (sinon elle tomberait) ;
  - POST /api/nouvelle_partie remet la défausse à zéro.

La page de réglages (reglages/, réservée aux encadrants, sur PC) passe par ce même serveur : le jeu
et les réglages partagent une seule connexion au Dobot et un seul calibrage.

Calibrage : fichier calibration.json, à côté de ce programme (même format que celui du groupe).
"""

import glob
import json
import math
import os
import socketserver
import subprocess
import sys
import threading
import time
import traceback
from http.server import HTTPServer, SimpleHTTPRequestHandler

from dobot import (Dobot, DobotSimule, ErreurDobot, Interrompu, MOVJ, MOVL, RAYON_MAX, RAYON_MIN,
                   lister_ports, verifier_atteignable, verifier_trajet, angles,
                   BRAS_ARRIERE, AVANT_BRAS, DECALAGE_OUTIL)

ICI = os.path.dirname(os.path.abspath(__file__))
# Dossier de l'application : à côté du serveur (sur la Pi), sinon le dossier parent (sur le PC : prototype/)
APP = ICI if os.path.exists(os.path.join(ICI, "index.html")) else os.path.dirname(ICI)
FICHIER_CALIB = os.path.join(ICI, "calibration.json")
FICHIER_WIFI = os.path.join(ICI, "wifi.json")      # adresse du bras en Wi-Fi (propre à chaque réseau, hors du dépôt)
FILES = "abcdefgh"

CALIB_DEFAUT = {
    "A1": [151.5, 79.0], "H8": [300.4, -76.9], "H1": [148.0, -73.4], "A8": [303.9, 75.5],
    "defausse": [175.0, 120.0], "defausse_bac": True, "defausse_z": 60.0, "z_prise": -8.0, "z_haut": 30.0, "r": 0.0,
    "outil": "pince", "vitesse": 40, "calibres": [],
    # rayon_piece : la tige des pièces (Ø 8 mm, bague Ø 9,6), à la hauteur des doigts.
    # angle_r0 : direction des doigts quand r = 0. Réglé sur le vrai bras : r = 20 met les doigts en diagonale
    # des cases (r est absolu : r = J1 + J4, il ne dépend pas de la rotation de la base).
    # Encombrement de la pince pneumatique vue de dessus (mm) : le vérin dépasse d'un côté.
    # angle_r0 = direction du vérin (degrés, repère du Dobot) quand r = 0.
    "pince": {"rotation_auto": True, "angle_r0": 25.0,
              "verin_debut": 12.0, "verin_fin": 55.0, "verin_demi_largeur": 13.0,   # bloc argenté
              "doigts_demi_longueur": 20.0, "doigts_demi_largeur": 5.0,             # doigts ouverts
              "rayon_piece": 5.0, "rotation_max": 125.0},
}

HAUTEUR_PIECE = 33.0             # mm : toutes les pièces imprimées ont la même hauteur
ECART_MAX = 10                   # mm : écart autorisé pour finir de monter (cases espacées de 22 mm)

bras = None
recale = False                   # Origine faite depuis la connexion ?
echecs_pose = 0                  # réponses ratées d'affilée du Dobot
calib = dict(CALIB_DEFAUT)
tache = None                     # mouvement en cours (lu par l'application)
verrou_mvt = threading.Lock()    # un seul mouvement à la fois
journal = []
compteur = 0
defausse_n = 0                   # nombre de pièces déjà posées dans la défausse
partie = {"n": 0, "coups": []}   # partie en cours, partagée entre les écrans (jeu ouvert sur plusieurs PC)
outil_actif = False              # dernier ordre donné à la pince : True = fermée
auto = True                      # connexion automatique (en pause après « Déconnecter »)
verrou_connexion = threading.Lock()
REPOS = (200.0, 0.0)             # position de repos (x, y) : devant la base, à la hauteur sûre
# Suivi de la souris (page de réglages) : la page envoie la position pointée, une boucle y emmène le bras.
suivi = {"actif": False, "cible": None, "bas": False, "demande": None, "erreur": None, "outil": None}
VITESSE_SUIVI = 30               # % : vitesse limitée pendant le suivi


def noter(msg, niveau="info"):
    global compteur
    compteur += 1
    journal.append({"id": compteur, "t": time.strftime("%H:%M:%S"), "msg": msg, "niv": niveau})
    del journal[:-200]
    try:
        print("[{}] {}".format(niveau, msg))
        sys.stdout.flush()
    except Exception:
        pass


def charger_calib():
    global calib
    if os.path.exists(FICHIER_CALIB):
        with open(FICHIER_CALIB, encoding="utf-8") as f:
            c = dict(CALIB_DEFAUT)
            c.update(json.load(f))
            calib = c


def sauver_calib():
    with open(FICHIER_CALIB, "w", encoding="utf-8") as f:
        json.dump(calib, f, indent=2)


def coins_depuis_diagonale(diagonale="A1H8"):
    if diagonale == "A1H8":
        (ax, ay), (hx, hy) = calib["A1"], calib["H8"]
        cx, cy = (ax + hx) / 2, (ay + hy) / 2
        vx, vy = (hx - ax) / 2, (hy - ay) / 2
        calib["A8"] = [round(cx - vy, 1), round(cy + vx, 1)]
        calib["H1"] = [round(cx + vy, 1), round(cy - vx, 1)]
    else:
        (hx, hy), (ax, ay) = calib["H1"], calib["A8"]
        cx, cy = (ax + hx) / 2, (ay + hy) / 2
        vx, vy = (ax - hx) / 2, (ay - hy) / 2
        calib["A1"] = [round(cx - vy, 1), round(cy + vx, 1)]
        calib["H8"] = [round(cx + vy, 1), round(cy - vx, 1)]


def ajuster_plateau():
    """Recalcule les 4 coins pour que le plateau passe au plus près de toutes les cases mesurées
    (calib["mesures"] : {"b8": [x, y], ...}). Plateau carré : on cherche A1 (X, Y) et le pas d'une
    rangée (a, b) ; le pas d'une colonne est (b, -a). Une seule mesure : le plateau est seulement décalé."""
    mesures = calib.get("mesures") or {}
    if not mesures:
        return
    a1, a8 = calib["A1"], calib["A8"]
    a, b = (a8[0] - a1[0]) / 7, (a8[1] - a1[1]) / 7
    pts = [(FILES.index(c[0]), int(c[1]) - 1, xy) for c, xy in sorted(mesures.items())]
    if len(pts) == 1:
        f, r, (x, y) = pts[0]
        X, Y = x - r * a - f * b, y - r * b + f * a
    else:                                            # moindres carrés : x = X + r a + f b ; y = Y - f a + r b
        lignes = []
        for f, r, (x, y) in pts:
            lignes.append(([1.0, 0.0, r, f], x))
            lignes.append(([0.0, 1.0, -f, r], y))
        M = [[sum(l[0][i] * l[0][j] for l in lignes) for j in range(4)] + [sum(l[0][i] * l[1] for l in lignes)]
             for i in range(4)]
        for i in range(4):                           # élimination de Gauss
            p = max(range(i, 4), key=lambda k: abs(M[k][i]))
            M[i], M[p] = M[p], M[i]
            for k in range(4):
                if k != i:
                    q = M[k][i] / M[i][i]
                    M[k] = [u - q * v for u, v in zip(M[k], M[i])]
        X, Y, a, b = [M[i][4] / M[i][i] for i in range(4)]
    cote = math.hypot(a, b)
    if not 19 <= cote <= 25:                        # cases de 22 mm : une mesure sur la mauvaise case sort de là
        raise ErreurDobot("mesures incohérentes : elles donnent des cases de {:.1f} mm. "
                          "Vérifie le nom des cases mesurées".format(cote))
    r1 = lambda x, y: [round(x, 1), round(y, 1)]
    calib["A1"] = r1(X, Y)
    calib["A8"] = r1(X + 7 * a, Y + 7 * b)
    calib["H1"] = r1(X + 7 * b, Y - 7 * a)
    calib["H8"] = r1(X + 7 * (a + b), Y + 7 * (b - a))


def taille_case():
    (ax, ay), (hx, hy) = calib["A1"], calib["H8"]
    return math.hypot(hx - ax, hy - ay) / (7 * math.sqrt(2))


def position_case(case):
    """Centre d'une case (ex. 'e4'), calculé à partir de A1, H1 et A8."""
    if case == "defausse":
        return tuple(calib["defausse"])
    if len(case) != 2 or case[0] not in FILES or case[1] not in "12345678":
        raise ErreurDobot("case invalide : " + case)
    f, r = FILES.index(case[0]), int(case[1]) - 1
    a1, h1, a8 = calib["A1"], calib["H1"], calib["A8"]
    x = a1[0] + (h1[0] - a1[0]) * f / 7 + (a8[0] - a1[0]) * r / 7
    y = a1[1] + (h1[1] - a1[1]) * f / 7 + (a8[1] - a1[1]) * r / 7
    return x, y


BAC_DECALAGES = [(0, 0), (12, 0), (0, 12), (12, 12), (6, 6)]   # mm : les pièces tombent un peu à côté les unes des autres


def lacher_en_haut():
    """Pièces prises lâchées d'en haut dans un bac (True), ou posées une à une à côté du plateau (False)."""
    return bool(calib.get("defausse_bac", True))


def position_defausse(k):
    if lacher_en_haut():                         # bac : on vise le point calibré, en décalant un peu à chaque pièce
        dx, dy = calib["defausse"]
        ox, oy = BAC_DECALAGES[k % len(BAC_DECALAGES)]
        return dx + ox, dy + oy
    """Emplacement n° k de la défausse : des rangées de 4 places le long du plateau, chaque nouvelle
    rangée un peu plus loin du plateau (16 places). La première place est la position « defausse »
    calibrée. Chaque pièce prise a sa place : aucune n'est posée sur une autre."""
    a1, h1, a8 = calib["A1"], calib["H1"], calib["A8"]
    dx, dy = calib["defausse"]
    centre = ((h1[0] + a8[0]) / 2, (h1[1] + a8[1]) / 2)        # milieu du plateau
    u = ((a8[0] - a1[0]) / 7, (a8[1] - a1[1]) / 7)          # une case le long des rangées
    v = ((a1[0] - h1[0]) / 7, (a1[1] - h1[1]) / 7)          # une case perpendiculairement
    vers_centre = (centre[0] - dx, centre[1] - dy)
    if u[0] * vers_centre[0] + u[1] * vers_centre[1] < 0:   # la rangée part vers le plateau
        u = (-u[0], -u[1])
    if v[0] * vers_centre[0] + v[1] * vers_centre[1] > 0:   # la 2e rangée s'éloigne du plateau
        v = (-v[0], -v[1])
    par_rangee = int(calib.get("defausse_par_rangee", 4))
    i, j = k % par_rangee, k // par_rangee
    return dx + u[0] * i + v[0] * j, dy + u[1] * i + v[1] * j


# ---------- Mouvements ----------
def position_outil(j1, j2, j3):
    """Inverse de dobot.angles() : position (x, y, z) de l'outil pour des angles donnés (degrés)."""
    th, av = math.radians(90 - j2), math.radians(-j3)
    a = BRAS_ARRIERE * math.cos(th) + AVANT_BRAS * math.cos(av)
    z = BRAS_ARRIERE * math.sin(th) + AVANT_BRAS * math.sin(av)
    rayon = a + DECALAGE_OUTIL
    return rayon * math.cos(math.radians(j1)), rayon * math.sin(math.radians(j1)), z


def z_min_articulaire(depart, arrivee, pas=24):
    """Hauteur la plus basse de l'outil pendant un mouvement articulaire (MOVJ) : le Dobot fait
    varier ses angles en ligne droite, donc l'outil décrit une courbe qui peut descendre."""
    a0, a1 = angles(*depart), angles(*arrivee)
    if a0 is None or a1 is None:
        return -1e9
    return min(position_outil(*[u + (v - u) * k / pas for u, v in zip(a0, a1)])[2] for k in range(pas + 1))


def choisir_rotation(p, obstacles):
    """Rotation r de la pince au-dessus du point p=(x, y). r est absolu (il ne change pas quand la base
    tourne) : l'angle du calibrage, réglé pour que les doigts s'ouvrent en diagonale des cases, reste en
    diagonale sur tout le plateau, là où les pièces voisines sont le plus loin (31 mm au lieu de 22).
    On ne passe à l'autre diagonale (90° plus loin) que si les doigts y touchent moins de pièces.
    Renvoie (r, nombre de pièces que les doigts touchent encore)."""
    g, r0 = calib["pince"], calib["r"]
    j1 = math.degrees(math.atan2(p[1], p[0]))
    rp = g["rayon_piece"]
    meilleur = None
    for ecart in (0, 90, -90):
        r = r0 + ecart
        if abs(r - j1) > g["rotation_max"]:             # limite de l'articulation J4
            continue
        phi = math.radians(r + g["angle_r0"])
        ux, uy = math.cos(phi), math.sin(phi)
        doigts, marge = 0, 3.0
        for q in obstacles:
            dx, dy = q[0] - p[0], q[1] - p[1]
            libre = max(abs(dx * ux + dy * uy) - g["doigts_demi_longueur"],
                        abs(-dx * uy + dy * ux) - g["doigts_demi_largeur"]) - rp
            doigts += libre <= 0
            marge = min(marge, libre)
        cle = (doigts, -round(marge), abs(ecart))
        if meilleur is None or cle < meilleur[0]:
            meilleur = (cle, r)
    if meilleur is None:
        return r0, 0
    return round(meilleur[1], 1), meilleur[0][0]


def atteignable(x, y, z):
    try:
        verifier_atteignable(x, y, z)
        return True
    except ErreurDobot:
        return False


def dessus(x, y):
    """Où se placer au-dessus du point (x, y) : (hauteur à la verticale, point de passage).
    Près de la base (C1 à F1), le bras ne peut pas monter à la hauteur sûre à la verticale : il monte
    autant qu'il peut, puis finit de monter en s'écartant de quelques mm vers l'avant, avant
    d'arriver au-dessus des pièces voisines."""
    zh = calib["z_haut"]
    if atteignable(x, y, zh):
        return zh, (x, y)
    d = math.hypot(x, y)
    for k in range(1, ECART_MAX):
        if d and atteignable(x * (d + k) / d, y * (d + k) / d, zh):
            z = zh
            while z > calib["z_prise"] and not atteignable(x, y, z):
                z -= 0.5
            k += 1                                   # 1 mm de marge
            return z - 0.5, (x * (d + k) / d, y * (d + k) / d)
    verifier_atteignable(x, y, zh)                   # vraiment hors de portée : lève l'erreur expliquée


def verifier_hauteurs():
    """La pièce portée doit passer au-dessus des autres."""
    if calib["z_haut"] < calib["z_prise"] + HAUTEUR_PIECE + 3:
        raise ErreurDobot("hauteur sûre trop basse : elle doit dépasser la hauteur de prise d'au moins "
                          "{:.0f} mm (pièces de {:.0f} mm + 3 mm)".format(HAUTEUR_PIECE + 3, HAUTEUR_PIECE))


def monter(x, y, r):
    """Remonter à la verticale du point (x, y), autant que le bras le permet (hauteur sûre au plus)."""
    bras.aller(x, y, dessus(x, y)[0], r, MOVL)


def deplacement_haut(x, y, r):
    """Aller au-dessus de (x, y) à la hauteur sûre, sans jamais descendre vers les pièces :
    ligne droite si elle reste atteignable, sinon mouvement articulaire en montant d'abord
    de ce dont l'outil descendrait en route."""
    zh = calib["z_haut"]
    z_arrivee, (xp, yp) = dessus(x, y)               # vérifié avant de bouger
    p = bras.pose()
    z_depart, (xd, yd) = dessus(p["x"], p["y"])
    if abs(p["z"] - z_depart) > 0.5:                 # d'abord se mettre en hauteur, à la verticale
        bras.aller(p["x"], p["y"], z_depart, p["r"], MOVL)
    if math.hypot(x - p["x"], y - p["y"]) < 0.5:
        if abs(p["r"] - r) > 0.5:                    # même endroit : on tourne seulement la pince
            bras.aller(x, y, z_arrivee, r, MOVL)
        return
    if z_depart < zh:                                # près de la base : finir de monter en s'écartant
        bras.aller(xd, yd, zh, p["r"], MOVL)
    traverser((xd, yd), (xp, yp), p["r"], r)
    if z_arrivee < zh:
        bras.aller(x, y, z_arrivee, r, MOVL)


def traverser(a, b, ra, r):
    """Déplacement horizontal de a à b, à la hauteur sûre."""
    (xa, ya), (x, y), zh = a, b, calib["z_haut"]
    try:
        verifier_trajet((xa, ya, zh), (x, y, zh), MOVL)
        bras.aller(x, y, zh, r, MOVL)                # ligne droite à hauteur constante
        return
    except ErreurDobot:
        pass                                         # trop près de la base en ligne droite
    z = zh
    for _ in range(4):                               # on monte jusqu'à ce que la courbe reste au-dessus de zh
        creux = zh - z_min_articulaire((xa, ya, z), (x, y, z))
        if creux <= 1:
            break
        z += creux + 3
    if z > zh:
        bras.aller(xa, ya, z, ra, MOVL)
    bras.aller(x, y, z, r, MOVJ)
    if z > zh:
        bras.aller(x, y, zh, r, MOVL)


def actionner_outil(actif):
    global outil_actif
    if actif:
        outil_actif = True                           # noté avant : en cas de panne, on la suppose fermée
    bras.outil(actif, calib["outil"])
    time.sleep(0.6)                                  # le temps que la pince se ferme ou s'ouvre
    if not actif:
        bras.outil_repos(calib["outil"])             # la pompe est coupée
        outil_actif = False


def arreter_suivi(raison=None):
    """Coupe le suivi de la souris et remet la vitesse normale."""
    if not suivi["actif"]:
        return
    suivi.update(actif=False, cible=None, demande=None, outil=None)
    if bras:
        try:
            bras.vitesse(calib["vitesse"])
        except ErreurDobot:
            pass
    noter("Suivi de la souris : désactivé" + (" ({})".format(raison) if raison else ""))


def boucle_suivi():
    """Emmène le bras vers la dernière position de la souris, à la hauteur sûre.
    Clic gauche = descendre, clic droit = remonter."""
    derniere = None
    while True:
        time.sleep(0.05)
        if not (suivi["actif"] and bras):
            derniere = None
            continue
        if not verrou_mvt.acquire(False):            # un autre mouvement est en cours
            continue
        try:
            if not suivi["actif"]:                   # coupé entre-temps : ne plus bouger
                continue
            demande, cible = suivi["demande"], suivi["cible"]
            if suivi["outil"] is not None:
                actif, suivi["outil"] = suivi["outil"], None
                actionner_outil(actif)
            elif demande:
                suivi["demande"] = None
                if demande == "descendre" and not suivi["bas"]:
                    p = bras.pose()
                    suivi["bas"] = True              # noté avant : en cas de panne, il faudra remonter
                    bras.aller(p["x"], p["y"], calib["z_prise"], calib["r"], MOVL)
                elif demande == "monter":
                    p = bras.pose()
                    monter(p["x"], p["y"], calib["r"])
                    suivi["bas"] = False
            elif cible and not suivi["bas"] and cible != derniere:
                derniere = cible
                deplacement_haut(cible[0], cible[1], calib["r"])
            suivi["erreur"] = None
        except Interrompu:
            if hasattr(bras, "debloquer"):           # un ordre a pu partir juste après l'arrêt
                bras.debloquer()
            arreter_suivi("arrêt d'urgence")
        except ErreurDobot as e:
            if str(e) != suivi["erreur"]:            # pas de répétition dans le journal
                noter("Suivi : {}".format(e), "err")
            suivi["erreur"] = str(e)
        except Exception as e:
            noter("Suivi : {} : {}".format(type(e).__name__, e), "err")
            arreter_suivi("erreur")
        finally:
            verrou_mvt.release()


def executer(libelle, etapes):
    """Exécute une liste d'étapes (texte, fonction) dans un fil séparé."""
    global tache
    if not bras:
        raise ErreurDobot("Dobot non connecté")
    if suivi["actif"]:
        arreter_suivi("autre mouvement lancé")
        libre = verrou_mvt.acquire(True, 5)          # on laisse finir le petit déplacement du suivi
    else:
        libre = verrou_mvt.acquire(False)
    if not libre:
        raise ErreurDobot("un mouvement est déjà en cours")
    bras.arret.clear()
    tache = {"libelle": libelle, "etapes": [e[0] for e in etapes], "etape": 0, "fini": False, "erreur": None}

    def fil():
        try:
            for k, (texte, action) in enumerate(etapes):
                tache["etape"] = k
                action()
            tache["etape"] = len(etapes)
            noter("{} : terminé".format(libelle))
        except Interrompu:
            if hasattr(bras, "debloquer"):      # un ordre a pu partir juste après l'arrêt : on vide la file une 2e fois
                bras.debloquer()
            tache["erreur"] = "arrêt d'urgence"
            noter("{} : interrompu par l'arrêt d'urgence".format(libelle), "err")
        except Exception as e:
            tache["erreur"] = str(e)
            noter("{} : {}".format(libelle, e), "err")
        finally:
            tache["fini"] = True
            verrou_mvt.release()

    threading.Thread(target=fil, daemon=True).start()


def etapes_trajet(x, y, z, r, libelle):
    """Aller en (x, y, z) sans rien accrocher : monter à la hauteur sûre, se déplacer, descendre."""
    def action():
        deplacement_haut(x, y, r)
        if abs(z - calib["z_haut"]) > 0.5:
            bras.aller(x, y, z, r, MOVL)
    return [(libelle, action)]


def etapes_deplacement(a, b, nom_a, nom_b, ra=None, rb=None, z_lacher=None):
    """Prendre la pièce en a=(x, y) et la poser en b=(x, y).
    Toujours : monter, aller au-dessus, descendre à la verticale, saisir, remonter, aller au-dessus
    de l'arrivée, descendre à la verticale, lâcher, remonter. Les trajets horizontaux se font
    à la hauteur sûre (z_haut), au-dessus de toutes les pièces : aucune n'est accrochée.
    z_lacher : la pièce est lâchée à cette hauteur au lieu d'être posée (défausse en bac)."""
    (xa, ya), (xb, yb) = a, b
    zh, zp, outil = calib["z_haut"], calib["z_prise"], calib["outil"]
    ra = calib["r"] if ra is None else ra          # rotation de la pince à la prise et à la pose
    rb = calib["r"] if rb is None else rb
    saisir = "Aspirer la pièce" if outil == "ventouse" else "Fermer la pince"
    lacher = "Relâcher la pièce" if outil == "ventouse" else "Ouvrir la pince"

    return etapes_trajet(xa, ya, zh, ra, "Au-dessus de " + nom_a) + [
        ("Descendre sur " + nom_a, lambda: bras.aller(xa, ya, zp, ra, MOVL)),
        (saisir, lambda: actionner_outil(True)),
        ("Remonter", lambda: monter(xa, ya, ra)),
        ("Au-dessus de " + nom_b, lambda: deplacement_haut(xb, yb, rb)),
        ("Descendre sur " + nom_b, lambda: bras.aller(xb, yb, zp, rb, MOVL)) if z_lacher is None else
        ("Au-dessus du bac", lambda: bras.aller(xb, yb, z_lacher, rb, MOVL)),
        (lacher, lambda: actionner_outil(False)),
        ("Remonter", lambda: monter(xb, yb, rb)),
    ]


# ---------- Connexion automatique ----------
def adresse_wifi():
    """Dernière adresse Wi-Fi connue du bras, ou None."""
    try:
        with open(FICHIER_WIFI, encoding="utf-8") as f:
            return json.load(f).get("ip")
    except (OSError, IOError, ValueError):
        return None


def retenir_wifi(ip):
    if ip and ip != "0.0.0.0" and ip != adresse_wifi():
        with open(FICHIER_WIFI, "w", encoding="utf-8") as f:
            json.dump({"ip": ip}, f)
        noter("Adresse Wi-Fi du bras retenue : {}".format(ip))


def adresse_valide(a):
    parts = str(a).split(".")
    return len(parts) == 4 and all(p.isdigit() and int(p) < 256 for p in parts)


def ports_candidats():
    """Où un Dobot peut se trouver : ports USB-série (on écarte le Bluetooth et l'Arduino), puis Wi-Fi."""
    if sys.platform.startswith("linux"):
        usb = sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))
    else:
        usb = [p["port"] for p in lister_ports()
               if not any(m in (p["nom"] or "") for m in ("Bluetooth", "Arduino"))]
    ip = adresse_wifi()
    return usb + (["wifi:" + ip] if ip else [])


def connexion_auto():
    """Se connecte tout seul au Dobot dès qu'il est branché et allumé (Raspberry Pi ou PC)."""
    global bras, recale
    deja_essayes = {}                           # port -> heure du dernier essai
    signales = set()                            # bras Wi-Fi absent : signalé une seule fois
    while True:
        time.sleep(3)
        if bras is not None:
            deja_essayes.clear()
            continue
        for port in ports_candidats():
            if time.time() - deja_essayes.get(port, 0) < 20:   # un essai toutes les 20 s par port
                continue
            with verrou_connexion:                  # jamais en même temps que « Connecter » (page de réglages)
                if bras is not None or not auto:
                    break
                deja_essayes[port] = time.time()
                try:
                    b = Dobot(port)
                    b.vitesse(calib["vitesse"])
                    bras, recale = b, False
                    signales.clear()
                    noter("Dobot connecté sur {} : fais « Recaler le bras » avant de jouer".format(port))
                    break
                except Exception as e:
                    if port not in signales:
                        noter("Pas de Dobot sur {} ({})".format(port, e), "err")
                    if port.startswith("wifi:"):
                        signales.add(port)


def degager():
    """Avant le recalage : monter à la verticale, autant que le bras le permet. Le recalage fait
    tourner la base ; un bras resté bas, près du socle, le taperait en tournant."""
    p = bras.pose()
    x, y, r = p["x"], p["y"], p["r"]
    cible = max(calib["z_haut"], 60.0)
    if p["z"] >= cible - 1:
        return
    z = cible
    while z > p["z"] + 2:
        try:
            verifier_trajet((x, y, p["z"]), (x, y, z), MOVL)
            bras.aller(x, y, z, r, MOVL)
            noter("Recalage : bras monté à z = {:.0f} avant de tourner".format(z))
            d = math.hypot(x, y)
            if z < cible - 1 and 0 < d < 200:            # trop près du socle : s'en écarter tout droit, puis monter
                k = 200 / d
                try:
                    verifier_trajet((x, y, z), (x * k, y * k, z), MOVL)
                    bras.aller(x * k, y * k, z, r, MOVL)
                    bras.aller(x * k, y * k, cible, r, MOVL)
                    noter("Recalage : bras écarté du socle et monté à z = {:.0f}".format(cible))
                except ErreurDobot:
                    pass
            return
        except ErreurDobot:
            z -= 5
    noter("Recalage : le bras ne peut pas monter d'ici (trop près du socle ?). "
          "S'il risque de taper, touche ARRÊT et lève-le à la main.", "err")


def fermer_bras():
    """Ferme la connexion, sauf pendant un mouvement."""
    global bras, recale
    if tache and not tache["fini"]:
        raise ErreurDobot("un mouvement est en cours : attends la fin ou touche ARRÊT")
    arreter_suivi()
    if bras:
        bras.fermer()
    bras, recale = None, False


# ---------- API ----------
def api(chemin, donnees):
    global bras, tache, recale, defausse_n, echecs_pose, auto, partie
    if chemin == "/api/etat":
        pose, b = None, bras                         # b : une autre page peut fermer la liaison entre-temps
        if b:
            try:
                pose = b.pose_affichee()
                echecs_pose = 0
            except ErreurDobot as e:
                if getattr(b, "sans_fil", False):    # Wi-Fi : perdu s'il est muet depuis 6 s
                    perdu = b.muet_depuis and time.time() - b.muet_depuis > 6
                else:
                    # une réponse ratée de temps en temps arrive sur le vrai Dobot : on ne le déclare
                    # déconnecté (et à recaler) qu'après 3 échecs d'affilée
                    echecs_pose += 1
                    perdu = echecs_pose >= 3
                    try:
                        (getattr(b.ser, 'reset_input_buffer', None) or b.ser.flushInput)()
                    except Exception:
                        pass
                if perdu and bras is b:
                    noter(str(e), "err")
                    b.fermer()
                    bras, recale, echecs_pose = None, False, 0      # débranché ou éteint : on se reconnectera
                    arreter_suivi("Dobot débranché")
        return {"connecte": bool(bras), "simulation": bool(bras and bras.simulation),
                "recale": recale or bool(bras and bras.simulation),
                "port": bras.port if bras else None, "pose": pose, "calib": calib,
                "portee": [RAYON_MIN, RAYON_MAX], "defausse_n": defausse_n,
                "outil_actif": outil_actif, "partie": partie, "suivi": {"actif": suivi["actif"], "bas": suivi["bas"]},
                "tache": tache, "journal": journal[-60:]}

    if chemin == "/api/ports":
        ip = adresse_wifi()
        return {"ports": lister_ports() + ([{"port": "wifi:" + ip, "nom": "Wi-Fi"}] if ip else []), "wifi": ip}

    if chemin == "/api/connecter":
        with verrou_connexion:
            fermer_bras()
            port = str(donnees.get("port") or "simulation").strip()
            if port.startswith("wifi:") and not adresse_valide(port[5:]):
                raise ErreurDobot("adresse Wi-Fi invalide : " + port[5:])
            nouveau = DobotSimule() if port == "simulation" else Dobot(port)
            try:
                nouveau.vitesse(calib["vitesse"])
            except Exception:
                nouveau.fermer()                     # sinon le port reste bloqué
                raise
            bras, recale, auto = nouveau, False, True
        if port.startswith("wifi:"):
            retenir_wifi(port[5:])
        noter("Connecté : " + ("simulation" if nouveau.simulation else port))
        return {"ok": True}

    if chemin == "/api/deconnecter":                 # libère le port USB (ex. pour DobotStudio)
        with verrou_connexion:
            fermer_bras()
            auto = False
        noter("Déconnecté")
        return {"ok": True}

    if chemin == "/api/jeu":                         # le jeu s'ouvre : il lui faut le vrai bras
        with verrou_connexion:
            arreter_suivi("retour au jeu")
            if bras and bras.simulation and (not tache or tache["fini"]):
                fermer_bras()
            auto = True
        return {"ok": True}

    if chemin == "/api/stop":
        if bras:
            bras.arreter()                           # d'abord arrêter, le reste ensuite
        arreter_suivi("arrêt d'urgence")
        noter("ARRÊT D'URGENCE", "err")
        return {"ok": True}

    if chemin == "/api/partie":                      # {"nouvelle": true} ou {"n", "i", "coup"}
        if donnees.get("nouvelle"):
            partie = {"n": partie["n"] + 1, "coups": []}
        elif donnees.get("n") == partie["n"] and donnees.get("i") == len(partie["coups"]):
            partie["coups"].append(donnees["coup"])
        else:
            raise ErreurDobot("coup refusé : la partie a changé sur un autre écran")
        return partie

    if chemin == "/api/nouvelle_partie":
        defausse_n = 0
        noter("Nouvelle partie : défausse remise à zéro")
        return {"ok": True}

    if chemin == "/api/calib_oublier":               # {"case": "b8"} ou {"tout": true}
        avant = dict(calib), dict(calib.get("mesures") or {})
        m = dict(avant[1])
        if donnees.get("tout"):
            m = {}
        else:
            m.pop(str(donnees.get("case", "")).lower(), None)
        calib["mesures"] = m
        try:
            ajuster_plateau()
        except ErreurDobot:
            calib.clear()
            calib.update(avant[0])
            raise
        sauver_calib()
        noter("Calibrage : " + ("toutes les mesures effacées (plateau gardé)" if donnees.get("tout")
                                else "mesure de {} effacée".format(str(donnees.get("case", "")).upper())))
        return {"ok": True}

    if not bras:
        raise ErreurDobot("Dobot non connecté")

    if chemin == "/api/wifi":                        # état du module Wi-Fi, lu par l'USB
        if tache and not tache["fini"]:
            raise ErreurDobot("attends la fin du mouvement en cours")
        w = bras.wifi_etat()
        if w["connecte"]:
            retenir_wifi(w["ip"])
        return w

    if chemin == "/api/wifi_regler":                 # {"ssid", "mdp", "dhcp", "ip", "masque", "passerelle", "dns"}
        if tache and not tache["fini"]:
            raise ErreurDobot("attends la fin du mouvement en cours")
        if getattr(bras, "sans_fil", False):
            raise ErreurDobot("branche le câble USB pour changer de réseau : en Wi-Fi, la liaison se couperait")
        d = donnees
        for k in ("ip", "masque", "passerelle", "dns"):
            if not adresse_valide(d.get(k) or "0.0.0.0"):
                raise ErreurDobot("adresse invalide ({}) : {}".format(k, d.get(k)))
        if not d.get("ssid"):
            raise ErreurDobot("indique le nom du réseau Wi-Fi")
        if len(d["ssid"].encode("utf-8")) > 32 or len(d.get("mdp", "").encode("utf-8")) > 63:
            raise ErreurDobot("nom de réseau (32 caractères au plus) ou mot de passe (63) trop long")
        bras.wifi_regler(d["ssid"], d.get("mdp", ""), bool(d.get("dhcp")), d.get("ip") or "0.0.0.0",
                         d.get("masque") or "255.255.255.0", d.get("passerelle") or "0.0.0.0", d.get("dns") or "0.0.0.0")
        noter("Module Wi-Fi configuré pour le réseau « {} »".format(d["ssid"]))
        return bras.wifi_etat()

    if chemin == "/api/origine":
        def origine():
            global recale
            recale = False                      # un recalage interrompu ne compte pas
            degager()
            bras.origine()
            recale = True
        executer("Recalage du bras", [("Monter, puis recalage du Dobot (~20 s)", origine)])
        return {"ok": True}

    if chemin == "/api/repos":                       # monter, puis revenir devant la base (sans recalage)
        x, y = REPOS
        verifier_atteignable(x, y, calib["z_haut"])
        executer("Position de repos", etapes_trajet(x, y, calib["z_haut"], calib["r"], "Position de repos"))
        return {"ok": True}

    if chemin == "/api/aller":
        if "case" in donnees:
            x, y = position_case(donnees["case"])
            libelle = "Aller à " + ("la défausse" if donnees["case"] == "defausse" else donnees["case"].upper())
        else:
            x, y = float(donnees["x"]), float(donnees["y"])
            libelle = "Aller à la position"
        z = calib["z_prise"] if donnees.get("hauteur") == "prise" else float(donnees.get("z", calib["z_haut"]))
        dessus(x, y)                                 # tout vérifier AVANT de bouger
        if z != calib["z_haut"]:
            verifier_atteignable(x, y, z)
        r = float(donnees.get("r", calib["r"]))       # rotation de la pince (essais)
        executer(libelle, etapes_trajet(x, y, z, r, libelle))
        return {"ok": True}

    if chemin == "/api/pas":                         # petit déplacement relatif, en ligne droite
        p = bras.pose()
        x, y, z, r = [p[c] + float(donnees.get("d" + c, 0)) for c in "xyzr"]
        executer("Déplacement", [("Déplacement", lambda: bras.aller(x, y, z, r, MOVL))])
        return {"ok": True}

    if chemin == "/api/suivi":                       # suivi de la souris sur la vue de dessus
        if "actif" in donnees:
            if donnees["actif"]:
                if tache and not tache["fini"]:
                    raise ErreurDobot("attends la fin du mouvement en cours")
                bras.arret.clear()
                bras.vitesse(min(calib["vitesse"], VITESSE_SUIVI))
                suivi.update(actif=True, cible=None, demande=None, erreur=None, bas=False, outil=None)
                noter("Suivi de la souris : activé (clic gauche = descendre, clic droit = monter)")
            else:
                arreter_suivi()
        if suivi["actif"]:
            if "x" in donnees and "y" in donnees:
                x, y = float(donnees["x"]), float(donnees["y"])
                dessus(x, y)
                suivi["cible"] = (x, y)
            if donnees.get("action") in ("descendre", "monter"):
                suivi["demande"] = donnees["action"]
        return {"ok": True, "actif": suivi["actif"], "bas": suivi["bas"]}

    if chemin == "/api/outil":
        actif = bool(donnees.get("actif"))
        if suivi["actif"]:                           # pendant le suivi : sa boucle s'en charge
            suivi["outil"] = actif
            return {"ok": True}
        executer("Outil", [("Outil", lambda: actionner_outil(actif))])
        return {"ok": True}

    if chemin == "/api/calib":
        nom = donnees["nom"]
        if bras.simulation:
            raise ErreurDobot("simulation : le calibrage du vrai bras n'est pas modifié")
        if not recale:
            raise ErreurDobot("recale d'abord le bras : une position enregistrée avant serait fausse ensuite")
        p = bras.pose()
        if nom == "case":                            # n'importe quelle case : {"nom": "case", "case": "b8"}
            nom = str(donnees.get("case", "")).lower()
        if nom.lower() in [f + r for f in FILES for r in "12345678"]:
            nom = nom.lower()
            avant = dict(calib), dict(calib.get("mesures") or {})
            calib["mesures"] = dict(avant[1])
            calib["mesures"][nom] = [p["x"], p["y"]]
            calib["r"] = p["r"]
            try:
                ajuster_plateau()
            except ErreurDobot:
                calib.clear()
                calib.update(avant[0])               # mesure refusée : on garde le plateau d'avant
                raise
            nom = nom.upper()
        elif nom == "defausse":
            calib[nom] = [p["x"], p["y"]]
            if lacher_en_haut():                     # bac : on lâche à cette hauteur (jamais sous la hauteur sûre)
                calib["defausse_z"] = round(max(p["z"], calib["z_haut"]), 1)
        elif nom in ("z_prise", "z_haut"):
            calib[nom] = p["z"]
        else:
            raise ErreurDobot("réglage inconnu : " + nom)
        if nom not in calib["calibres"]:
            calib["calibres"] = calib["calibres"] + [nom]
        sauver_calib()
        if len(nom) == 2:
            noter("Calibrage : case {} mesurée en {} ; plateau recalculé avec {} case(s), cases de {:.1f} mm".format(
                nom, calib["mesures"][nom.lower()], len(calib["mesures"]), taille_case()))
        else:
            noter("Calibrage : {} = {}".format(nom, calib[nom]))
        return {"ok": True}

    if chemin == "/api/reglages":
        if "defausse_bac" in donnees:
            calib["defausse_bac"] = bool(donnees["defausse_bac"])
        if "rotation_auto" in donnees:
            calib["pince"] = dict(calib["pince"], rotation_auto=bool(donnees["rotation_auto"]))
        if donnees.get("outil") in ("ventouse", "pince"):
            calib["outil"] = donnees["outil"]
        if "vitesse" in donnees:
            calib["vitesse"] = int(donnees["vitesse"])
            bras.vitesse(calib["vitesse"])
        zp = float(donnees.get("z_prise", calib["z_prise"]))   # réglage direct des hauteurs, en mm
        zh = float(donnees.get("z_haut", calib["z_haut"]))
        if "z_prise" in donnees or "z_haut" in donnees:
            avant = calib["z_prise"], calib["z_haut"]
            calib["z_prise"], calib["z_haut"] = zp, zh
            try:
                verifier_hauteurs()
            except ErreurDobot:
                calib["z_prise"], calib["z_haut"] = avant
                raise
        sauver_calib()
        return {"ok": True}

    if chemin == "/api/coup":                      # {"deplacements": [["e2","e4"], ["d5","defausse"]], "libelle": ...}
        if not (recale or bras.simulation):
            raise ErreurDobot("le bras n'a pas été recalé depuis sa mise en route : "
                              "un encadrant doit toucher « Recaler le bras »")
        verifier_hauteurs()
        etapes, n = [], defausse_n
        if outil_actif:                              # sinon la pince fermée descendrait sur la pièce
            etapes.append(("Ouvrir la pince", lambda: actionner_outil(False)))
        # pièces sur le plateau (envoyées par l'appli) + pièces déjà posées dans la défausse :
        # la pince est tournée pour que son vérin ne les touche pas
        occupees = donnees.get("occupees")
        tourner = (occupees is not None and calib.get("outil") == "pince"
                   and calib["pince"].get("rotation_auto", False))      # décochée dans les réglages : pince toujours à r

        occ = {}
        if tourner:
            for c in occupees:
                occ[c.lower()] = position_case(c.lower())
            if not lacher_en_haut():                 # posées une à une : la pince les évite
                for k in range(n):
                    occ["defausse%d" % k] = position_defausse(k)
        for depart, arrivee in donnees["deplacements"]:
            points = []
            for c in (depart, arrivee):
                if c == "defausse":
                    xy = position_defausse(n)
                    nom = "la défausse" if lacher_en_haut() else "la défausse (place {})".format(n + 1)
                    n += 1
                elif len(c) == 2 and c[0] in FILES and c[1] in "12345678":
                    xy, nom = position_case(c), c.upper()
                else:
                    raise ErreurDobot("case invalide : " + c)
                try:                                               # tout vérifier AVANT de bouger
                    dessus(xy[0], xy[1])
                    z_bas = calib["defausse_z"] if c == "defausse" and lacher_en_haut() else calib["z_prise"]
                    verifier_atteignable(xy[0], xy[1], z_bas)
                except ErreurDobot as e:
                    raise ErreurDobot("{} : {}".format(nom, e))
                points.append((xy, nom, c if c != "defausse" else "defausse%d" % (n - 1)))
            ra = rb = None
            if tourner:
                (pa, nom_a, cle_a), (pb, nom_b, cle_b) = points
                occ.pop(cle_a, None)                         # la pièce part avec la pince
                ra, gene_a = choisir_rotation(pa, list(occ.values()))
                occ.pop(cle_b, None)
                if cle_b.startswith("defausse") and lacher_en_haut():
                    rb, gene_b = calib["r"], 0           # lâchée d'en haut : rien à éviter
                else:
                    rb, gene_b = choisir_rotation(pb, list(occ.values()))
                    occ[cle_b] = pb
                for nom, gene in ((nom_a, gene_a), (nom_b, gene_b)):
                    if gene:
                        noter("{} : la pince frôle {} pièce(s) voisine(s) quel que soit l'angle".format(nom, gene))
            z_lacher = calib["defausse_z"] if arrivee == "defausse" and lacher_en_haut() else None
            etapes += etapes_deplacement(points[0][0], points[1][0], points[0][1], points[1][1], ra, rb, z_lacher)
        executer(donnees.get("libelle", "Coup"), etapes)
        defausse_n = n
        return {"ok": True}

    raise ErreurDobot("commande inconnue : " + chemin)


# ---------- Serveur web ----------
class Gestion(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")   # toujours la dernière version de l'appli
        SimpleHTTPRequestHandler.end_headers(self)

    def _repondre(self, code, obj):
        corps = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def _api(self, donnees):
        try:
            self._repondre(200, api(self.path.split("?")[0], donnees))
        except (ErreurDobot, KeyError, ValueError) as e:
            self._repondre(400, {"erreur": str(e)})
        except Exception as e:
            traceback.print_exc()
            self._repondre(500, {"erreur": "{} : {}".format(type(e).__name__, e)})

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._api({})
        if self.path.startswith("/calibration.json") or self.path.endswith(".py"):
            return self._repondre(404, {"erreur": "non disponible"})
        SimpleHTTPRequestHandler.do_GET(self)

    def do_POST(self):
        if self.path == "/quit":
            open(os.path.join(ICI, "STOP"), "w").close()
            self.send_response(204)
            self.end_headers()
            threading.Timer(0.5, lambda: subprocess.call(["pkill", "-f", "chromium-browser"])).start()
            return
        n = int(self.headers.get("Content-Length") or 0)
        try:
            donnees = json.loads((self.rfile.read(n) or b"{}").decode("utf-8"))
        except ValueError:
            return self._repondre(400, {"erreur": "JSON invalide"})
        self._api(donnees)

    def log_message(self, *args):
        pass


class Serveur(socketserver.ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    os.chdir(APP)
    charger_calib()
    threading.Thread(target=connexion_auto, daemon=True).start()
    threading.Thread(target=boucle_suivi, daemon=True).start()
    port_web = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    # « reseau » : les autres PC du réseau peuvent ouvrir l'application (sur la Pi : local seulement)
    hote = "0.0.0.0" if "reseau" in sys.argv else "127.0.0.1"
    noter("MorseN'Chess : http://127.0.0.1:{}".format(port_web) + (" (ouvert au réseau)" if hote != "127.0.0.1" else ""))
    Serveur((hote, port_web), Gestion).serve_forever()
