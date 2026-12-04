"""
Pilotage du Dobot Magician par le port USB (protocole série officiel Dobot).

Format d'un paquet :  AA AA | longueur | id | ctrl | paramètres | somme de contrôle
  - longueur = 2 + nombre d'octets de paramètres
  - ctrl : bit 0 = écriture, bit 1 = commande mise en file d'attente
  - somme de contrôle = complément à 2 de (id + ctrl + paramètres), sur 1 octet

Les mouvements sont mis en file d'attente dans le Dobot : on récupère leur numéro
puis on attend que le Dobot ait fini de l'exécuter.

Deux classes avec les mêmes méthodes :
  Dobot      -> le vrai bras (besoin de pyserial)
  DobotSimule -> un bras virtuel pour tester sans matériel
"""

import math
import struct
import threading
import time

# Identifiants des commandes utilisées (doc « Dobot Magician Communication Protocol »)
ID_GET_POSE = 10
ID_CLEAR_ALARMS = 21
ID_HOME = 31
ID_SUCTION = 62
ID_GRIPPER = 63
ID_PTP_COORD_PARAMS = 81
ID_PTP_COMMON_PARAMS = 83
ID_PTP = 84
ID_QUEUE_START = 240
ID_QUEUE_FORCE_STOP = 242
ID_QUEUE_CLEAR = 245
ID_QUEUE_INDEX = 246

MOVJ = 1   # mouvement articulaire vers (x, y, z) : rapide, trajectoire courbe
MOVL = 2   # mouvement en ligne droite vers (x, y, z) : pour monter / descendre

# Zone atteignable (mm), avec une marge de sécurité
RAYON_MIN, RAYON_MAX = 120.0, 315.0
Z_MIN, Z_MAX = -80.0, 150.0


class ErreurDobot(Exception):
    pass


class Interrompu(Exception):
    """Levée quand l'arrêt d'urgence coupe un mouvement en cours."""


def verifier_atteignable(x, y, z):
    r = math.hypot(x, y)
    if not RAYON_MIN <= r <= RAYON_MAX:
        raise ErreurDobot(f"hors de portée : {r:.0f} mm de l'axe (autorisé {RAYON_MIN:.0f} à {RAYON_MAX:.0f})")
    if not Z_MIN <= z <= Z_MAX:
        raise ErreurDobot(f"hauteur hors limites : z = {z:.0f} mm (autorisé {Z_MIN:.0f} à {Z_MAX:.0f})")


