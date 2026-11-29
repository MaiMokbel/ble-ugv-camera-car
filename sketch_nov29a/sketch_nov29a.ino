// ===== UGV HOLD-TO-DRIVE + SENSORS + OBSTACLE STOP =====
// The car only moves WHILE an arrow key is held on the laptop (ble_drive.py):
//   HOLD UP     = all four wheels forward
//   HOLD DOWN   = all four wheels backward
//   HOLD RIGHT  = right wheels FORWARD, left wheels BACKWARD
//   HOLD LEFT   = left wheels FORWARD, right wheels BACKWARD
//   release     = stop
//   1-9         = speed (1 = very slow, 9 = full)
// Bluetooth commands: F B L R S 1-9
// The laptop repeats the current command several times per second while a key
// is held. If the commands stop arriving (key released, Bluetooth lost), the car stops.
//
// Sensors (sent to the laptop once per second):
//   LM35 temperature  -> A0
//   LDR light level   -> A1
//   Ultrasonic        -> TRIG D2, ECHO D3   (mounted at the FRONT)
//   MPU6050           -> SDA A4, SCL A5 (I2C 0x68)
//
// OBSTACLE STOP: if something is closer than 20 cm, the car will not move
// forward (even with UP held). Backward, left and right still work.

#include <SoftwareSerial.h>
#include <Wire.h>

// Bluetooth: Arduino RX = D10, TX = D11
SoftwareSerial BT(10, 11);

// Left motor (L298N)
const int IN1 = 4;
const int IN2 = 7;
const int ENA = 5;

// Right motor (L298N)
const int IN3 = 8;
const int IN4 = 9;
const int ENB = 6;

// Sensors
#define LM35_PIN A0
#define LDR_PIN  A1
#define TRIG_PIN 2
#define ECHO_PIN 3
#define MPU6050_ADDR 0x68

// ---------- Tuning ----------
// Stop if no command arrives for this long (laptop repeats every 0.15 s).
const unsigned long COMMAND_TIMEOUT_MS = 600;

// Obstacle stop
const bool  USE_OBSTACLE_STOP = true;
const float STOP_DISTANCE_CM  = 20.0;  // no forward if closer than this
const float CLEAR_DISTANCE_CM = 25.0;  // forward allowed again above this
const int   CLOSE_READINGS_NEEDED = 2; // readings in a row (filters noise)
const unsigned long ULTRA_EVERY_MS = 50;      // distance check 20x per second
const unsigned long ECHO_TIMEOUT_US = 15000;  // ~2.5 m max range

// Sensor report to laptop
const unsigned long REPORT_EVERY_MS = 1000;

// Swap forward/backward if UP drives the wrong way (only affects UP/DOWN).
const bool REVERSE_DRIVE = true;

// Speed levels for keys 1-9 (PWM 0-255).
const int SPEEDS[9] = {35, 45, 55, 70, 90, 120, 160, 210, 255};
const int MIN_PWM = 35;            // below this the motors only hum

// Turning: spinning in place needs much more power than driving straight
// (the wheels skid sideways), so turns get extra power.
const int TURN_BOOST_PCT = 160;    // turn speed = 160% of current speed...
const int TURN_BOOST_MIN = 30;     // ...and at least +30 PWM
const int TURN_MIN_PWM   = 160;    // ...and never less than this

// Smoothness: how fast the wheels change speed (PWM per 10 ms).
const int ACCEL_STEP = 3;          // speeding up  (0 -> 255 in about 0.85 s)
const int DECEL_STEP = 10;         // slowing down (255 -> 0 in about 0.25 s)
const unsigned long TICK_MS = 10;

// Gentle kick-start so very slow speeds don't stall.
const int KICK_PWM = 120;
const unsigned long KICK_MS = 60;
// ----------------------------

int motorSpeed = SPEEDS[0];        // start at the slowest speed
char mode = 'S';                   // 'F', 'B', 'L', 'R' or 'S'

int curL = 0, curR = 0;            // current signed PWM of each wheel
unsigned long kickUntilL = 0, kickUntilR = 0;
unsigned long lastRx = 0, lastTick = 0, lastUltra = 0, lastReport = 0;

