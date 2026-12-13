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
FILES = "abcdefgh"

CALIB_DEFAUT = {
    "A1": [150.0, 70.0], "H8": [290.0, -70.0], "H1": [150.0, -70.0], "A8": [290.0, 70.0],
    "defausse": [200.0, 150.0], "z_prise": -40.0, "z_haut": 20.0, "r": 0.0,
    "outil": "pince", "vitesse": 40, "calibres": [],
    # Encombrement de la pince pneumatique vue de dessus (mm) : le vérin dépasse d'un côté.
    # angle_r0 = direction du vérin (degrés, repère du Dobot) quand r = 0.
    "pince": {"rotation_auto": False, "angle_r0": 180.0,
              "verin_debut": 12.0, "verin_fin": 55.0, "verin_demi_largeur": 13.0,   # bloc argenté
              "doigts_demi_longueur": 20.0, "doigts_demi_largeur": 5.0,             # doigts ouverts
              "rayon_piece": 10.0, "rotation_max": 125.0},
}

bras = None
recale = False                   # Origine faite depuis la connexion ?
echecs_pose = 0                  # réponses ratées d'affilée du Dobot
calib = dict(CALIB_DEFAUT)
tache = None                     # mouvement en cours (lu par l'application)
verrou_mvt = threading.Lock()    # un seul mouvement à la fois
journal = []
compteur = 0
defausse_n = 0                   # nombre de pièces déjà posées dans la défausse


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


def taille_case():
    (ax, ay), (hx, hy) = calib["A1"], calib["H8"]
    return math.hypot(hx - ax, hy - ay) / (7 * math.sqrt(2))


def position_case(case):
    """Centre d'une case (ex. 'e4'), calculé à partir de A1, H1 et A8."""
    f, r = FILES.index(case[0]), int(case[1]) - 1
    a1, h1, a8 = calib["A1"], calib["H1"], calib["A8"]
    x = a1[0] + (h1[0] - a1[0]) * f / 7 + (a8[0] - a1[0]) * r / 7
    y = a1[1] + (h1[1] - a1[1]) * f / 7 + (a8[1] - a1[1]) * r / 7
    return x, y


def position_defausse(k):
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
    """Rotation r de la pince au-dessus du point p=(x, y) pour que le bloc du vérin et les doigts
    ne passent au-dessus d'aucune pièce (obstacles = centres des autres pièces), vu de dessus.
    Deux parties : le bloc du vérin (large, d'un seul côté) et les doigts (fins, des deux côtés).
    Renvoie (r, nombre de pièces encore touchées)."""
    g = calib["pince"]
    j1 = math.degrees(math.atan2(p[1], p[0]))
    rp = g["rayon_piece"]
    meilleur = None
    for j4 in range(-int(g["rotation_max"]), int(g["rotation_max"]) + 1, 5):
        phi = math.radians(j1 + j4 + g["angle_r0"])
        ux, uy = math.cos(phi), math.sin(phi)
        gene, cout = 0, 0.0
        for q in obstacles:
            dx, dy = q[0] - p[0], q[1] - p[1]
            le_long = dx * ux + dy * uy                 # dans l'axe du vérin (+ = côté vérin)
            de_cote = abs(-dx * uy + dy * ux)
            verin = g["verin_debut"] - rp <= le_long <= g["verin_fin"] + rp and de_cote <= g["verin_demi_largeur"] + rp
            doigts = abs(le_long) <= g["doigts_demi_longueur"] + rp and de_cote <= g["doigts_demi_largeur"] + rp
            if verin or doigts:
                gene += 1
                cout += 1.0 + max(0.0, g["verin_demi_largeur"] + rp - de_cote) / 10.0
        cle = (gene, cout, abs(j4))
        if meilleur is None or cle < meilleur[0]:
            meilleur = (cle, j1 + j4)
    return round(meilleur[1], 1), meilleur[0][0]


