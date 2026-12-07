"""
MorseN'Chess – serveur du Dobot Magician.

Lance un petit serveur web local : ouvrir http://localhost:8000 dans le navigateur.
La page (dossier web/) envoie ses ordres ici, et ce programme pilote le Dobot.

    python serveur.py            -> port 8000
    python serveur.py 8080       -> autre port

Calibrage (fichier calibration.json, créé automatiquement) :
  A1, H1, A8     : centre de ces 3 cases (x, y en mm), les 61 autres sont calculées
  defausse       : où poser les pièces prises (x, y)
  z_prise        : hauteur où l'outil touche le dessus d'une pièce
  z_haut         : hauteur de déplacement, au-dessus de toutes les pièces
"""

import json
import math
import os
import sys
import threading
import time
import traceback
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from dobot import (Dobot, DobotSimule, ErreurDobot, Interrompu, MOVJ, MOVL, RAYON_MAX, RAYON_MIN,
                   lister_ports, verifier_atteignable)

DOSSIER = os.path.dirname(os.path.abspath(__file__))
FICHIER_CALIB = os.path.join(DOSSIER, "calibration.json")
FILES = "abcdefgh"

# Valeurs de départ : plus grand plateau atteignable (17,6 cm), à ajuster avec le vrai plateau
CALIB_DEFAUT = {
    "A1": [156.5, 77.0], "H8": [310.5, -77.0], "H1": [156.5, -77.0], "A8": [310.5, 77.0],   # plateau 17,6 cm (cases 22 mm)
    "defausse": [200.0, 150.0], "z_prise": -40.0, "z_haut": 20.0, "r": 0.0,
    "outil": "pince", "vitesse": 40, "calibres": [],
}

bras = None
calib = dict(CALIB_DEFAUT)
tache = None                     # mouvement en cours, affiché par la page
verrou_mvt = threading.Lock()    # un seul mouvement à la fois
journal = []                     # derniers messages pour la console de la page
compteur = 0
# Suivi de la souris : la page envoie la position pointée, une boucle y emmène le bras.
suivi = {"actif": False, "cible": None, "bas": False, "demande": None, "erreur": None, "outil": None}
VITESSE_SUIVI = 30               # % : vitesse limitée pendant le suivi


def noter(msg, niveau="info"):
    global compteur
    compteur += 1
    journal.append({"id": compteur, "t": time.strftime("%H:%M:%S"), "msg": msg, "niv": niveau})
    del journal[:-200]
    print(f"[{niveau}] {msg}")


def charger_calib():
    global calib
    if os.path.exists(FICHIER_CALIB):
        with open(FICHIER_CALIB, encoding="utf-8") as f:
            calib = {**CALIB_DEFAUT, **json.load(f)}


def sauver_calib():
    with open(FICHIER_CALIB, "w", encoding="utf-8") as f:
        json.dump(calib, f, indent=2)


def coins_depuis_diagonale(diagonale="A1H8"):
    """Calcule les deux autres coins à partir d'une diagonale du plateau (centres des cases) :
    A1 + H8 -> H1 et A8, ou H1 + A8 -> A1 et H8.
    Le plateau est carré : les deux autres coins sont à 90° de part et d'autre du centre."""
    if diagonale == "A1H8":
        (ax, ay), (hx, hy) = calib["A1"], calib["H8"]
        cx, cy = (ax + hx) / 2, (ay + hy) / 2          # centre du plateau
        vx, vy = (hx - ax) / 2, (hy - ay) / 2          # demi-diagonale A1 -> H8
        calib["A8"] = [round(cx - vy, 1), round(cy + vx, 1)]
        calib["H1"] = [round(cx + vy, 1), round(cy - vx, 1)]
    else:
        (hx, hy), (ax, ay) = calib["H1"], calib["A8"]
        cx, cy = (ax + hx) / 2, (ay + hy) / 2
        vx, vy = (ax - hx) / 2, (ay - hy) / 2          # demi-diagonale H1 -> A8
        calib["A1"] = [round(cx - vy, 1), round(cy + vx, 1)]
        calib["H8"] = [round(cx + vy, 1), round(cy - vx, 1)]


def taille_case():
    """Côté d'une case (mm), d'après la diagonale A1-H8 (7 cases en diagonale)."""
    (ax, ay), (hx, hy) = calib["A1"], calib["H8"]
    return math.hypot(hx - ax, hy - ay) / (7 * math.sqrt(2))


