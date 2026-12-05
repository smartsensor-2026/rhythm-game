#include <Arduino_RouterBridge.h>
#include <Arduino_LED_Matrix.h>

ArduinoLEDMatrix matrix;

const int SHOCK_PIN = 2;
const unsigned long DEBOUNCE_MS = 35;
unsigned long lastHitTime = 0;

uint8_t frame[8][13] = {0};

struct Glyph {
  char ch;
  uint8_t rows[7];
};

const Glyph FONT[] = {
  {'A', {0b01110, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001}},
  {'C', {0b01110, 0b10001, 0b10000, 0b10000, 0b10000, 0b10001, 0b01110}},
  {'D', {0b11110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b11110}},
  {'E', {0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b11111}},
  {'F', {0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b10000}},
  {'G', {0b01110, 0b10001, 0b10000, 0b10111, 0b10001, 0b10001, 0b01111}},
  {'H', {0b10001, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001}},
  {'J', {0b00111, 0b00010, 0b00010, 0b00010, 0b0010, 0b0010, 0b01100}},
  {'K', {0b10001, 0b10010, 0b10100, 0b11000, 0b10100, 0b10010, 0b10001}},
  {'L', {0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b11111}},
  {'M', {0b10001, 0b11011, 0b10101, 0b10101, 0b10001, 0b10001, 0b10001}},
  {'N', {0b10001, 0b11001, 0b10101, 0b10011, 0b10001, 0b10001, 0b10001}},
  {'O', {0b01110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110}},
  {'P', {0b11110, 0b10001, 0b10001, 0b11110, 0b10000, 0b10000, 0b10000}},
  {'Q', {0b01110, 0b10001, 0b10001, 0b10001, 0b10101, 0b10010, 0b01101}},
  {'R', {0b11110, 0b10001, 0b10001, 0b11110, 0b10100, 0b10010, 0b10001}},
  {'T', {0b11111, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100}},
  {'U', {0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110}},
  {'V', {0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01010, 0b00100}},
  {'W', {0b10001, 0b10001, 0b10001, 0b10101, 0b10101, 0b11011, 0b10001}},
  {'X', {0b10001, 0b10001, 0b01010, 0b00100, 0b01010, 0b10001, 0b10001}},
  {'Y', {0b10001, 0b10001, 0b01010, 0b00100, 0b00100, 0b00100, 0b00100}},
  {'Z', {0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b10000, 0b11111}},
  {'2', {0b01110, 0b10001, 0b00001, 0b00110, 0b01000, 0b10000, 0b11111}},
  {'3', {0b11110, 0b00001, 0b00001, 0b01110, 0b00001, 0b00001, 0b11110}},
  {'4', {0b00010, 0b00110, 0b01010, 0b10010, 0b11111, 0b00010, 0b00010}},
  {'6', {0b01110, 0b10000, 0b10000, 0b11110, 0b10001, 0b10001, 0b01110}},
  {'7', {0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b01000, 0b01000}},
  {'9', {0b01110, 0b10001, 0b10001, 0b01111, 0b00001, 0b00001, 0b01110}},
  {'-', {0b00000, 0b00000, 0b00000, 0b11111, 0b00000, 0b00000, 0b00000}},
};

const uint8_t* getGlyph(char c) {
  for (size_t i = 0; i < sizeof(FONT) / sizeof(FONT[0]); i++) {
    if (FONT[i].ch == c) return FONT[i].rows;
  }
  return nullptr;
}

void drawTwoChars(char c1, char c2) {
  memset(frame, 0, sizeof(frame));
  const uint8_t* g1 = getGlyph(c1);
  const uint8_t* g2 = getGlyph(c2);

  for (int r = 0; r < 7; r++) {
    for (int col = 0; col < 5; col++) {
      if (g1 && (g1[r] & (1 << (4 - col)))) frame[r + 1][1 + col] = 1;
      if (g2 && (g2[r] & (1 << (4 - col)))) frame[r + 1][7 + col] = 1;
    }
  }
  matrix.renderBitmap(frame, 8, 13);
}

// Python Bridge에서 호출하는 함수
void show_room_code(String code) {
  if (code.length() >= 2) {
    drawTwoChars(code.charAt(0), code.charAt(1));
  }
}

void on_web_cmd(String cmd) {
  // 웹에서 내려온 제어 명령 처리 (필요 시 확장)
}

void setup() {
  pinMode(SHOCK_PIN, INPUT);
  matrix.begin();
  drawTwoChars('-', '-');

  Bridge.begin();
  Bridge.provide("show_room_code", show_room_code);
  Bridge.provide("on_web_cmd", on_web_cmd);
}

void loop() {
  Bridge.update();

  if (digitalRead(SHOCK_PIN) == HIGH) {
    unsigned long now = millis();
    if (now - lastHitTime > DEBOUNCE_MS) {
      lastHitTime = now;
      Bridge.call("on_hit");
    }
  }
}