"""
Adapté pour la Raspberry Pi (Python 3.4, pyserial 2.6) à partir du travail du groupe
(dépôt Huguescy9/MorseN-Chess_SAE501, dobot/dobot.py). Même fonctionnement.

Pilotage du Dobot Magician par le port USB (protocole série officiel Dobot).

Format d'un paquet :  AA AA | longueur | id | ctrl | paramètres | somme de contrôle
  - longueur = 2 + nombre d'octets de paramètres
  - ctrl : bit 0 = écriture, bit 1 = commande mise en file d'attente
  - somme de contrôle = complément à 2 de (id + ctrl + paramètres), sur 1 octet

Les mouvements sont mis en file d'attente dans le Dobot : on récupère leur numéro
puis on attend que le Dobot ait fini de l'exécuter.

Le même protocole passe aussi par le module Wi-Fi « Wireless-2 » (UDP, port 8899), câble USB débranché :
tant que l'USB est relié, le Dobot ne répond pas au Wi-Fi.

Deux classes avec les mêmes méthodes :
  Dobot      -> le vrai bras : Dobot("COM4") ou Dobot("/dev/ttyUSB0") en USB (besoin de pyserial),
                Dobot("wifi:192.168.1.50") en Wi-Fi
  DobotSimule -> un bras virtuel pour tester sans matériel
"""

import math
import socket
import struct
import threading
import time


def distance(a, b):
    """Distance entre deux points (math.dist n'existe pas en Python 3.4)."""
    return math.sqrt(sum((p - q) ** 2 for p, q in zip(a, b)))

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
# Module Wi-Fi sur le port « Communication Interface » (protocole V1.1.5, § 1.17)
ID_WIFI_MODE, ID_WIFI_SSID, ID_WIFI_MDP, ID_WIFI_IP = 150, 151, 152, 153
ID_WIFI_MASQUE, ID_WIFI_PASSERELLE, ID_WIFI_DNS, ID_WIFI_CONNECTE = 154, 155, 156, 157

MOVJ = 1   # mouvement articulaire vers (x, y, z) : rapide, trajectoire courbe
MOVL = 2   # mouvement en ligne droite vers (x, y, z) : pour monter / descendre

# Zone atteignable (mm), avec une marge de sécurité
RAYON_MIN, RAYON_MAX = 120.0, 335.0   # les limites d'angles (J2, J3) restent le vrai garde-fou
Z_MIN, Z_MAX = -80.0, 150.0
ANGLE_MAX = 88.0   # rotation de la base : -90° à +90° (doc constructeur), avec une marge

ID_GET_ALARMS = 20

# Géométrie du bras (mm), vérifiée sur le vrai Dobot : les angles calculés retombent
# exactement sur ceux qu'il renvoie (Home : J2 = J3 = 45°).
BRAS_ARRIERE, AVANT_BRAS, DECALAGE_OUTIL = 135.0, 147.0, 59.7
# Limites des articulations, prudentes : le Dobot s'est bloqué avec l'avant-bras à J3 = -1°
# (bras presque tendu), alors que la doc annonce -15°. On garde de la marge.
J2_MIN, J2_MAX = -4.0, 82.0    # bras arrière : 0° = vertical, plus grand = penché en avant (doc : -5 à 85)
J3_MIN, J3_MAX = 8.0, 85.0     # avant-bras : 0° = horizontal, plus grand = pointe vers le bas
# Ouverture entre les deux bras (J3 - J2) : mesurée sur le vrai bras, il se bloque vers -55°
# (bras penché en avant et avant-bras presque horizontal : loin et bas). On garde 5° de marge.
OUVERTURE_MIN = -50.0


class ErreurDobot(Exception):
    pass


class Interrompu(Exception):
    """Levée quand l'arrêt d'urgence coupe un mouvement en cours."""


def angles(x, y, z):
    """Angles (J1, J2, J3) en degrés pour placer l'outil en (x, y, z), ou None si trop loin."""
    a, b = math.hypot(x, y) - DECALAGE_OUTIL, z
    d = math.hypot(a, b)
    if d == 0:
        return None
    c = (BRAS_ARRIERE ** 2 + d * d - AVANT_BRAS ** 2) / (2 * BRAS_ARRIERE * d)
    if abs(c) > 1:
        return None
    th = math.atan2(b, a) + math.acos(c)                    # inclinaison du bras arrière
    coude_a, coude_b = BRAS_ARRIERE * math.cos(th), BRAS_ARRIERE * math.sin(th)
    j2 = 90 - math.degrees(th)
    j3 = -math.degrees(math.atan2(b - coude_b, a - coude_a))
    return math.degrees(math.atan2(y, x)), j2, j3


