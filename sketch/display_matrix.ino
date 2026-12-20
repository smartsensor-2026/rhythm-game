// 8x13 LED 매트릭스 디스플레이 모듈
// - 로비/대기: 방 코드 2글자(5x7 폰트), OK, P2, --
// - 게임 중: 상단 파워 바(row 0), 가운데 내 HP 3자리(3x5 폰트, rows 2~6), 하단 아이템/방패/증강 점(row 7)
// - 게임 종료: WI(승리), LO(패배), DR(무승부)

uint8_t frame[8][13] = {0};

struct Glyph5x7 {
  char ch;
  uint8_t rows[7];
};

const Glyph5x7 FONT_5X7[] = {
  {'A', {0b01110, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001}},
  {'C', {0b01110, 0b10001, 0b10000, 0b10000, 0b10000, 0b10001, 0b01110}},
  {'D', {0b11110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b11110}},
  {'E', {0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b11111}},
  {'F', {0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b10000}},
  {'G', {0b01110, 0b10001, 0b10000, 0b10111, 0b10001, 0b10001, 0b01111}},
  {'H', {0b10001, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001}},
  {'I', {0b11111, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b11111}},
  {'J', {0b00111, 0b00010, 0b00010, 0b00010, 0b00010, 0b00010, 0b01100}},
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
  {'0', {0b01110, 0b10001, 0b10011, 0b10101, 0b11001, 0b10001, 0b01110}},
  {'1', {0b00100, 0b01100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110}},
  {'2', {0b01110, 0b10001, 0b00001, 0b00110, 0b01000, 0b10000, 0b11111}},
  {'3', {0b11110, 0b00001, 0b00001, 0b01110, 0b00001, 0b00001, 0b11110}},
  {'4', {0b00010, 0b00110, 0b01010, 0b10010, 0b11111, 0b00010, 0b00010}},
  {'5', {0b11111, 0b10000, 0b10000, 0b11110, 0b00001, 0b00001, 0b11110}},
  {'6', {0b01110, 0b10000, 0b10000, 0b11110, 0b10001, 0b10001, 0b01110}},
  {'7', {0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b01000, 0b01000}},
  {'8', {0b01110, 0b10001, 0b10001, 0b01110, 0b10001, 0b10001, 0b01110}},
  {'9', {0b01110, 0b10001, 0b10001, 0b01111, 0b00001, 0b00001, 0b01110}},
  {'-', {0b00000, 0b00000, 0b00000, 0b11111, 0b00000, 0b00000, 0b00000}},
};

// 3x5 숫자 폰트 (13칸 가로폭에 3자리 1+3+1+3+1+3+1=13 으로 표시)
const uint8_t DIGITS_3X5[10][5] = {
  {0b111, 0b101, 0b101, 0b101, 0b111}, // 0
  {0b010, 0b110, 0b010, 0b010, 0b111}, // 1
  {0b111, 0b001, 0b111, 0b100, 0b111}, // 2
  {0b111, 0b001, 0b111, 0b001, 0b111}, // 3
  {0b101, 0b101, 0b111, 0b001, 0b001}, // 4
  {0b111, 0b100, 0b111, 0b001, 0b111}, // 5
  {0b111, 0b100, 0b111, 0b101, 0b111}, // 6
  {0b111, 0b001, 0b001, 0b010, 0b010}, // 7
  {0b111, 0b101, 0b111, 0b101, 0b111}, // 8
  {0b111, 0b101, 0b111, 0b001, 0b111}, // 9
};

const uint8_t* getGlyph5x7(char c) {
  for (size_t i = 0; i < sizeof(FONT_5X7) / sizeof(FONT_5X7[0]); i++) {
    if (FONT_5X7[i].ch == c) return FONT_5X7[i].rows;
  }
  return nullptr;
}