class Dobot:
    simulation = False

    def __init__(self, port):
        import serial  # importé ici pour que la simulation marche sans pyserial
        self.port = port
        try:
            self.ser = serial.Serial(port, 115200, timeout=0.3)
        except serial.SerialException as e:
            if "PermissionError" in str(e) or "Accès refusé" in str(e) or "Access is denied" in str(e):
                raise ErreurDobot(f"{port} est déjà utilisé par un autre programme "
                                  "(DobotStudio, Arduino IDE, autre fenêtre du serveur ?) : ferme-le et réessaie")
            raise ErreurDobot(f"impossible d'ouvrir {port} : {e}")
        self.verrou = threading.Lock()
        self.arret = threading.Event()
        try:
            time.sleep(0.5)
            self.ser.reset_input_buffer()
            self.reinitialiser_file()
            self._commande(ID_CLEAR_ALARMS, 0x01)
            self.vitesse(40)
            self.pose()  # vérifie que le Dobot répond
        except Exception:
            self.ser.close()  # sinon le port reste bloqué jusqu'au redémarrage du serveur
            raise

    # ---------- bas niveau ----------
    def _commande(self, ident, ctrl, params=b""):
        corps = bytes([ident, ctrl]) + params
        somme = (-sum(corps)) & 0xFF
        paquet = b"\xAA\xAA" + bytes([len(corps)]) + corps + bytes([somme])
        with self.verrou:
            self.ser.write(paquet)
            for _ in range(5):                      # on saute les réponses qui ne nous concernent pas
                reponse = self._lire_reponse()
                if reponse[0] == ident:
                    return reponse[2:]
        raise ErreurDobot(f"réponse inattendue à la commande {ident}")

    def _lire_reponse(self):
        limite = time.time() + 2
        precedent = b""
        while time.time() < limite:                 # recherche de l'en-tête AA AA
            octet = self.ser.read(1)
            if not octet:
                continue
            if precedent == b"\xAA" and octet == b"\xAA":
                break
            precedent = octet
        else:
            raise ErreurDobot("le Dobot ne répond pas (allumé ? bon port ?)")
        longueur = self.ser.read(1)
        if not longueur:
            raise ErreurDobot("réponse incomplète")
        corps = self.ser.read(longueur[0])
        somme = self.ser.read(1)
        if len(corps) != longueur[0] or not somme or (sum(corps) + somme[0]) & 0xFF:
            raise ErreurDobot("réponse corrompue (somme de contrôle)")
        return corps

    def _en_file(self, ident, params):
        """Envoie une commande mise en file d'attente et renvoie son numéro."""
        reponse = self._commande(ident, 0x03, params)
        return struct.unpack("<Q", reponse[:8])[0]

    def _attendre(self, index, delai=60):
        limite = time.time() + delai
        while time.time() < limite:
            if self.arret.is_set():
                raise Interrompu()
            courant = struct.unpack("<Q", self._commande(ID_QUEUE_INDEX, 0x00)[:8])[0]
            if courant >= index:
                return
            time.sleep(0.05)
        raise ErreurDobot("mouvement trop long (bloqué ? alarme ?)")

    # ---------- haut niveau ----------
    def reinitialiser_file(self):
        self._commande(ID_QUEUE_CLEAR, 0x01)
        self._commande(ID_QUEUE_START, 0x01)

    def vitesse(self, pourcent):
        p = float(max(5, min(100, pourcent)))
        self._commande(ID_PTP_COORD_PARAMS, 0x01, struct.pack("<4f", 200, 200, 200, 200))
        self._commande(ID_PTP_COMMON_PARAMS, 0x01, struct.pack("<2f", p, p))

    def pose(self):
        x, y, z, r = struct.unpack("<4f", self._commande(ID_GET_POSE, 0x00)[:16])
        return {"x": round(x, 1), "y": round(y, 1), "z": round(z, 1), "r": round(r, 1)}

    def aller(self, x, y, z, r=0.0, mode=MOVJ):
        verifier_atteignable(x, y, z)
        if self.arret.is_set():
            raise Interrompu()
        index = self._en_file(ID_PTP, struct.pack("<B4f", mode, x, y, z, r))
        self._attendre(index)

    def outil(self, actif, type_outil="ventouse"):
        ident = ID_SUCTION if type_outil == "ventouse" else ID_GRIPPER
        index = self._en_file(ident, struct.pack("<BB", 1, 1 if actif else 0))
        self._attendre(index, 5)

    def outil_repos(self, type_outil="ventouse"):
        """Coupe complètement la pompe (ventouse ou pince relâchée)."""
        ident = ID_SUCTION if type_outil == "ventouse" else ID_GRIPPER
        index = self._en_file(ident, struct.pack("<BB", 0, 0))
        self._attendre(index, 5)

    def origine(self):
        """Retour à l'origine (« Home ») : le Dobot se recale, ~20 s."""
        if self.arret.is_set():
            raise Interrompu()
        index = self._en_file(ID_HOME, struct.pack("<I", 0))
        self._attendre(index, 90)

    def arreter(self):
        """Arrêt d'urgence : stoppe le mouvement en cours et vide la file."""
        self.arret.set()
        try:
            self._commande(ID_QUEUE_FORCE_STOP, 0x01)
            self._commande(ID_QUEUE_CLEAR, 0x01)
            self._commande(ID_QUEUE_START, 0x01)
            self._commande(ID_CLEAR_ALARMS, 0x01)
        except ErreurDobot:
            pass

    def fermer(self):
        try:
            self.ser.close()
        except Exception:
            pass


class DobotSimule:
    """Bras virtuel : mêmes méthodes, mouvements à 120 mm/s, sans matériel."""
    simulation = True
    port = "simulation"

    def __init__(self):
        self.p = {"x": 200.0, "y": 0.0, "z": 50.0, "r": 0.0}
        self.arret = threading.Event()
        self.vitesse_mm_s = 120.0

    def vitesse(self, pourcent):
        self.vitesse_mm_s = 240.0 * max(5, min(100, pourcent)) / 100

    def pose(self):
        return {k: round(v, 1) for k, v in self.p.items()}

    def aller(self, x, y, z, r=0.0, mode=MOVJ):
        verifier_atteignable(x, y, z)
        if self.arret.is_set():
            raise Interrompu()
        depart = dict(self.p)
        cible = {"x": x, "y": y, "z": z, "r": r}
        distance = math.dist((depart["x"], depart["y"], depart["z"]), (x, y, z))
        duree = max(0.15, distance / self.vitesse_mm_s)
        t0 = time.time()
        while True:
            if self.arret.is_set():
                raise Interrompu()
            k = min(1.0, (time.time() - t0) / duree)
            for c in self.p:
                self.p[c] = depart[c] + (cible[c] - depart[c]) * k
            if k >= 1:
                return
            time.sleep(0.03)

    def outil(self, actif, type_outil="ventouse"):
        time.sleep(0.2)

    def outil_repos(self, type_outil="ventouse"):
        pass

    def origine(self):
        self.aller(200, 0, 50, 0)

    def arreter(self):
        self.arret.set()

    def fermer(self):
        pass


def lister_ports():
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    return [{"port": p.device, "nom": p.description} for p in list_ports.comports()]
