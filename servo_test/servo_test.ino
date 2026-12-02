/*
 * MorseN'Chess - Étape 1 : piloter les 6 servomoteurs du bras
 * -----------------------------------------------------------
 * Carte : Arduino Uno
 *
 * Câblage (signal de chaque servo -> broche Arduino) :
 *   Servo 1 -> D3     Servo 4 -> D9
 *   Servo 2 -> D5     Servo 5 -> D10
 *   Servo 3 -> D6     Servo 6 -> D11
 *   + (rouge) de tous les servos -> + de l'ALIMENTATION EXTERNE 5-6 V
 *   - (marron) de tous les servos -> - de l'alimentation externe
 *   GND Arduino -> - de l'alimentation externe (masse commune, OBLIGATOIRE)
 *   Ne jamais alimenter ces servos métalliques par le 5 V de l'Arduino :
 *   ils tirent jusqu'à 2 A chacun, le port USB se coupe.
 *
 * Les servos sont numérotés de 1 à 6 (en interne : tableaux 0 à 5).
 * Commandes dans le Moniteur série (115200 bauds, "Nouvelle ligne") :
 *   3 45   -> servo 3 à 45°
 *   s 3    -> petit balayage du servo 3 autour de sa position de repos
 *   r      -> tous les servos en position de repos
 *   ?      -> affiche les angles actuels
 *   v      -> affiche la version du programme
 *   !      -> ARRÊT D'URGENCE : relâche tous les servos (même en plein mouvement)
 */

#include <Servo.h>

// ===== Version =====
// À augmenter à chaque modification de ce fichier, ET dans index.html (VERSION_ARDUINO).
// L'interface compare les deux à la connexion et prévient s'il faut re-téléverser.
const int VERSION = 3;

// ===== Réglages =====
const int NB_SERVOS = 6;
const int PIN_SERVO[NB_SERVOS]   = {3, 5, 6, 9, 10, 11};
const int ANGLE_MIN[NB_SERVOS]   = {10, 10, 10, 10, 10, 10};    // à resserrer une fois le bras observé
const int ANGLE_MAX[NB_SERVOS]   = {170, 170, 170, 170, 170, 170};    // servo 2 : tremble entre 130 et 150° (poids du bras) -> mouvements à adapter
const int ANGLE_REPOS[NB_SERVOS] = {90, 90, 90, 90, 90, 90};    // à régler : pose sûre du bras

// Sortie PWM : période 20 ms (50 Hz), gérée par la bibliothèque Servo.
// Largeur d'impulsion : PULSE_MIN µs = 0°, PULSE_MAX µs = 180°.
const int PULSE_MIN = 500;
const int PULSE_MAX = 2400;

// Vitesse : 1° toutes les N ms. Servos 2 et 3 (épaule, biellette) plus lents : ils portent
// tout le bras et tremblent sur les grands mouvements rapides.
const int DELAI_PAS_MS[NB_SERVOS] = {15, 30, 30, 15, 15, 15};
const int AMPLITUDE_TEST = 30;   // balayage = repos ± 30°, pour ne pas taper la table
const int DELAI_ATTACH   = 400;  // les servos s'activent l'un après l'autre (évite le pic de courant)

// ===== Variables =====
Servo servo[NB_SERVOS];
int angleActuel[NB_SERVOS];

// ===== Arrêt d'urgence =====
// Commande "!" : coupe le signal PWM de tous les servos (detach).
// Ils ne forcent plus du tout -> le bras devient mou et peut retomber.
// Le servo se réactive à la prochaine commande qui le concerne.
void arretUrgence() {
  for (int i = 0; i < NB_SERVOS; i++) servo[i].detach();
  while (Serial.available()) Serial.read();    // jette les ordres en attente
  Serial.println("ARRET D'URGENCE : servos relaches");
}

// Vrai si un "!" vient d'arriver : vérifié pendant les mouvements
bool urgenceDemandee() {
  if (Serial.available() && Serial.peek() == '!') { arretUrgence(); return true; }
  return false;
}

void activer(int i) {
  if (!servo[i].attached()) {
    servo[i].write(angleActuel[i]);
    servo[i].attach(PIN_SERVO[i], PULSE_MIN, PULSE_MAX);
  }
}

