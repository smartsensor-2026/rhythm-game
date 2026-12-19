#include <Arduino_RouterBridge.h>
#include <Arduino_LED_Matrix.h>

ArduinoLEDMatrix matrix;

const int SHOCK_PIN = 2;
const int JUMP_PIN = 3;
const int ENCODER_CLK_PIN = 4;
const int ENCODER_DT_PIN = 5;
const int JOYSTICK_X_PIN = A0;
const int POWER_POT_PIN = A2;
const unsigned long SHOCK_COOLDOWN_MS = 300;
const unsigned long JUMP_DEBOUNCE_MS = 35;
const unsigned long ENCODER_DEBOUNCE_MS = 5;
const unsigned long SENSOR_SAMPLE_INTERVAL_MS = 50;
unsigned long lastHitTime = 0;
unsigned long lastJumpTime = 0;
unsigned long lastEncoderStepTime = 0;
unsigned long lastSensorSampleTime = 0;
int previousShockState = LOW;
int previousJumpState = HIGH;
int previousEncoderClkState = HIGH;
bool hasHit = false;
bool hasEncoderStep = false;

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
  pinMode(JUMP_PIN, INPUT_PULLUP);
  pinMode(ENCODER_CLK_PIN, INPUT_PULLUP);
  pinMode(ENCODER_DT_PIN, INPUT_PULLUP);
  previousShockState = digitalRead(SHOCK_PIN);
  previousJumpState = digitalRead(JUMP_PIN);
  previousEncoderClkState = digitalRead(ENCODER_CLK_PIN);
  lastHitTime = millis();
  lastJumpTime = lastHitTime;
  matrix.begin();
  drawTwoChars('-', '-');

  Bridge.begin();
  Bridge.provide("show_room_code", show_room_code);
  Bridge.provide("on_web_cmd", on_web_cmd);
}

void loop() {
  Bridge.update();

  unsigned long now = millis();
  int shockState = digitalRead(SHOCK_PIN);
  if (
    shockState == HIGH &&
    previousShockState == LOW &&
    (!hasHit || now - lastHitTime >= SHOCK_COOLDOWN_MS)
  ) {
    hasHit = true;
    lastHitTime = now;
    Bridge.call("on_hit");
  }
  previousShockState = shockState;

  int encoderClkState = digitalRead(ENCODER_CLK_PIN);
  if (
    previousEncoderClkState == HIGH &&
    encoderClkState == LOW &&
    (!hasEncoderStep || now - lastEncoderStepTime >= ENCODER_DEBOUNCE_MS)
  ) {
    hasEncoderStep = true;
    lastEncoderStepTime = now;
    int direction = digitalRead(ENCODER_DT_PIN) == HIGH ? 1 : -1;
    Bridge.call("on_encoder", direction);
  }
  previousEncoderClkState = encoderClkState;

  int jumpState = digitalRead(JUMP_PIN);
  if (
    jumpState == LOW &&
    previousJumpState == HIGH &&
    now - lastJumpTime >= JUMP_DEBOUNCE_MS
  ) {
    lastJumpTime = now;
    Bridge.call("on_jump");
  }
  previousJumpState = jumpState;

  if (now - lastSensorSampleTime >= SENSOR_SAMPLE_INTERVAL_MS) {
    lastSensorSampleTime = now;
    String sample = "{\"x\":";
    sample += analogRead(JOYSTICK_X_PIN);
    sample += ",\"y\":512";
    sample += ",\"power\":";
    sample += analogRead(POWER_POT_PIN);
    sample += "}";
    Bridge.call("on_analog_input", sample);
  }
}