def position_case(case):
    """Centre d'une case (ex. 'e4') calculé à partir de A1, H1 et A8."""
    if case == "defausse":
        return tuple(calib["defausse"])
    f, r = FILES.index(case[0]), int(case[1]) - 1
    a1, h1, a8 = calib["A1"], calib["H1"], calib["A8"]
    x = a1[0] + (h1[0] - a1[0]) * f / 7 + (a8[0] - a1[0]) * r / 7
    y = a1[1] + (h1[1] - a1[1]) * f / 7 + (a8[1] - a1[1]) * r / 7
    return x, y


# ---------- Mouvements ----------
def arreter_suivi(raison=None):
    """Coupe le suivi de la souris et remet la vitesse normale."""
    if not suivi["actif"]:
        return
    suivi.update(actif=False, cible=None, demande=None)
    if bras:
        try:
            bras.vitesse(calib["vitesse"])
        except ErreurDobot:
            pass
    noter("Suivi de la souris : désactivé" + (f" ({raison})" if raison else ""))


def actionner_outil(actif):
    """Ferme (actif) ou ouvre la pince / la ventouse ; à l'ouverture, la pompe est coupée."""
    bras.outil(actif, calib["outil"])
    if not actif:
        time.sleep(0.6)
        bras.outil_repos(calib["outil"])


def boucle_suivi():
    """Tourne en permanence : emmène le bras vers la dernière position de la souris.
    Le bras reste à la hauteur sûre ; clic gauche = descendre, clic droit = remonter."""
    derniere = None
    while True:
        time.sleep(0.05)
        if not (suivi["actif"] and bras):
            derniere = None
            continue
        demande, cible = suivi["demande"], suivi["cible"]
        if not verrou_mvt.acquire(blocking=False):   # un autre mouvement est en cours
            continue
        try:
            if suivi.get("outil") is not None:               # pincer / dépincer (touche V, clic molette)
                actif, suivi["outil"] = suivi["outil"], None
                actionner_outil(actif)
                continue
            p = bras.pose()
            if demande == "descendre" and not suivi["bas"]:
                suivi["demande"] = None
                bras.aller(p["x"], p["y"], calib["z_prise"], calib["r"], MOVL)
                suivi["bas"] = True
            elif demande == "monter":
                suivi["demande"] = None
                bras.aller(p["x"], p["y"], calib["z_haut"], calib["r"], MOVL)
                suivi["bas"] = False
            elif demande:
                suivi["demande"] = None
            elif cible and not suivi["bas"] and cible != derniere:
                derniere = cible
                x, y = cible
                if p["z"] < calib["z_haut"] - 0.5:            # d'abord remonter à la hauteur sûre
                    bras.aller(p["x"], p["y"], calib["z_haut"], calib["r"], MOVL)
                if math.hypot(x - p["x"], y - p["y"]) > 2:
                    bras.aller(x, y, calib["z_haut"], calib["r"], MOVJ)
            suivi["erreur"] = None
        except Interrompu:
            arreter_suivi("arrêt d'urgence")
        except ErreurDobot as e:
            if str(e) != suivi["erreur"]:                    # pas de répétition dans le journal
                noter(f"Suivi : {e}", "err")
            suivi["erreur"] = str(e)
        except Exception as e:
            noter(f"Suivi : {type(e).__name__} : {e}", "err")
            arreter_suivi("erreur")
        finally:
            verrou_mvt.release()


def executer(libelle, etapes):
    """Exécute une liste d'étapes (texte, fonction) dans un fil séparé."""
    global tache
    if not bras:
        raise ErreurDobot("Dobot non connecté")
    etait_suivi = suivi["actif"]
    arreter_suivi("autre mouvement lancé")
    libre = verrou_mvt.acquire(timeout=5) if etait_suivi else verrou_mvt.acquire(blocking=False)
    if not libre:
        raise ErreurDobot("un mouvement est déjà en cours")
    bras.arret.clear()
    tache = {"libelle": libelle, "etapes": [e[0] for e in etapes], "etape": 0, "fini": False, "erreur": None}

    def fil():
        global tache
        try:
            for k, (texte, action) in enumerate(etapes):
                tache["etape"] = k
                action()
            tache["etape"] = len(etapes)
            noter(f"{libelle} : terminé")
        except Interrompu:
            tache["erreur"] = "arrêt d'urgence"
            noter(f"{libelle} : interrompu par l'arrêt d'urgence", "err")
        except Exception as e:
            tache["erreur"] = str(e)
            noter(f"{libelle} : {e}", "err")
        finally:
            tache["fini"] = True
            verrou_mvt.release()

    threading.Thread(target=fil, daemon=True).start()