def deplacement_haut(x, y, r):
    """Déplacement horizontal à la hauteur sûre, sans jamais descendre vers les pièces :
    ligne droite si elle reste atteignable, sinon mouvement articulaire en montant d'abord
    de ce dont l'outil descendrait en route."""
    zh = calib["z_haut"]
    p = bras.pose()
    if abs(p["z"] - zh) > 0.5:                       # se mettre à la hauteur sûre, à la verticale
        bras.aller(p["x"], p["y"], zh, p["r"], MOVL)
        p = bras.pose()
    if math.hypot(x - p["x"], y - p["y"]) < 0.5:
        if abs(p["r"] - r) > 0.5:                    # même endroit : on tourne seulement la pince
            bras.aller(x, y, zh, r, MOVL)
        return
    try:
        verifier_trajet((p["x"], p["y"], zh), (x, y, zh), MOVL)
        bras.aller(x, y, zh, r, MOVL)                # ligne droite à hauteur constante
        return
    except ErreurDobot:
        pass                                         # trop près de la base en ligne droite
    z = zh
    for _ in range(4):                               # on monte jusqu'à ce que la courbe reste au-dessus de zh
        creux = zh - z_min_articulaire((p["x"], p["y"], z), (x, y, z))
        if creux <= 1:
            break
        z += creux + 3
    if z > zh:
        bras.aller(p["x"], p["y"], z, p["r"], MOVL)
    bras.aller(x, y, z, r, MOVJ)
    if z > zh:
        bras.aller(x, y, zh, r, MOVL)


def actionner_outil(actif):
    bras.outil(actif, calib["outil"])
    if not actif:
        time.sleep(0.6)
        bras.outil_repos(calib["outil"])


def executer(libelle, etapes):
    """Exécute une liste d'étapes (texte, fonction) dans un fil séparé."""
    global tache
    if not bras:
        raise ErreurDobot("Dobot non connecté")
    if not verrou_mvt.acquire(False):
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


def etapes_deplacement(a, b, nom_a, nom_b, ra=None, rb=None):
    """Prendre la pièce en a=(x, y) et la poser en b=(x, y).
    Toujours : monter, aller au-dessus, descendre à la verticale, saisir, remonter, aller au-dessus
    de l'arrivée, descendre à la verticale, lâcher, remonter. Les trajets horizontaux se font
    à la hauteur sûre (z_haut), au-dessus de toutes les pièces : aucune n'est accrochée."""
    (xa, ya), (xb, yb) = a, b
    zh, zp, outil = calib["z_haut"], calib["z_prise"], calib["outil"]
    ra = calib["r"] if ra is None else ra          # rotation de la pince à la prise et à la pose
    rb = calib["r"] if rb is None else rb
    saisir = "Aspirer la pièce" if outil == "ventouse" else "Fermer la pince"
    lacher = "Relâcher la pièce" if outil == "ventouse" else "Ouvrir la pince"

    def pause_outil(actif):
        def f():
            bras.outil(actif, outil)
            time.sleep(0.6)
            if not actif:
                bras.outil_repos(outil)
        return f

    return etapes_trajet(xa, ya, zh, ra, "Au-dessus de " + nom_a) + [
        ("Descendre sur " + nom_a, lambda: bras.aller(xa, ya, zp, ra, MOVL)),
        (saisir, pause_outil(True)),
        ("Remonter", lambda: bras.aller(xa, ya, zh, ra, MOVL)),
        ("Au-dessus de " + nom_b, lambda: deplacement_haut(xb, yb, rb)),
        ("Descendre sur " + nom_b, lambda: bras.aller(xb, yb, zp, rb, MOVL)),
        (lacher, pause_outil(False)),
        ("Remonter", lambda: bras.aller(xb, yb, zh, rb, MOVL)),
    ]


# ---------- Connexion automatique ----------
def ports_candidats():
    """Ports où un Dobot peut se trouver (puce USB-série). On écarte le Bluetooth et l'Arduino."""
    if sys.platform.startswith("linux"):
        return sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))
    return [p["port"] for p in lister_ports()
            if not any(m in (p["nom"] or "") for m in ("Bluetooth", "Arduino"))]


