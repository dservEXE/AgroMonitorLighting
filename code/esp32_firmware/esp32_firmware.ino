// Прошивка ESP32: управление подсветкой Effilux EFFI-RING от Raspberry Pi (agrolight).
// Интерфейс: USB-Serial 115200 бод. Команды:
//   U<4 цифры>\r\n — целевой уровень: U0000 … U1000 (u = значение/1000, 0…1);
//                 ответ: OK u=NNNN (подтверждение ПРИЁМА команды и начала перехода).
//   S\r\n        — запрос состояния; ответ: STATE u=NNNN.
//
// Аппаратно (схема согласования — рисунок 2.3 отчёта):
//   GPIO16 (LEDC, ШИМ 20 кГц) -> драйвер затвора -> P-MOSFET в линии +24 В светильника;
//   коэффициент заполнения = u (плавное регулирование яркости ШИМ питания);
//   GPIO17 -> ключ уровня 3,3 В -> 24 В -> вход TRIG светильника (дискретный вход:
//   0–3 В выкл, 3–5 В нестабильно, 10–24 В включено; TRIG = ВКЛ при u > 0).
//   Примечание: совместимость ШИМ питания с драйвером светильника — пункт проверки
//   с производителем EFFI-RING.
//
// Безопасность: при отсутствии команд > 2000 мс — плавный сход к нулю за 3 с
// (полином пятой степени), затем TRIG выключается.

#include <Arduino.h>

const int PWM_PIN = 16;      // ШИМ линии +24 В (P-MOSFET)
const int EN_PIN  = 17;      // TRIG светильника (через ключ уровня)
const uint32_t PWM_FREQ = 20000;
const uint32_t PWM_RES  = 12;          // 0..4095
const float RAMP_S     = 3.0;          // длительность плавного перехода, с
const uint32_t LOOP_MS = 10;
const uint32_t WATCHDOG_MS = 2000;

float u_current = 0.0;      // текущий уровень 0..1 (выходной, после рампы)
float u_target  = 0.0;
uint32_t ramp_start_ms = 0;
float ramp_from = 0.0;
uint32_t last_cmd_ms = 0;
bool ramping = false;

static float smoothstep5(float x) {
  return 10*x*x*x - 15*x*x*x*x + 6*x*x*x*x*x;   // полином пятой степени
}

void apply_u(float u) {
  // Плавное регулирование — ШИМ линии питания: коэффициент заполнения = u.
  uint32_t duty = (uint32_t)(u * ((1<<PWM_RES) - 1));
  ledcWrite(PWM_PIN, duty);
  // Дискретный вход TRIG: включён, когда u > 0.
  digitalWrite(EN_PIN, u > 0.01 ? HIGH : LOW);
}

void set_target(float u) {
  u = constrain(u, 0.0f, 1.0f);
  ramp_from = u_current;
  u_target = u;
  ramp_start_ms = millis();
  ramping = true;
  last_cmd_ms = millis();
}

void tick_ramp() {
  if (!ramping) return;
  float t = (float)(millis() - ramp_start_ms) / 1000.0f;
  float x = t / RAMP_S;
  if (x >= 1.0f) {
    u_current = u_target;
    ramping = false;
  } else {
    u_current = ramp_from + (u_target - ramp_from) * smoothstep5(x);
  }
  apply_u(u_current);
}

void parse_line(const String &line) {
  if (line.length() == 0) return;
  char c0 = line[0];
  if (c0 == 'U' || c0 == 'u') {
    long v = line.substring(1).toInt();
    set_target((float)v / 1000.0f);
    Serial.printf("OK u=%04ld\r\n", (long)round(u_target * 1000));
  } else if (c0 == 'S' || c0 == 's') {
    Serial.printf("STATE u=%04ld\r\n", (long)round(u_current * 1000));
  }
}

void setup() {
  Serial.begin(115200);
  ledcSetup(0, PWM_FREQ, PWM_RES);
  ledcAttachPin(PWM_PIN, 0);
  pinMode(EN_PIN, OUTPUT);
  digitalWrite(EN_PIN, LOW);
  apply_u(0.0f);
  last_cmd_ms = millis();
  Serial.println("EFFILUX-DIM READY");
}

String rx_line = "";

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      parse_line(rx_line);
      rx_line = "";
    } else {
      rx_line += c;
      if (rx_line.length() > 16) rx_line = "";
    }
  }
  tick_ramp();
  // сторожевой таймер: нет команд > 2 с -> плавно гасим
  if (!ramping && millis() - last_cmd_ms > WATCHDOG_MS && u_target > 0.0f) {
    set_target(0.0f);
  }
  delay(LOOP_MS);
}