float distanceCm = -1;             // -1 = no echo (nothing in range)
int closeCount = 0;
bool blocked = false;              // true = obstacle ahead, forward not allowed
bool mpuOk = false;

void report(const String &message) {
  BT.println(message);
  Serial.println(message);
}

// ---------- Motors ----------
void applyWheel(int v, int inA, int inB, int en, unsigned long kickUntil) {
  digitalWrite(inA, v > 0 ? HIGH : LOW);
  digitalWrite(inB, v < 0 ? HIGH : LOW);
  int pwm = abs(v);
  if (v != 0 && millis() < kickUntil && pwm < KICK_PWM) pwm = KICK_PWM;
  analogWrite(en, pwm);
}

// Move cur one step toward target, then handle the dead band.
int rampWheel(int cur, int target, unsigned long &kickUntil) {
  int next = cur;
  if (cur != target) {
    bool speedingUp = (target > 0 && cur >= 0 && target > cur) ||
                      (target < 0 && cur <= 0 && target < cur);
    int step = speedingUp ? ACCEL_STEP : DECEL_STEP;
    next = (cur < target) ? min(cur + step, target) : max(cur - step, target);
  }

  // Dead band: jump past the speeds where the motor only hums.
  if (next != 0 && abs(next) < MIN_PWM) {
    bool sameSign = (next > 0) == (target > 0);
    if (target != 0 && sameSign) next = (next > 0) ? MIN_PWM : -MIN_PWM;
    else next = 0;
  }

  if (cur == 0 && next != 0) kickUntil = millis() + KICK_MS;  // starting from rest
  return next;
}

void computeTargets(int &targetL, int &targetR) {
  long turn = max((long)motorSpeed * TURN_BOOST_PCT / 100,
                  (long)motorSpeed + TURN_BOOST_MIN);
  if (turn < TURN_MIN_PWM) turn = TURN_MIN_PWM;
  if (turn > 255) turn = 255;
  int fwd = REVERSE_DRIVE ? -1 : 1;

  switch (mode) {
    case 'F': targetL =  fwd * motorSpeed; targetR =  fwd * motorSpeed; break;
    case 'B': targetL = -fwd * motorSpeed; targetR = -fwd * motorSpeed; break;
    case 'R': targetL = -(int)turn;        targetR =  (int)turn;        break;  // right fwd, left back
    case 'L': targetL =  (int)turn;        targetR = -(int)turn;        break;  // left fwd, right back
    default:  targetL = 0;                 targetR = 0;                 break;
  }
}

void hardStop() {
  mode = 'S';
  curL = curR = 0;
  applyWheel(0, IN1, IN2, ENA, 0);
  applyWheel(0, IN3, IN4, ENB, 0);
}

void setMode(char m) {
  if (m == 'F' && USE_OBSTACLE_STOP && blocked) m = 'S';   // never forward into a wall
  if (m == mode) return;
  mode = m;
  switch (m) {
    case 'F': report("Forward");    break;
    case 'B': report("Backward");   break;
    case 'L': report("Turn left");  break;
    case 'R': report("Turn right"); break;
    default:  report("Stop");       break;
  }
}

// ---------- Sensors ----------
float readDistanceCm() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  unsigned long duration = pulseIn(ECHO_PIN, HIGH, ECHO_TIMEOUT_US);
  if (duration == 0) return -1;      // no echo = nothing in range
  return duration * 0.0343 / 2.0;
}

void checkObstacle() {
  distanceCm = readDistanceCm();
  bool close = (distanceCm > 0 && distanceCm < STOP_DISTANCE_CM);

  closeCount = close ? closeCount + 1 : 0;

  if (!blocked && closeCount >= CLOSE_READINGS_NEEDED) {
    blocked = true;
    if (mode == 'F') {
      hardStop();                    // stop NOW, no smooth ramp
      report("OBSTACLE " + String(distanceCm, 1) + "cm - STOPPED");
    } else {
      report("OBSTACLE " + String(distanceCm, 1) + "cm - forward blocked");
    }
  } else if (blocked && (distanceCm < 0 || distanceCm > CLEAR_DISTANCE_CM)) {
    blocked = false;
    report("Path clear");
  }
}