def etapes_trajet(x, y, z, r, libelle):
    """Aller en (x, y, z) sans rien accrocher : monter d'abord à la hauteur sûre,
    se déplacer en hauteur, puis descendre à la verticale de la cible."""
    def action():
        p = bras.pose()
        zh = max(calib["z_haut"], p["z"])            # on ne redescend jamais pour se déplacer
        if p["z"] < zh - 0.5:
            bras.aller(p["x"], p["y"], zh, p["r"], MOVL)       # 1. monter sur place
        bras.aller(x, y, max(z, zh), r, MOVJ)                  # 2. aller au-dessus de la cible
        if z < zh - 0.5:
            bras.aller(x, y, z, r, MOVL)                        # 3. descendre
    return [(libelle, action)]


def etapes_deplacement(depart, arrivee):
    """Prendre la pièce sur `depart` et la poser sur `arrivee`."""
    (xa, ya), (xb, yb) = position_case(depart), position_case(arrivee)
    zh, zp, r, outil = calib["z_haut"], calib["z_prise"], calib["r"], calib["outil"]
    nom = lambda c: "la défausse" if c == "defausse" else c.upper()
    saisir = "Aspirer la pièce" if outil == "ventouse" else "Fermer la pince"
    lacher = "Relâcher la pièce" if outil == "ventouse" else "Ouvrir la pince"

    def pause_outil(actif):
        def f():
            bras.outil(actif, outil)
            time.sleep(0.6)
            if not actif:                     # pièce lâchée : on coupe la pompe
                bras.outil_repos(outil)
        return f

    return etapes_trajet(xa, ya, zh, r, f"Au-dessus de {nom(depart)}") + [
        ("Descendre", lambda: bras.aller(xa, ya, zp, r, MOVL)),
        (saisir, pause_outil(True)),
        ("Remonter", lambda: bras.aller(xa, ya, zh, r, MOVL)),
        (f"Au-dessus de {nom(arrivee)}", lambda: bras.aller(xb, yb, zh, r, MOVJ)),
        ("Descendre", lambda: bras.aller(xb, yb, zp, r, MOVL)),
        (lacher, pause_outil(False)),
        ("Remonter", lambda: bras.aller(xb, yb, zh, r, MOVL)),
    ]