def connexion_auto():
    """Se connecte tout seul au Dobot dès qu'il est branché et allumé (Raspberry Pi ou PC)."""
    global bras, recale
    deja_essayes = {}                           # port -> heure du dernier essai
    while True:
        time.sleep(3)
        if bras is not None:
            deja_essayes.clear()
            continue
        for port in ports_candidats():
            if time.time() - deja_essayes.get(port, 0) < 20:   # un essai toutes les 20 s par port
                continue
            deja_essayes[port] = time.time()
            try:
                b = Dobot(port)
                b.vitesse(calib["vitesse"])
                bras, recale = b, False
                noter("Dobot connecté sur {} : fais « Recaler le bras » avant de jouer".format(port))
                break
            except Exception as e:
                noter("Pas de Dobot sur {} ({})".format(port, e), "err")


# ---------- API ----------
def api(chemin, donnees):
    global bras, tache, recale, defausse_n, echecs_pose
    if chemin == "/api/etat":
        pose = None
        if bras:
            try:
                pose = bras.pose()
                echecs_pose = 0
            except ErreurDobot as e:
                # une réponse ratée de temps en temps arrive sur le vrai Dobot : on ne le déclare
                # déconnecté (et à recaler) qu'après 3 échecs d'affilée
                echecs_pose += 1
                try:
                    (getattr(bras.ser, 'reset_input_buffer', None) or bras.ser.flushInput)()
                except Exception:
                    pass
                if echecs_pose >= 3:
                    noter(str(e), "err")
                    bras.fermer()
                    bras, echecs_pose = None, 0      # débranché ou éteint : on se reconnectera
        return {"connecte": bool(bras), "simulation": bool(bras and bras.simulation),
                "recale": recale or bool(bras and bras.simulation),
                "port": bras.port if bras else None, "pose": pose, "calib": calib,
                "portee": [RAYON_MIN, RAYON_MAX], "defausse_n": defausse_n,
                "tache": tache, "journal": journal[-30:]}

    if chemin == "/api/ports":
        return {"ports": lister_ports()}

    if chemin == "/api/connecter":
        if bras:
            bras.fermer()
            bras = None
        port = donnees.get("port") or "simulation"
        nouveau = DobotSimule() if port == "simulation" else Dobot(port)
        nouveau.vitesse(calib["vitesse"])
        bras, recale = nouveau, False
        noter("Connecté : " + ("simulation" if bras.simulation else port))
        return {"ok": True}

    if chemin == "/api/deconnecter":
        if bras:
            bras.fermer()
        bras = None
        return {"ok": True}

    if chemin == "/api/stop":
        if bras:
            bras.arreter()
        noter("ARRÊT D'URGENCE", "err")
        return {"ok": True}

    if chemin == "/api/nouvelle_partie":
        defausse_n = 0
        noter("Nouvelle partie : défausse remise à zéro")
        return {"ok": True}

    if not bras:
        raise ErreurDobot("Dobot non connecté")

    if chemin == "/api/origine":
        def origine():
            global recale
            recale = False                      # un recalage interrompu ne compte pas
            bras.origine()
            recale = True
        executer("Recalage du bras", [("Recalage du Dobot (~20 s)", origine)])
        return {"ok": True}

    if chemin == "/api/aller":
        x, y = position_case(donnees["case"]) if "case" in donnees else (float(donnees["x"]), float(donnees["y"]))
        z = calib["z_prise"] if donnees.get("hauteur") == "prise" else calib["z_haut"]
        verifier_atteignable(x, y, z)
        r = float(donnees.get("r", calib["r"]))       # rotation de la pince (essais)
        executer("Aller", etapes_trajet(x, y, z, r, "Aller"))
        return {"ok": True}

    if chemin == "/api/outil":
        actif = bool(donnees.get("actif"))
        executer("Outil", [("Outil", lambda: actionner_outil(actif))])
        return {"ok": True}

    if chemin == "/api/calib":
        nom = donnees["nom"]
        p = bras.pose()
        if nom in ("A1", "H8", "H1", "A8", "defausse"):
            calib[nom] = [p["x"], p["y"]]
            calib["r"] = p["r"]
        elif nom in ("z_prise", "z_haut"):
            calib[nom] = p["z"]
        else:
            raise ErreurDobot("réglage inconnu : " + nom)
        if nom in ("A1", "H8"):
            coins_depuis_diagonale("A1H8")
        elif nom in ("H1", "A8"):
            coins_depuis_diagonale("H1A8")
        sauver_calib()
        return {"ok": True}

    if chemin == "/api/reglages":
        if donnees.get("outil") in ("ventouse", "pince"):
            calib["outil"] = donnees["outil"]
        if "vitesse" in donnees:
            calib["vitesse"] = int(donnees["vitesse"])
            bras.vitesse(calib["vitesse"])
        zp = float(donnees.get("z_prise", calib["z_prise"]))   # réglage direct des hauteurs, en mm
        zh = float(donnees.get("z_haut", calib["z_haut"]))
        if zh <= zp + 20:
            raise ErreurDobot("la hauteur de passage doit être au moins 20 mm au-dessus de la hauteur de prise")
        calib["z_prise"], calib["z_haut"] = zp, zh
        sauver_calib()
        return {"ok": True}

    if chemin == "/api/coup":                      # {"deplacements": [["e2","e4"], ["d5","defausse"]], "libelle": ...}
        if not (recale or bras.simulation):
            raise ErreurDobot("le bras n'a pas été recalé depuis sa mise en route : "
                              "un encadrant doit toucher « Recaler le bras »")
        if calib["z_haut"] <= calib["z_prise"] + 20:
            raise ErreurDobot("hauteur sûre trop basse : elle doit dépasser la hauteur de prise "
                              "d'au moins 2 cm pour passer au-dessus des pièces")
        etapes, n = [], defausse_n
        # pièces sur le plateau (envoyées par l'appli) + pièces déjà posées dans la défausse :
        # la pince est tournée pour que son vérin ne les touche pas
        occupees = donnees.get("occupees")
        tourner = (occupees is not None and calib.get("outil") == "pince"
                   and calib["pince"].get("rotation_auto", False))      # désactivé : pince toujours à r

        occ = {}
        if tourner:
            for c in occupees:
                occ[c.lower()] = position_case(c.lower())
            for k in range(n):
                occ["defausse%d" % k] = position_defausse(k)
        for depart, arrivee in donnees["deplacements"]:
            points = []
            for c in (depart, arrivee):
                if c == "defausse":
                    xy, nom = position_defausse(n), "la défausse (place {})".format(n + 1)
                    n += 1
                elif len(c) == 2 and c[0] in FILES and c[1] in "12345678":
                    xy, nom = position_case(c), c.upper()
                else:
                    raise ErreurDobot("case invalide : " + c)
                for z in (calib["z_haut"], calib["z_prise"]):      # tout vérifier AVANT de bouger
                    try:
                        verifier_atteignable(xy[0], xy[1], z)
                    except ErreurDobot as e:
                        raise ErreurDobot("{} : {}".format(nom, e))
                points.append((xy, nom, c if c != "defausse" else "defausse%d" % (n - 1)))
            ra = rb = None
            if tourner:
                (pa, nom_a, cle_a), (pb, nom_b, cle_b) = points
                occ.pop(cle_a, None)                         # la pièce part avec la pince
                ra, gene_a = choisir_rotation(pa, list(occ.values()))
                occ.pop(cle_b, None)
                rb, gene_b = choisir_rotation(pb, list(occ.values()))
                occ[cle_b] = pb
                for nom, gene in ((nom_a, gene_a), (nom_b, gene_b)):
                    if gene:
                        noter("{} : la pince frôle {} pièce(s) voisine(s) quel que soit l'angle".format(nom, gene))
            etapes += etapes_deplacement(points[0][0], points[1][0], points[0][1], points[1][1], ra, rb)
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
    port_web = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    noter("MorseN'Chess : http://127.0.0.1:{}".format(port_web))
    Serveur(("127.0.0.1", port_web), Gestion).serve_forever()