bool initMpu() {
  Wire.beginTransmission(MPU6050_ADDR);
  Wire.write(0x6B);   // power management
  Wire.write(0);      // wake up
  return Wire.endTransmission() == 0;
}

void sendSensorReport() {
  float temperature = analogRead(LM35_PIN) * (5.0 / 1023.0) * 100.0;
  int lightLevel = analogRead(LDR_PIN);

  String line = "T:" + String(temperature, 1) + "C L:" + String(lightLevel) +
                " D:" + (distanceCm < 0 ? String("--") : String(distanceCm, 1)) + "cm";

  if (mpuOk) {
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x3B);
    if (Wire.endTransmission(false) == 0 &&
        Wire.requestFrom(MPU6050_ADDR, 14, true) == 14) {
      int16_t ax = Wire.read() << 8 | Wire.read();
      int16_t ay = Wire.read() << 8 | Wire.read();
      int16_t az = Wire.read() << 8 | Wire.read();
      Wire.read(); Wire.read();                  // skip MPU temperature
      int16_t gx = Wire.read() << 8 | Wire.read();
      int16_t gy = Wire.read() << 8 | Wire.read();
      int16_t gz = Wire.read() << 8 | Wire.read();
      line += " A:" + String(ax) + "," + String(ay) + "," + String(az) +
              " G:" + String(gx) + "," + String(gy) + "," + String(gz);
    } else {
      line += " MPU:err";
    }
  } else {
    line += " MPU:none";
  }

  if (blocked) line += " BLOCKED";
  report(line);
}

// ---------- Setup / loop ----------
void setup() {
  Serial.begin(9600);
  BT.begin(9600);

  pinMode(IN1, OUTPUT); pinMode(IN2, OUTPUT); pinMode(ENA, OUTPUT);
  pinMode(IN3, OUTPUT); pinMode(IN4, OUTPUT); pinMode(ENB, OUTPUT);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);

  hardStop();

  Wire.begin();
  Wire.setWireTimeout(3000, true);   // never freeze if the MPU is unplugged
  mpuOk = initMpu();

  lastRx = millis();
  report(String("UGV READY - MPU6050 ") + (mpuOk ? "OK" : "NOT FOUND"));
}

void loop() {
  // 1. Commands
  while (BT.available()) {
    char c = BT.read();
    if (c >= 'a' && c <= 'z') c -= 32;   // accept lower case too

    if (c == 'F' || c == 'B' || c == 'L' || c == 'R' || c == 'S') {
      lastRx = millis();
      setMode(c);
    } else if (c >= '1' && c <= '9') {
      lastRx = millis();
      if (motorSpeed != SPEEDS[c - '1']) {
        motorSpeed = SPEEDS[c - '1'];
        report("Speed " + String(c) + " (PWM " + String(motorSpeed) + ")");
      }
    }
  }

  // 2. Key released / signal lost -> stop
  if (mode != 'S' && millis() - lastRx > COMMAND_TIMEOUT_MS) {
    setMode('S');
  }

  // 3. Obstacle check
  if (millis() - lastUltra >= ULTRA_EVERY_MS) {
    lastUltra = millis();
    if (USE_OBSTACLE_STOP) checkObstacle();
    else distanceCm = readDistanceCm();
  }

  // 4. Smooth ramping every 10 ms
  if (millis() - lastTick >= TICK_MS) {
    lastTick = millis();
    int targetL, targetR;
    computeTargets(targetL, targetR);
    curL = rampWheel(curL, targetL, kickUntilL);
    curR = rampWheel(curR, targetR, kickUntilR);
    applyWheel(curL, IN1, IN2, ENA, kickUntilL);
    applyWheel(curR, IN3, IN4, ENB, kickUntilR);
  }

  // 5. Sensor report once per second
  if (millis() - lastReport >= REPORT_EVERY_MS) {
    lastReport = millis();
    sendSensorReport();
  }
}