def verifier_atteignable(x, y, z):
    r = math.hypot(x, y)
    angle = math.degrees(math.atan2(y, x))
    if abs(angle) > ANGLE_MAX:
        raise ErreurDobot("hors de portée : la base ne tourne que de -{:.0f}° à +{:.0f}° ".format(ANGLE_MAX, ANGLE_MAX) +
                          "(demandé {:.0f}°). X doit être positif (devant le Dobot)".format(angle))
    if not RAYON_MIN <= r <= RAYON_MAX:
        raise ErreurDobot("hors de portée : {:.0f} mm de l'axe (autorisé {:.0f} à {:.0f})".format(r, RAYON_MIN, RAYON_MAX))
    if not Z_MIN <= z <= Z_MAX:
        raise ErreurDobot("hauteur hors limites : z = {:.0f} mm (autorisé {:.0f} à {:.0f})".format(z, Z_MIN, Z_MAX))
    a = angles(x, y, z)
    if a is None:
        raise ErreurDobot("hors de portée : le bras ne peut pas aller si loin (x={:.0f} y={:.0f} z={:.0f})".format(x, y, z))
    _, j2, j3 = a
    if j3 < J3_MIN:
        raise ErreurDobot("hors de portée en x={:.0f} y={:.0f} z={:.0f} ".format(x, y, z) +
                          "(bras trop tendu vers le haut : descends ou rapproche-toi de la base)")
    if j2 > J2_MAX:
        raise ErreurDobot("hors de portée en x={:.0f} y={:.0f} z={:.0f} ".format(x, y, z) +
                          "(bras trop penché en avant : monte ou rapproche-toi de la base)")
    if j3 > J3_MAX or j2 < J2_MIN:
        raise ErreurDobot("hors de portée en x={:.0f} y={:.0f} z={:.0f} ".format(x, y, z) +
                          "(bras trop replié : éloigne-toi de la base ou monte)")
    if j3 - j2 < OUVERTURE_MIN:
        raise ErreurDobot("hors de portée en x={:.0f} y={:.0f} z={:.0f} ".format(x, y, z) +
                          "(bras trop ouvert, trop loin et trop bas : monte ou rapproche-toi de la base)")


def depassement(x, y, z):
    """De combien de degrés la position sort des limites (0 = dans les limites)."""
    a = angles(x, y, z)
    if a is None:
        return 999.0
    _, j2, j3 = a
    return (max(0, J3_MIN - j3) + max(0, j3 - J3_MAX) + max(0, J2_MIN - j2) + max(0, j2 - J2_MAX)
            + max(0, OUVERTURE_MIN - (j3 - j2)))


def verifier_trajet(depart, arrivee, mode):
    """Vérifie l'arrivée et, pour une ligne droite, une dizaine de points sur le chemin."""
    try:
        verifier_atteignable(*depart)
    except ErreurDobot:
        # Le bras est déjà hors limites (ex. déplacé à la main) : on accepte tout mouvement
        # qui le ramène vers la zone sûre, pour qu'il ne reste pas coincé.
        if abs(math.degrees(math.atan2(arrivee[1], arrivee[0]))) <= ANGLE_MAX \
                and depassement(*arrivee) < depassement(*depart):
            return
        raise ErreurDobot("le bras est en limite : déplace-le dans l'autre sens "
                          "(descendre ou se rapprocher de la base) pour le ramener en zone sûre")
    verifier_atteignable(*arrivee)
    if mode == MOVL:
        for k in range(1, 10):
            t = k / 10
            verifier_atteignable(*(d + (a - d) * t for d, a in zip(depart, arrivee)))


PORT_WIFI = 8899


