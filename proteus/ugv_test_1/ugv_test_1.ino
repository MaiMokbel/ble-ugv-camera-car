/*
  UGV — Stage 1 hardware/simulation test sketch
  Board: Arduino UNO (UNO1 in Proteus)

  Pin map (matches the project pin plan):
    A0  LM35 VOUT            A4  MPU6050 SDA
    A1  LDR divider          A5  MPU6050 SCL
    D2  HC-SR04 TRIG         D3  HC-SR04 ECHO
    D4  L298 IN1             D5  L298 ENA (PWM)
    D6  L298 ENB (PWM)       D7  L298 IN2
    D8  L298 IN3             D9  L298 IN4
    D10 HC-05 TXD (Arduino RX)
    D11 HC-05 RXD via divider (Arduino TX)
    D12/D13 ESP32-CAM — not used in this test

  What it does:
    - Every 1 s: sends LM35, LDR, distance and MPU6050 readings to the
      HC-05 virtual phone AND to the hardware Serial (D1) at 9600 baud.
    - AUTO mode (default): runs the motors through
      forward -> stop -> backward -> stop -> left -> stop -> right -> stop.
    - Commands from the HC-05 phone (single characters):
      F = forward, B = backward, L = left, R = right, S = stop,
      A = back to AUTO test cycle.
*/

#include <SoftwareSerial.h>
#include <Wire.h>

// ---------- Pins ----------
const uint8_t PIN_TRIG = 2;
const uint8_t PIN_ECHO = 3;
const uint8_t PIN_IN1  = 4;
const uint8_t PIN_ENA  = 5;
const uint8_t PIN_ENB  = 6;
const uint8_t PIN_IN2  = 7;
const uint8_t PIN_IN3  = 8;
const uint8_t PIN_IN4  = 9;
const uint8_t PIN_BT_RX = 10;   // connected to HC-05 TXD
const uint8_t PIN_BT_TX = 11;   // to HC-05 RXD through divider
const uint8_t PIN_LM35 = A0;
const uint8_t PIN_LDR  = A1;

const uint8_t MPU_ADDR = 0x68;  // AD0 not connected -> 0x68
const uint8_t MOTOR_SPEED = 180; // 0..255 PWM

SoftwareSerial bt(PIN_BT_RX, PIN_BT_TX);

// Declared here, before any function, so the Arduino IDE's
// auto-generated function prototypes can see this type.
enum Motion { STOP, FORWARD, BACKWARD, LEFT, RIGHT };

// ---------- Motor control ----------
void setLeft(int dir, uint8_t speed) {   // dir: 1 fwd, -1 back, 0 stop
  digitalWrite(PIN_IN1, dir > 0 ? HIGH : LOW);
  digitalWrite(PIN_IN2, dir < 0 ? HIGH : LOW);
  analogWrite(PIN_ENA, dir == 0 ? 0 : speed);
}

void setRight(int dir, uint8_t speed) {
  digitalWrite(PIN_IN3, dir > 0 ? HIGH : LOW);
  digitalWrite(PIN_IN4, dir < 0 ? HIGH : LOW);
  analogWrite(PIN_ENB, dir == 0 ? 0 : speed);
}

const char* motionName(Motion m) {
  switch (m) {
    case FORWARD:  return "FWD";
    case BACKWARD: return "BACK";
    case LEFT:     return "LEFT";
    case RIGHT:    return "RIGHT";
    default:       return "STOP";
  }
}

Motion currentMotion = STOP;

void drive(Motion m) {
  currentMotion = m;
  switch (m) {
    case FORWARD:  setLeft( 1, MOTOR_SPEED); setRight( 1, MOTOR_SPEED); break;
    case BACKWARD: setLeft(-1, MOTOR_SPEED); setRight(-1, MOTOR_SPEED); break;
    case LEFT:     setLeft(-1, MOTOR_SPEED); setRight( 1, MOTOR_SPEED); break;
    case RIGHT:    setLeft( 1, MOTOR_SPEED); setRight(-1, MOTOR_SPEED); break;
    default:       setLeft( 0, 0);           setRight( 0, 0);           break;
  }
}

// ---------- Sensors ----------
float readTemperatureC() {
  int raw = analogRead(PIN_LM35);
  return raw * (500.0 / 1023.0);         // 10 mV/°C at 5 V reference
}

int readLight() {
  return analogRead(PIN_LDR);            // higher = brighter
}

// Returns distance in cm, or -1 if no echo within ~30 ms
float readDistanceCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  unsigned long us = pulseIn(PIN_ECHO, HIGH, 30000UL);
  if (us == 0) return -1;
  return us / 58.0;
}