# ---------- API ----------
def api(chemin, donnees):
    global bras, tache
    if chemin == "/api/etat":
        pose = None
        if bras:
            try:
                pose = bras.pose()
            except ErreurDobot as e:
                noter(str(e), "err")
        return {"connecte": bool(bras), "simulation": bool(bras and bras.simulation),
                "port": bras.port if bras else None, "pose": pose, "calib": calib,
                "portee": [RAYON_MIN, RAYON_MAX],
                "suivi": {"actif": suivi["actif"], "bas": suivi["bas"]},
                "tache": tache, "journal": journal[-60:]}

    if chemin == "/api/suivi":                     # suivi de la souris sur la vue de dessus
        if "actif" in donnees:
            if donnees["actif"]:
                if not bras:
                    raise ErreurDobot("Dobot non connecté")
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
                verifier_atteignable(x, y, calib["z_haut"])
                suivi["cible"] = (x, y)
            if donnees.get("action") in ("descendre", "monter"):
                suivi["demande"] = donnees["action"]
        return {"ok": True, "actif": suivi["actif"], "bas": suivi["bas"]}

    if chemin == "/api/ports":
        return {"ports": lister_ports()}

    if chemin == "/api/connecter":
        arreter_suivi()
        if bras:
            bras.fermer()
            bras = None
        port = donnees.get("port") or "simulation"
        nouveau = DobotSimule() if port == "simulation" else Dobot(port)
        try:
            nouveau.vitesse(calib["vitesse"])
        except Exception:
            nouveau.fermer()  # connexion ratée : on libère le port tout de suite
            raise
        bras = nouveau
        noter(f"Connecté : {'simulation' if bras.simulation else port}")
        return {"ok": True}

    if chemin == "/api/deconnecter":
        arreter_suivi()
        if bras:
            bras.fermer()
        bras = None
        noter("Déconnecté")
        return {"ok": True}

    if chemin == "/api/stop":
        arreter_suivi("arrêt d'urgence")
        if bras:
            bras.arreter()
        noter("ARRÊT D'URGENCE", "err")
        return {"ok": True}

    if not bras:
        raise ErreurDobot("Dobot non connecté")

    if chemin == "/api/pas":                       # petit déplacement relatif
        p = bras.pose()
        x, y, z, r = (p[c] + float(donnees.get("d" + c, 0)) for c in "xyzr")
        verifier_atteignable(x, y, z)
        # Petit pas ou montée/descente : ligne droite. Grand pas horizontal : mouvement articulaire,
        # car une longue ligne droite peut passer trop près de la base (zone non atteignable).
        # Flèches / Z / S : déplacement direct en ligne droite, sans monter avant
        # (la montée automatique est réservée aux « Y aller », positions et coups).
        executer("Déplacement", [("Déplacement", lambda: bras.aller(x, y, z, r, MOVL))])
        return {"ok": True}

    if chemin == "/api/aller":
        if "case" in donnees:
            x, y = position_case(donnees["case"])
            z = calib["z_prise"] if donnees.get("hauteur") == "prise" else calib["z_haut"]
            r = calib["r"]
            libelle = "Aller à la défausse" if donnees["case"] == "defausse" else f"Aller à {donnees['case'].upper()}"
        else:
            x, y, z, r = (float(donnees[c]) for c in "xyzr")
            libelle = "Aller à la position"
        verifier_atteignable(x, y, z)
        executer(libelle, etapes_trajet(x, y, z, r, libelle))
        return {"ok": True}

    if chemin == "/api/outil":
        actif = bool(donnees.get("actif"))
        if suivi["actif"]:                    # pendant le suivi : la boucle s'en charge, sans couper le suivi
            suivi["outil"] = actif
            return {"ok": True}
        executer("Outil", [("Outil", lambda: actionner_outil(actif))])
        return {"ok": True}

    if chemin == "/api/origine":
        executer("Retour à l'origine", [("Recalage du Dobot (~20 s)", bras.origine)])
        return {"ok": True}

    if chemin == "/api/calib":                     # enregistre la position actuelle
        nom = donnees["nom"]
        p = bras.pose()
        if nom in ("A1", "H8", "H1", "A8", "defausse"):
            calib[nom] = [p["x"], p["y"]]
            calib["r"] = p["r"]
        elif nom in ("z_prise", "z_haut"):
            calib[nom] = p["z"]
        else:
            raise ErreurDobot("réglage inconnu : " + nom)
        if nom not in calib["calibres"]:
            calib["calibres"] = calib["calibres"] + [nom]
        if nom in ("A1", "H8"):
            coins_depuis_diagonale("A1H8")
        elif nom in ("H1", "A8"):
            coins_depuis_diagonale("H1A8")
        sauver_calib()
        noter(f"Calibrage : {nom} = {calib[nom]}")
        if nom in ("A1", "H8", "H1", "A8"):
            noter(f"Plateau recalculé : cases de {taille_case():.1f} mm (plateau de {8 * taille_case():.0f} mm)")
        return {"ok": True}

    if chemin == "/api/reglages":                  # outil, vitesse
        if donnees.get("outil") in ("ventouse", "pince"):
            calib["outil"] = donnees["outil"]
        if "vitesse" in donnees:
            calib["vitesse"] = int(donnees["vitesse"])
            bras.vitesse(calib["vitesse"])
        sauver_calib()
        return {"ok": True}

    if chemin == "/api/coup":                      # [["e2","e4"], ...] ou "defausse"
        etapes = []
        for depart, arrivee in donnees["deplacements"]:
            for c in (depart, arrivee):
                if c != "defausse" and (len(c) != 2 or c[0] not in FILES or c[1] not in "12345678"):
                    raise ErreurDobot("case invalide : " + c)
                x, y = position_case(c)                # tout vérifier AVANT de bouger
                for z in (calib["z_haut"], calib["z_prise"]):
                    try:
                        verifier_atteignable(x, y, z)
                    except ErreurDobot as e:
                        raise ErreurDobot(f"{c.upper()} {e}")
            etapes += etapes_deplacement(depart, arrivee)
        executer(donnees.get("libelle", "Coup"), etapes)
        return {"ok": True}

    raise ErreurDobot("commande inconnue : " + chemin)


class Gestionnaire(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=os.path.join(DOSSIER, "web"), **k)

    def _repondre(self, code, obj):
        corps = json.dumps(obj).encode()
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
            self._repondre(500, {"erreur": f"{type(e).__name__} : {e}"})

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._api({})
        super().do_GET()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            donnees = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self._repondre(400, {"erreur": "JSON invalide"})
        self._api(donnees)

    def log_message(self, *a):           # pas de ligne par requête dans le terminal
        pass


if __name__ == "__main__":
    charger_calib()
    threading.Thread(target=boucle_suivi, daemon=True).start()
    port_web = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    serveur = ThreadingHTTPServer(("127.0.0.1", port_web), Gestionnaire)
    print(f"MorseN'Chess · Dobot — ouvre http://localhost:{port_web} dans le navigateur (Ctrl+C pour quitter)")
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        if bras:
            bras.fermer()
