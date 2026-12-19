#include <Arduino_RouterBridge.h>
#include <Arduino_LED_Matrix.h>
#include <zephyr/kernel.h>

ArduinoLEDMatrix matrix;

const int FIRE_PIN = 2;  // 엔코더 SW (누르면 LOW)
const int ENCODER_CLK_PIN = 4;
const int ENCODER_DT_PIN = 5;
const int JUMP_PIN = 3;
const int JOYSTICK_X_PIN = A0;
const int JOYSTICK_Y_PIN = A1;
const unsigned long DEBOUNCE_MS = 50;
const unsigned long SENSOR_SAMPLE_INTERVAL_MS = 50;
unsigned long lastFireTime = 0;
unsigned long lastJumpTime = 0;

// 인터럽트와 타이머는 표시만 하고, 처리는 loop()에서 한다
volatile bool firePending = false;
volatile bool jumpPending = false;
volatile bool samplePending = false;
struct k_timer sampleTimer;

void onFireInterrupt() { firePending = true; }
void onJumpInterrupt() { jumpPending = true; }
void onSampleTimer(struct k_timer *timer) { samplePending = true; }

const int8_t ENCODER_TABLE[16] = {
   0,  1, -1,  0,
  -1,  0,  0,  1,
   1,  0,  0, -1,
   0, -1,  1,  0
};

volatile uint8_t lastEncoderState = 0;
volatile int8_t encoderAccum = 0;
volatile int encoderSteps = 0;

void onEncoderInterrupt() {
  uint8_t state = (digitalRead(ENCODER_CLK_PIN) << 1) | digitalRead(ENCODER_DT_PIN);
  uint8_t idx = ((lastEncoderState << 2) | state) & 0x0F;
  lastEncoderState = state;
  encoderAccum += ENCODER_TABLE[idx];

  // KY-040 등 일반 엔코더는 한 클릭당 4상태 변화 (2상태 엔코더면 4 -> 2)
  if (encoderAccum >= 4) {
    encoderAccum = 0;
    encoderSteps--;
  } else if (encoderAccum <= -4) {
    encoderAccum = 0;
    encoderSteps++;
  }
}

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
  pinMode(FIRE_PIN, INPUT_PULLUP);
  pinMode(JUMP_PIN, INPUT_PULLUP);
  pinMode(ENCODER_CLK_PIN, INPUT_PULLUP);
  pinMode(ENCODER_DT_PIN, INPUT_PULLUP);
  matrix.begin();
  drawTwoChars('-', '-');

  Bridge.begin();
  Bridge.provide("show_room_code", show_room_code);
  Bridge.provide("on_web_cmd", on_web_cmd);

  lastEncoderState = (digitalRead(ENCODER_CLK_PIN) << 1) | digitalRead(ENCODER_DT_PIN);

  attachInterrupt(digitalPinToInterrupt(FIRE_PIN), onFireInterrupt, FALLING);
  attachInterrupt(digitalPinToInterrupt(JUMP_PIN), onJumpInterrupt, FALLING);
  attachInterrupt(digitalPinToInterrupt(ENCODER_CLK_PIN), onEncoderInterrupt, CHANGE);
  attachInterrupt(digitalPinToInterrupt(ENCODER_DT_PIN), onEncoderInterrupt, CHANGE);

  k_timer_init(&sampleTimer, onSampleTimer, NULL);
  k_timer_start(&sampleTimer, K_MSEC(SENSOR_SAMPLE_INTERVAL_MS), K_MSEC(SENSOR_SAMPLE_INTERVAL_MS));
}

void loop() {
  Bridge.update();
  unsigned long now = millis();

  if (firePending) {
    firePending = false;
    if (now - lastFireTime >= DEBOUNCE_MS && digitalRead(FIRE_PIN) == LOW) {
      lastFireTime = now;
      Bridge.call("on_hit");
    }
  }

  if (jumpPending) {
    jumpPending = false;
    if (now - lastJumpTime >= DEBOUNCE_MS && digitalRead(JUMP_PIN) == LOW) {
      lastJumpTime = now;
      Bridge.call("on_jump");
    }
  }

  if (encoderSteps != 0) {
    int direction = encoderSteps > 0 ? 1 : -1;
    noInterrupts();
    encoderSteps -= direction;
    interrupts();
    Bridge.call("on_power_encoder", direction);
  }

  if (samplePending) {
    samplePending = false;
    String sample = "{\"x\":";
    sample += analogRead(JOYSTICK_X_PIN);
    sample += ",\"y\":";
    sample += analogRead(JOYSTICK_Y_PIN);
    sample += "}";
    Bridge.call("on_analog_input", sample);
  }
}
