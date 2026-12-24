// Прошивка ESP32: управление подсветкой Effilux EFFI-RING от Raspberry Pi (agrolight).
// Интерфейс: USB-Serial 115200. Команды:
//   U<0..1000>\r\n — целевой уровень (u*1000); ответ: OK u=<0..1000>
//   S\r\n        — запрос состояния; ответ: STATE u=<0..1000>
// Аппаратно: GPIO16 (LEDC, ~20 кГц) -> RC-фильтр -> NPN (2N2222) с коллектором
// на входе TRIG EFFI-RING (подтяжка к +24 В через 10 кОм) и эмиттером на общий провод.
// Напряжение на TRIG = 24В * (1 - duty). GPIO17 — ключ P-MOSFET линии +24 В (опция).
// Безопасность: при отсутствии команд > 2000 мс — плавный сход к 0 (квинтика) за 2 с.

#include <Arduino.h>

const int PWM_PIN = 16;
const int PWR_PIN = 17;
const uint32_t PWM_FREQ = 20000;
const uint32_t PWM_RES  = 12;          // 0..4095
const float RAMP_S     = 2.0;          // длительность плавного перехода, с
const uint32_t LOOP_MS = 10;
const uint32_t WATCHDOG_MS = 2000;

float u_current = 0.0;      // текущий уровень 0..1 (выходной, после рампы)
float u_target  = 0.0;
uint32_t ramp_start_ms = 0;
float ramp_from = 0.0;
uint32_t last_cmd_ms = 0;
bool ramping = false;

static float smoothstep5(float x) {
  return 10*x*x*x - 15*x*x*x*x + 6*x*x*x*x*x;
}

void apply_u(float u) {
  // На TRIG нужно НАПРЯЖЕНИЕ: 0-3 В = выкл, 5-24 В = 100%. Коллекторный ключ
  // инвертирует: u=1 -> duty=0 -> TRIG=24 В; u=0 -> duty=1 -> TRIG=0 В.
  uint32_t duty = (uint32_t)((1.0f - u) * ((1<<PWM_RES) - 1));
  ledcWrite(PWM_PIN, duty);
  digitalWrite(PWR_PIN, u > 0.01 ? HIGH : LOW);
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
    Serial.printf("OK u=%d\r\n", (int)round(u_target * 1000));
  } else if (c0 == 'S' || c0 == 's') {
    Serial.printf("STATE u=%d\r\n", (int)round(u_current * 1000));
  }
}

void setup() {
  Serial.begin(115200);
  ledcSetup(0, PWM_FREQ, PWM_RES);
  ledcAttachPin(PWM_PIN, 0);
  pinMode(PWR_PIN, OUTPUT);
  digitalWrite(PWR_PIN, LOW);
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