// Déplace un servo progressivement, degré par degré.
// Renvoie false si le mouvement a été interrompu par l'arrêt d'urgence.
bool allerA(int i, int cible) {
  cible = constrain(cible, ANGLE_MIN[i], ANGLE_MAX[i]);
  activer(i);
  int pas = (cible > angleActuel[i]) ? 1 : -1;
  while (angleActuel[i] != cible) {
    if (urgenceDemandee()) return false;
    angleActuel[i] += pas;
    servo[i].write(angleActuel[i]);
    delay(DELAI_PAS_MS[i]);
  }
  Serial.print("Servo "); Serial.print(i + 1);
  Serial.print(" -> "); Serial.print(cible); Serial.println(" deg");
  return true;
}

void balayage(int i) {
  Serial.print("Balayage servo "); Serial.println(i + 1);
  if (!allerA(i, ANGLE_REPOS[i] - AMPLITUDE_TEST)) return;
  delay(300);
  if (!allerA(i, ANGLE_REPOS[i] + AMPLITUDE_TEST)) return;
  delay(300);
  allerA(i, ANGLE_REPOS[i]);
}

void repos() {
  for (int i = 0; i < NB_SERVOS; i++) if (!allerA(i, ANGLE_REPOS[i])) return;
}

void afficherEtat() {
  for (int i = 0; i < NB_SERVOS; i++) {
    Serial.print("Servo "); Serial.print(i + 1);
    Serial.print(" (D"); Serial.print(PIN_SERVO[i]); Serial.print(") : ");
    Serial.print(angleActuel[i]); Serial.println(" deg");
  }
}

// n = numéro tapé (1 à 6)
bool numeroValide(int n) {
  if (n < 1 || n > NB_SERVOS) {
    Serial.println("Erreur : numero de servo entre 1 et 6");
    return false;
  }
  return true;
}

void traiterCommande(String ligne) {
  ligne.trim();
  if (ligne.length() == 0) return;

  if (ligne == "!") { arretUrgence(); return; }
  if (ligne == "r") { repos(); return; }
  if (ligne == "?") { afficherEtat(); return; }
  if (ligne == "v") { Serial.print("Version "); Serial.println(VERSION); return; }

  if (ligne.startsWith("s")) {                 // "s 3"
    int n = ligne.substring(1).toInt();
    if (numeroValide(n)) balayage(n - 1);
    return;
  }

  int espace = ligne.indexOf(' ');             // "3 45"
  if (espace < 0) {
    Serial.println("Format : <numero 1-6> <angle>, ex : 3 45");
    return;
  }
  int n     = ligne.substring(0, espace).toInt();
  int angle = ligne.substring(espace + 1).toInt();
  if (!numeroValide(n)) return;
  n--;                                         // numéro 1-6 -> index 0-5
  if (angle < ANGLE_MIN[n] || angle > ANGLE_MAX[n]) {
    Serial.print("Refuse : angle hors limites (");
    Serial.print(ANGLE_MIN[n]); Serial.print("-");
    Serial.print(ANGLE_MAX[n]); Serial.println(")");
    return;
  }
  allerA(n, angle);
}

// ===== setup : exécuté une fois au démarrage =====
void setup() {
  Serial.begin(115200);
  for (int i = 0; i < NB_SERVOS; i++) {
    angleActuel[i] = ANGLE_REPOS[i];
    servo[i].write(ANGLE_REPOS[i]);                       // angle fixé AVANT attach : limite le saut
    servo[i].attach(PIN_SERVO[i], PULSE_MIN, PULSE_MAX);  // active la sortie PWM sur la broche
    delay(DELAI_ATTACH);
  }
  Serial.print("MorseN'Chess v"); Serial.print(VERSION); Serial.println(" - 6 servos prets");
  Serial.println("Commandes : '3 45' | 's 3' balayage | 'r' repos | '?' etat | '!' arret");
  afficherEtat();
}

// ===== loop : exécuté en boucle =====
void loop() {
  if (Serial.available()) {
    traiterCommande(Serial.readStringUntil('\n'));
  }
}