class LienWifi:
    """Liaison UDP avec le module Wi-Fi, utilisée comme un port série (write, read, close)."""

    def __init__(self, ip):
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.settimeout(0.3)
        self.s.connect((ip, PORT_WIFI))              # n'accepte que les réponses de cette adresse
        self.recu = b""

    def write(self, paquet):
        self.s.send(paquet)                          # un paquet = un message : jamais coupé ni mélangé

    def read(self, n):
        while len(self.recu) < n:                    # une réponse peut arriver en plusieurs messages
            try:
                self.recu += self.s.recv(1024)
            except socket.timeout:
                break
        morceau, self.recu = self.recu[:n], self.recu[n:]
        return morceau

    def reset_input_buffer(self):
        """Oublie les réponses arrivées en retard."""
        self.recu = b""
        self.s.setblocking(False)
        try:
            while True:
                self.s.recv(1024)
        except (OSError, IOError):
            pass
        finally:
            self.s.settimeout(0.3)

    def close(self):
        self.s.close()


class Dobot:
    simulation = False
    sans_fil = False

    def __init__(self, port):
        self.port = port
        self.sans_fil = port.startswith("wifi:")
        self.derniere_pose = None                    # (heure, pose)
        self.verrou_pose = threading.Lock()
        self.muet_depuis = None                      # heure de la première demande restée sans réponse
        self.ser = self._ouvrir_wifi(port[5:]) if self.sans_fil else self._ouvrir_usb(port)
        self.verrou = threading.Lock()
        self.arret = threading.Event()
        try:
            time.sleep(0.5)
            (getattr(self.ser, 'reset_input_buffer', None) or self.ser.flushInput)()
            self.reinitialiser_file()
            self._commande(ID_CLEAR_ALARMS, 0x01)
            self.vitesse(40)
            self.pose()  # vérifie que le Dobot répond
        except Exception:
            self.ser.close()  # sinon le port reste bloqué jusqu'au redémarrage du serveur
            raise

    @staticmethod
    def _ouvrir_wifi(ip):
        try:
            return LienWifi(ip)
        except (OSError, IOError) as e:
            raise ErreurDobot("adresse Wi-Fi {} injoignable : {}".format(ip, e))

    @staticmethod
    def _ouvrir_usb(port):
        import serial  # importé ici pour que la simulation marche sans pyserial
        try:
            return serial.Serial(port, 115200, timeout=0.3)
        except serial.SerialException as e:
            if "PermissionError" in str(e) or "Accès refusé" in str(e) or "Access is denied" in str(e):
                raise ErreurDobot("{} est déjà utilisé par un autre programme ".format(port) +
                                  "(DobotStudio, Arduino IDE, autre fenêtre du serveur ?) : ferme-le et réessaie")
            raise ErreurDobot("impossible d'ouvrir {} : {}".format(port, e))

    # ---------- bas niveau ----------
    @staticmethod
    def _paquet(ident, ctrl, params=b""):
        corps = bytes([ident, ctrl]) + params
        return b"\xAA\xAA" + bytes([len(corps)]) + corps + bytes([(-sum(corps)) & 0xFF])

    def _commande(self, ident, ctrl, params=b""):
        paquet = self._paquet(ident, ctrl, params)
        # En Wi-Fi un message peut se perdre : on le renvoie. Sans danger, les positions sont absolues (refaire
        # le même mouvement ne change rien). Le recalage, lui, n'est envoyé qu'une fois, avec plus de patience.
        essais = 4 if self.sans_fil and ident != ID_HOME else 1
        delai = 2.0 if not self.sans_fil else 5.0 if ident == ID_HOME else 0.8     # mesuré : 24 ms, au pire 0,5 s
        with self.verrou:
            for essai in range(essais):
                if ctrl & 2 and self.arret.is_set():    # STOP : plus aucun mouvement ne part, même renvoyé
                    raise Interrompu()
                try:
                    if self.sans_fil:
                        self.ser.reset_input_buffer()
                    self.ser.write(paquet)
                    for _ in range(8):              # on saute les réponses qui ne nous concernent pas
                        reponse = self._lire_reponse(delai)
                        if reponse[0] == ident:
                            return reponse[2:]
                except ErreurDobot:
                    if essai == essais - 1:
                        raise
                except (OSError, IOError) as e:     # câble débranché, réseau coupé
                    if essai == essais - 1:
                        raise ErreurDobot("liaison avec le Dobot coupée ({})".format(e))
                    time.sleep(0.3)
        raise ErreurDobot("réponse inattendue à la commande {}".format(ident))

    def _lire_reponse(self, delai=2.0):
        limite = time.time() + delai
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
        p = {"x": round(x, 1), "y": round(y, 1), "z": round(z, 1), "r": round(r, 1)}
        self.derniere_pose, self.muet_depuis = (time.time(), p), None
        return p

    def pose_affichee(self):
        """Position pour l'affichage. En Wi-Fi, une position de moins d'1 s suffit : les pages la demandent
        trois fois par seconde, ce qui ralentirait les ordres du bras."""
        if not self.sans_fil:
            return self.pose()
        d = self.derniere_pose
        if d and time.time() - d[0] < 1:
            return d[1]
        if not self.verrou_pose.acquire(False):      # une autre page la demande déjà
            return d[1] if d else None
        debut = time.time()
        try:
            return self.pose()
        except ErreurDobot:
            self.muet_depuis = self.muet_depuis or debut
            raise
        finally:
            self.verrou_pose.release()

    def aller(self, x, y, z, r=0.0, mode=MOVJ):
        p = self.pose()
        verifier_trajet((p["x"], p["y"], p["z"]), (x, y, z), mode)
        if self.arret.is_set():
            raise Interrompu()
        self._commande(ID_CLEAR_ALARMS, 0x01)          # repart d'un état propre
        index = self._en_file(ID_PTP, struct.pack("<B4f", mode, x, y, z, r))
        try:
            if not self.sans_fil:      # en Wi-Fi, un échange de moins : l'arrivée suffit
                self._attendre(index, 5)   # rend la main quand le mouvement COMMENCE
            self._attendre_arrivee(x, y, z)
        except ErreurDobot:
            self.debloquer()           # sinon la commande refusée bloque toutes les suivantes
            raise

    def debloquer(self):
        """Vide la file du Dobot et efface les alarmes, pour pouvoir repartir après un refus."""
        for ident in (ID_QUEUE_FORCE_STOP, ID_QUEUE_CLEAR, ID_QUEUE_START, ID_CLEAR_ALARMS):
            try:
                self._commande(ident, 0x01)
            except ErreurDobot:
                pass

    def _attendre_arrivee(self, x, y, z, delai=60):
        """Attend que le bras soit réellement arrivé. Erreur s'il s'arrête loin de la cible
        (mouvement refusé par le Dobot : position impossible pour le bras)."""
        limite = time.time() + delai
        precedente, immobile_depuis = None, time.time()
        while time.time() < limite:
            if self.arret.is_set():
                raise Interrompu()
            p = self.pose()
            ecart = distance((p["x"], p["y"], p["z"]), (x, y, z))
            if ecart <= 2:
                return
            # Pas de test sur les alarmes : certaines restent actives sans bloquer le bras
            # (ex. 0x12, impossible à effacer) et feraient échouer des mouvements valides.
            if precedente and distance((p["x"], p["y"], p["z"]), precedente) > 0.2:
                immobile_depuis = time.time()
            precedente = (p["x"], p["y"], p["z"])
            if time.time() - immobile_depuis > (4 if self.sans_fil else 1.5):      # ne bouge plus et pas arrivé
                raise ErreurDobot("le Dobot n'a pas pu aller en x={:.0f} y={:.0f} z={:.0f} ".format(x, y, z) +
                                  "(arrêté à {:.0f} mm de la cible : position impossible ?)".format(ecart))
            time.sleep(0.05)
        raise ErreurDobot("mouvement trop long (bloqué ? alarme ?)")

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
        try:
            index = self._en_file(ID_HOME, struct.pack("<I", 0))
        except ErreurDobot:
            if not self.sans_fil:
                raise
            self.debloquer()                         # la réponse s'est perdue : le bras a pu partir, on l'arrête
            raise ErreurDobot("le recalage n'a pas été confirmé en Wi-Fi : recommence")
        self._attendre(index, 90)

    def arreter(self):
        """Arrêt d'urgence : stoppe le mouvement en cours et vide la file."""
        self.arret.set()
        if self.sans_fil:                            # tout de suite, sans attendre la réponse en cours, et 3 fois
            for _ in range(3):
                try:
                    self.ser.write(self._paquet(ID_QUEUE_FORCE_STOP, 0x01))
                    self.ser.write(self._paquet(ID_QUEUE_CLEAR, 0x01))
                except (OSError, IOError):
                    pass
                time.sleep(0.02)
        try:
            self._commande(ID_QUEUE_FORCE_STOP, 0x01)
            self._commande(ID_QUEUE_CLEAR, 0x01)
            self._commande(ID_QUEUE_START, 0x01)
            self._commande(ID_CLEAR_ALARMS, 0x01)
        except ErreurDobot:
            pass

    def wifi_etat(self):
        """Lit la configuration du module Wi-Fi (lecture seule)."""
        adr = lambda ident, debut=0: ".".join(str(o) for o in bytearray(self._commande(ident, 0x00)[debut:debut + 4]))
        connecte = bytearray(self._commande(ID_WIFI_CONNECTE, 0x00))[:1] == bytearray([1])   # avant l'adresse
        ip = bytearray(self._commande(ID_WIFI_IP, 0x00))
        brut = self._commande(ID_WIFI_SSID, 0x00).split(b"\0")[0]
        propre = brut                                # coupé au premier octet qui n'est pas du texte
        for k, o in enumerate(bytearray(brut)):
            if o < 32:
                propre = brut[:k]
                break
        return {"actif": bool(bytearray(self._commande(ID_WIFI_MODE, 0x00))[:1] == bytearray([1])),
                "ssid": propre.decode("utf-8", "replace"),
                "abime": propre != brut,             # octets parasites : réglage à refaire
                "dhcp": bool(ip[0]) if ip else None, "ip": ".".join(str(o) for o in ip[1:5]),
                "masque": adr(ID_WIFI_MASQUE), "passerelle": adr(ID_WIFI_PASSERELLE), "dns": adr(ID_WIFI_DNS),
                "connecte": connecte}

    def wifi_regler(self, ssid, mdp, dhcp, ip, masque, passerelle, dns):
        """Configure le module Wi-Fi : réseau, mot de passe, adresse (fixe ou DHCP).
        Les textes finissent par un octet nul : sans lui, le Dobot garde à la suite des restes de sa mémoire."""
        textes = ((ID_WIFI_SSID, ssid.encode("utf-8"), "le nom du réseau"), (ID_WIFI_MDP, mdp.encode("utf-8"), "le mot de passe"))
        octets = lambda a: bytes(bytearray(int(x) for x in a.split(".")))
        self._commande(ID_WIFI_MODE, 0x01, b"\x01")
        for ident, texte, _ in textes:
            self._commande(ident, 0x01, texte + b"\0")
        self._commande(ID_WIFI_IP, 0x01, bytes(bytearray([1 if dhcp else 0])) + octets(ip))
        self._commande(ID_WIFI_MASQUE, 0x01, octets(masque))
        self._commande(ID_WIFI_PASSERELLE, 0x01, octets(passerelle))
        self._commande(ID_WIFI_DNS, 0x01, octets(dns))
        for ident, texte, nom in textes:             # relecture : le module a-t-il bien tout retenu ?
            if self._commande(ident, 0x00).split(b"\0")[0] != texte:
                raise ErreurDobot("module Wi-Fi : {} a été mal enregistré, réessaie".format(nom))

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

    def pose_affichee(self):
        return self.pose()

    def aller(self, x, y, z, r=0.0, mode=MOVJ):
        verifier_trajet((self.p["x"], self.p["y"], self.p["z"]), (x, y, z), mode)
        if self.arret.is_set():
            raise Interrompu()
        depart = dict(self.p)
        cible = {"x": x, "y": y, "z": z, "r": r}
        dist_mm = distance((depart["x"], depart["y"], depart["z"]), (x, y, z))
        duree = max(0.15, dist_mm / self.vitesse_mm_s)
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

    def wifi_etat(self):
        raise ErreurDobot("simulation : pas de module Wi-Fi")

    def wifi_regler(self, *a):
        raise ErreurDobot("simulation : pas de module Wi-Fi")

    def arreter(self):
        self.arret.set()

    def fermer(self):
        pass


def lister_ports():
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    ports = []
    for p in list_ports.comports():
        if isinstance(p, tuple):                        # pyserial 2.x : (port, description, hwid)
            ports.append({"port": p[0], "nom": p[1]})
        else:
            ports.append({"port": p.device, "nom": p.description})
    return ports
