// Smart Water Station S2: breadboard / Wokwi bench test, rev A0 (2026-11-10)
// Pin map follows icd-addendum.md. Low voltage only: the relay module stands in
// for Q1 + the off-board 12 V pilot relay K1. Never wire mains to this breadboard.
//
// Serial commands (115200 baud): "on" forces the pump on, "off" forces it off,
// "auto" returns to float-switch control.

#include <Wire.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <RTClib.h>

const int PIN_VBAT = 1;    // ADC1_CH0, board divider x7.67 (pot stands in)
const int PIN_TRIG = 2;    // ultrasonic trigger
const int PIN_ECHO = 3;    // ultrasonic echo (divide 5 V echo to 3.3 V on a real breadboard)
const int PIN_CT = 4;      // ADC1_CH3, SCT013-030 around 1.65 V bias (pot stands in)
const int PIN_SENS_EN = 5; // switched sensor rails (LED stands in)
const int PIN_FS_FULL = 6; // tank-full float switch, closed = LOW
const int PIN_FS_LOW = 7;  // source-low float switch, closed = LOW
const int PIN_SDA = 8, PIN_SCL = 9;
const int PIN_DS18B20 = 10;
const int PIN_PUMP = 11;   // PUMP_CTRL (relay module stands in for Q1 + K1)
const int PIN_FLOW = 12;   // YF-S201 pulses (push button stands in)
const int PIN_LED_G = 13, PIN_LED_R = 14;
const int PIN_RTC_SQW = 17;
const int PIN_BUZZER = 18;
const int PIN_WDT = 21;    // WDT_KICK (LED stands in for the TPS3431)

OneWire oneWire(PIN_DS18B20);
DallasTemperature tempSensor(&oneWire);
RTC_DS1307 rtc;            // Wokwi has a DS1307; the DS3231 answers at the same 0x68 address

volatile uint32_t flowPulses = 0;
void IRAM_ATTR onFlowPulse() { flowPulses++; }

enum Mode { AUTO, FORCE_ON, FORCE_OFF } mode = AUTO;
bool pumpOn = false;

float readVolts(int pin) { return analogReadMilliVolts(pin) / 1000.0f; }

float readCtAmps() {
  // RMS of the deviation from the 1.65 V bias over 200 ms (ten 50 Hz cycles).
  double sumSq = 0; int n = 0;
  uint32_t t0 = millis();
  while (millis() - t0 < 200) { float v = readVolts(PIN_CT) - 1.65f; sumSq += v * v; n++; }
  return 30.0f * sqrt(sumSq / n);    // SCT013-030: 1 V RMS per 30 A
}

float readDistanceCm() {
  digitalWrite(PIN_TRIG, LOW); delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH); delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  unsigned long us = pulseIn(PIN_ECHO, HIGH, 30000);
  return us ? us / 58.0f : -1;
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_TRIG, OUTPUT); pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_SENS_EN, OUTPUT); pinMode(PIN_PUMP, OUTPUT); pinMode(PIN_WDT, OUTPUT);
  pinMode(PIN_LED_G, OUTPUT); pinMode(PIN_LED_R, OUTPUT); pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_FS_FULL, INPUT_PULLUP); pinMode(PIN_FS_LOW, INPUT_PULLUP);
  pinMode(PIN_FLOW, INPUT_PULLUP); pinMode(PIN_RTC_SQW, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(PIN_FLOW), onFlowPulse, FALLING);
  analogSetAttenuation(ADC_11db);
  digitalWrite(PIN_SENS_EN, HIGH);   // rails on for the whole bench test
  Wire.begin(PIN_SDA, PIN_SCL);
  if (!rtc.begin()) Serial.println("RTC not found on I2C");
  else if (!rtc.isrunning()) rtc.adjust(DateTime(F(__DATE__), F(__TIME__)));
  tempSensor.begin();
  Serial.println("S2 bench test ready. Commands: on, off, auto");
}

void loop() {
  static uint32_t lastReport = 0, lastKick = 0, lastPulses = 0;

  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n'); cmd.trim();
    if (cmd == "on") mode = FORCE_ON; else if (cmd == "off") mode = FORCE_OFF; else if (cmd == "auto") mode = AUTO;
  }

  bool tankFull = digitalRead(PIN_FS_FULL) == LOW;
  bool sourceLow = digitalRead(PIN_FS_LOW) == LOW;
  bool want = (mode == FORCE_ON) || (mode == AUTO && !tankFull && !sourceLow);
  if (sourceLow) want = false;       // dry-run protection overrides a forced start
  pumpOn = want;
  digitalWrite(PIN_PUMP, pumpOn);

  // Kick the watchdog only while the pump runs, as on the board.
  if (pumpOn && millis() - lastKick > 500) { digitalWrite(PIN_WDT, !digitalRead(PIN_WDT)); lastKick = millis(); }
  if (!pumpOn) digitalWrite(PIN_WDT, LOW);

  bool fault = sourceLow && (mode == FORCE_ON);
  digitalWrite(PIN_LED_R, fault);
  digitalWrite(PIN_BUZZER, fault && (millis() / 250) % 2);

  if (millis() - lastReport >= 2000) {
    uint32_t pulses = flowPulses;
    float hz = (pulses - lastPulses) / 2.0f;
    lastPulses = pulses;
    tempSensor.requestTemperatures();
    DateTime now = rtc.now();
    Serial.printf("%02d:%02d:%02d pump=%s mode=%d full=%d low=%d level=%.1fcm flow=%.2fL/min CT=%.1fA vbat=%.2fV T=%.1fC\n",
      now.hour(), now.minute(), now.second(), pumpOn ? "ON" : "off", mode, tankFull, sourceLow,
      readDistanceCm(), hz / 7.5f, readCtAmps(), readVolts(PIN_VBAT) * 7.67f, tempSensor.getTempCByIndex(0));
    digitalWrite(PIN_LED_G, !digitalRead(PIN_LED_G));   // heartbeat
    lastReport = millis();
  }
}