bool mpuOk = false;

void mpuWrite(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(reg);
  Wire.write(val);
  Wire.endTransmission();
}

bool mpuInit() {
  mpuWrite(0x6B, 0x00);                  // PWR_MGMT_1: wake up
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x75);                      // WHO_AM_I
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(MPU_ADDR, (uint8_t)1) != 1) return false;
  uint8_t who = Wire.read();
    return true;   // device answered on I2C
}

bool mpuReadAccel(float &ax, float &ay, float &az) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x3B);                      // ACCEL_XOUT_H
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(MPU_ADDR, (uint8_t)6) != 6) return false;
  int16_t x = (Wire.read() << 8) | Wire.read();
  int16_t y = (Wire.read() << 8) | Wire.read();
  int16_t z = (Wire.read() << 8) | Wire.read();
  ax = x / 16384.0;                      // ±2 g default range
  ay = y / 16384.0;
  az = z / 16384.0;
  return true;
}

// ---------- Output to both phone and Serial ----------
void out(const String &s) {
  Serial.println(s);
  bt.println(s);
}

// ---------- Auto test cycle ----------
bool autoMode = true;
const Motion autoSeq[] = { FORWARD, STOP, BACKWARD, STOP, LEFT, STOP, RIGHT, STOP };
const unsigned long autoTime[] = { 2000, 1000, 2000, 1000, 2000, 1000, 2000, 1000 };
const uint8_t AUTO_STEPS = sizeof(autoSeq) / sizeof(autoSeq[0]);
uint8_t autoStep = 0;
unsigned long stepStart = 0;
unsigned long lastReport = 0;

void setup() {
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_IN1, OUTPUT);
  pinMode(PIN_IN2, OUTPUT);
  pinMode(PIN_IN3, OUTPUT);
  pinMode(PIN_IN4, OUTPUT);
  pinMode(PIN_ENA, OUTPUT);
  pinMode(PIN_ENB, OUTPUT);
  drive(STOP);

  Serial.begin(9600);
  bt.begin(9600);

  Wire.begin();
#if defined(WIRE_HAS_TIMEOUT)
  Wire.setWireTimeout(3000, true);       // don't hang if MPU is missing
#endif
  mpuOk = mpuInit();

  out(F("UGV TEST START"));
  out(mpuOk ? F("MPU6050: OK") : F("MPU6050: NO RESPONSE"));
  out(F("Cmds: F B L R S A"));

  drive(autoSeq[0]);
  stepStart = millis();
}

void handleCommand(char c) {
  switch (c) {
    case 'F': case 'f': autoMode = false; drive(FORWARD);  break;
    case 'B': case 'b': autoMode = false; drive(BACKWARD); break;
    case 'L': case 'l': autoMode = false; drive(LEFT);     break;
    case 'R': case 'r': autoMode = false; drive(RIGHT);    break;
    case 'S': case 's': autoMode = false; drive(STOP);     break;
    case 'A': case 'a':
      autoMode = true; autoStep = 0;
      drive(autoSeq[0]); stepStart = millis();
      break;
    default: return;                     // ignore newlines/other chars
  }
  out(String(F("CMD ")) + c + F(" -> ") + motionName(currentMotion));
}

void loop() {
  // 1) Bluetooth commands
  while (bt.available()) handleCommand((char)bt.read());

  // 2) Auto motor sequence
  if (autoMode && millis() - stepStart >= autoTime[autoStep]) {
    autoStep = (autoStep + 1) % AUTO_STEPS;
    drive(autoSeq[autoStep]);
    stepStart = millis();
  }

  // 3) Sensor report once per second
  if (millis() - lastReport >= 1000) {
    lastReport = millis();

    float t = readTemperatureC();
    int light = readLight();
    float d = readDistanceCm();

    String line = String(F("T=")) + String(t, 1) + F("C L=") + light +
                  F(" D=") + (d < 0 ? String(F("--")) : String(d, 1)) + F("cm M=") +
                  motionName(currentMotion) + (autoMode ? F("(A)") : F(""));
    out(line);
    if (!mpuOk) mpuOk = mpuInit();          // retry if not found at startup
    if (!mpuOk) out(F("MPU: NOT FOUND"));   // its own line on the phone
    if (mpuOk) {
      float ax, ay, az;
      if (mpuReadAccel(ax, ay, az)) {
        out(String(F("ACC ")) + String(ax, 2) + F(" ") + String(ay, 2) + F(" ") + String(az, 2));
      } else {
        out(F("MPU read failed"));
      }
    }
  }
}