void drawTwoChars(char c1, char c2) {
  memset(frame, 0, sizeof(frame));
  const uint8_t* g1 = getGlyph5x7(c1);
  const uint8_t* g2 = getGlyph5x7(c2);

  for (int r = 0; r < 7; r++) {
    for (int col = 0; col < 5; col++) {
      if (g1 && (g1[r] & (1 << (4 - col)))) frame[r + 1][1 + col] = 1;
      if (g2 && (g2[r] & (1 << (4 - col)))) frame[r + 1][7 + col] = 1;
    }
  }
  matrix.renderBitmap(frame, 8, 13);
}

void drawDigit3x5(int digit, int startCol, int startRow) {
  if (digit < 0 || digit > 9) return;
  for (int r = 0; r < 5; r++) {
    for (int col = 0; col < 3; col++) {
      if (DIGITS_3X5[digit][r] & (1 << (2 - col))) {
        frame[startRow + r][startCol + col] = 1;
      }
    }
  }
}

// 게임 중 HUD 그리기
// hp: 0~100, power: 0~100, items: 0~2, shield: 0|1, boost: 0|1, myTurn: 0|1
void drawGameHud(int hp, int power, int items, int shield, int boost, int myTurn) {
  memset(frame, 0, sizeof(frame));

  // Row 0: 파워 바 (0~100 -> 0~13 LED)
  int clampedPower = constrain(power, 0, 100);
  int powerLeds = (clampedPower * 13 + 50) / 100;
  for (int col = 0; col < powerLeds; col++) {
    frame[0][col] = 1;
  }

  // Rows 2~6: 내 HP 3자리 숫자 (3x5 폰트)
  int clampedHp = constrain(hp, 0, 100);
  int hundreds = clampedHp / 100;
  int tens = (clampedHp / 10) % 10;
  int ones = clampedHp % 10;

  if (hundreds > 0) {
    drawDigit3x5(hundreds, 1, 2);
    drawDigit3x5(tens, 5, 2);
    drawDigit3x5(ones, 9, 2);
  } else if (tens > 0) {
    drawDigit3x5(tens, 3, 2);
    drawDigit3x5(ones, 7, 2);
  } else {
    drawDigit3x5(ones, 5, 2);
  }

  // Row 7: 상태 바
  // - 왼쪽 (col 1, 3): 보유 아이템 개수 점 (0~2개)
  if (items >= 1) frame[7][1] = 1;
  if (items >= 2) frame[7][3] = 1;
  // - 가운데 (col 6): 내 턴 표시 점
  if (myTurn) frame[7][6] = 1;
  // - 오른쪽 (col 9=방패, col 11=증강)
  if (shield) frame[7][9] = 1;
  if (boost) frame[7][11] = 1;

  matrix.renderBitmap(frame, 8, 13);
}

void initDisplay() {
  matrix.begin();
  drawTwoChars('-', '-');
}

// Python Bridge에서 호출: 로비 방 코드 2글자 표시
void show_room_code(String code) {
  if (code.length() >= 2) {
    drawTwoChars(code.charAt(0), code.charAt(1));
  }
}

// Python Bridge에서 호출: 게임 중 HUD 표시
// 포맷:
//   "WI" / "LO" / "DR" (승리/패배/무승부 2글자)
//   "hp,power,items,shield,boost,myTurn" (예: "80,100,2,1,0,1")
void show_game_hud(String payload) {
  if (payload.length() == 2) {
    drawTwoChars(payload.charAt(0), payload.charAt(1));
    return;
  }

  int values[6] = {0, 0, 0, 0, 0, 0};
  int field = 0;
  int start = 0;
  for (int i = 0; i <= (int)payload.length() && field < 6; i++) {
    if (i == (int)payload.length() || payload.charAt(i) == ',') {
      values[field++] = payload.substring(start, i).toInt();
      start = i + 1;
    }
  }
  if (field < 6) return;

  drawGameHud(values[0], values[1], values[2], values[3], values[4], values[5]);
}
