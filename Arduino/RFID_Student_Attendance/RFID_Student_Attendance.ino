#include <SPI.h>
#include <MFRC522.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>

// Same wiring as the working V1 project.
#define SS_PIN 10
#define RST_PIN 9
#define GREEN_LED 7
#define RED_LED 4
#define BUZZER 6

MFRC522 rfid(SS_PIN, RST_PIN);
LiquidCrystal_I2C lcd(0x27, 16, 2);
const unsigned long PC_TIMEOUT = 12000;
unsigned long scanNumber = 0;

byte entered = 0, exited = 0;
char inside[86] = "";
byte pos = 0;
unsigned long lastPage = 0;

void showReady() {
  lastPage = millis();
  pos = 0;
  lcd.clear();
  lcd.print(F("Scan Your Card"));
  lcd.setCursor(0, 1);
  lcd.print(F("IN:"));
  lcd.print(entered);
  lcd.print(F(" OUT:"));
  lcd.print(exited);
  lcd.print(F(" NOW:"));
  lcd.print(entered - exited);
}

void showMessage(const char* first, const char* second) {
  lcd.clear();
  lcd.print(first);
  lcd.setCursor(0, 1);
  lcd.print(second);
}

void rotateNames() {
  if (!inside[0] || millis() - lastPage < 2500) return;
  if (!inside[pos]) { showReady(); return; }
  char who[17];
  byte n = 0;
  while (inside[pos] && inside[pos] != ',' && n < 16) who[n++] = inside[pos++];
  who[n] = 0;
  if (inside[pos] == ',') ++pos;
  showMessage("Still inside", who);
  lastPage = millis();
}

void feedback(bool green, unsigned int frequency, unsigned int duration) {
  byte pin = green ? GREEN_LED : RED_LED;
  digitalWrite(pin, HIGH);
  tone(BUZZER, frequency, duration);
  delay(1500);
  noTone(BUZZER);
  digitalWrite(pin, LOW);
}

void doubleBeep() {
  for (byte i = 0; i < 2; i++) {
    digitalWrite(GREEN_LED, HIGH);
    tone(BUZZER, 1500, 130);
    delay(180);
    digitalWrite(GREEN_LED, LOW);
    delay(150);
  }
  delay(850);
}

// Converts 4-, 7-, or 10-byte UIDs to uppercase hex, without spaces.
void readUID(char* output) {
  const char hex[] = "0123456789ABCDEF";
  byte n = rfid.uid.size;
  for (byte i = 0; i < n; i++) {
    byte b = rfid.uid.uidByte[i];
    output[2 * i] = hex[b >> 4];
    output[2 * i + 1] = hex[b & 0x0F];
  }
  output[2 * n] = '\0';
}

// Reply format: RESULT|scanNumber|status|count|name|out|inside
// Only the reply to the current scan is accepted.
bool waitForPC(unsigned long expected, char* status, byte& count, char* name) {
  char line[160];
  byte len = 0;
  bool overflow = false;
  unsigned long started = millis();
  while (millis() - started < PC_TIMEOUT) {
    while (Serial.available()) {
      char c = Serial.read();
      if (c == '\r') continue;
      if (c != '\n') {
        if (len < sizeof(line) - 1) line[len++] = c;
        else overflow = true;
        continue;
      }
      line[len] = '\0';
      len = 0;
      if (overflow) { overflow = false; continue; }
      char* kind = strtok(line, "|");
      char* seq = strtok(NULL, "|");
      char* result = strtok(NULL, "|");
      char* total = strtok(NULL, "|");
      char* who = strtok(NULL, "|");
      if (!kind || !seq || !result || !total || !who) continue;
      if (strcmp(kind, "RESULT") != 0 || strtoul(seq, NULL, 10) != expected) continue;
      char* out = strtok(NULL, "|");
      char* list = strtok(NULL, "|");
      if (!out || !list) continue;
      if (strcmp(result,"ERR") && strcmp(result,"ENROLL") && strcmp(result,"USED")) {
        entered = atoi(total);
        exited = atoi(out);
        strncpy(inside, strcmp(list,"-") ? list : "", 85);
        inside[85] = 0;
      }
      strncpy(status, result, 11);
      status[11] = '\0';
      count = (byte)atoi(total);
      strncpy(name, who, 16);
      name[16] = '\0';
      return true;
    }
  }
  return false;
}

void setup() {
  Serial.begin(9600);
  SPI.begin();
  rfid.PCD_Init();
  delay(50);
  rfid.PCD_SetAntennaGain(rfid.RxGain_max);
  rfid.PCD_DumpVersionToSerial();

  pinMode(GREEN_LED, OUTPUT);
  pinMode(RED_LED, OUTPUT);
  pinMode(BUZZER, OUTPUT);
  digitalWrite(GREEN_LED, LOW);
  digitalWrite(RED_LED, LOW);
  lcd.init();
  lcd.backlight();
  lcd.print(F("RFID Attendance"));
  delay(1500);
  showReady();
  Serial.println(F("READY"));
}

void loop() {
  rotateNames();
  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial()) return;
  if (rfid.uid.size != 4 && rfid.uid.size != 7 && rfid.uid.size != 10) {
    rfid.PICC_HaltA();
    rfid.PCD_StopCrypto1();
    return;
  }

  char uid[21];
  readUID(uid);
  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();

  // Clear old replies before sending a fresh scan.
  while (Serial.available()) Serial.read();
  ++scanNumber;
  Serial.print(F("SCAN|"));
  Serial.print(scanNumber);
  Serial.print('|');
  Serial.println(uid);
  showMessage("Checking Card...", "Please Wait");

  char status[12] = "";
  char name[17] = "";
  char title[17];
  byte count = 0;
  if (!waitForPC(scanNumber, status, count, name)) {
    showMessage("Not Confirmed", "Check PC / Excel");
    feedback(false, 600, 400);
  } else if (!strcmp(status, "IN")) {
    showMessage("Checked IN", name);
    feedback(true, 1500, 200);
  } else if (!strcmp(status, "OUT")) {
    showMessage("Checked OUT", name);
    doubleBeep();
  } else if (!strcmp(status, "WAIT")) {
    showMessage("Too soon", "Wait 10s from IN");
    feedback(false, 600, 150);
  } else if (!strcmp(status, "DONE")) {
    showMessage("Already OUT", name);
    feedback(false, 600, 200);
  } else if (strcmp(status, "DENY") == 0) {
    showMessage("Access Denied", "Unknown Card");
    feedback(false, 400, 700);
  } else if (strcmp(status, "ENROLL") == 0) {
    snprintf(title, sizeof(title), "Card Linked %u/5", (unsigned int)count);
    showMessage(title, name);
    feedback(true, 1500, 200);
  } else if (strcmp(status, "USED") == 0) {
    showMessage("Already Linked", "Try Another Card");
    feedback(false, 400, 500);
  } else {
    showMessage("Not Confirmed", "Check PC / Excel");
    feedback(false, 600, 400);
  }
  showReady();
  delay(300);
}
