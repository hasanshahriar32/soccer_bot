// Host-side C++ unit test harness for motor_control/soccer_bot_motor_driver.ino.
// Compiles the ACTUAL verbatim Arduino sketch against minimal pin/Serial/millis mocks
// using g++ -std=c++17 -Wall -Wextra -Werror (no AVR hardware execution claimed).

#include <algorithm>
#include <cassert>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <deque>
#include <fstream>
#include <iostream>
#include <string>

// ---- Minimal Arduino API Mock ----
static constexpr int OUTPUT = 1;
static constexpr int INPUT_PULLUP = 2;
static constexpr int LOW = 0;
static constexpr int HIGH = 1;

static int g_pin_mode[32] = {};
static int g_digital[32] = {};
static int g_analog[32] = {};
static unsigned long g_millis = 0UL;

template <typename T>
static inline T constrain(T x, T a, T b) {
  return (x < a) ? a : ((x > b) ? b : x);
}

static inline unsigned long millis() { return g_millis; }
static inline void pinMode(int pin, int mode) { g_pin_mode[pin] = mode; }
static inline void digitalWrite(int pin, int val) { g_digital[pin] = val; }
static inline void analogWrite(int pin, int val) { g_analog[pin] = val; }

struct MockSerial {
  std::deque<char> rx;
  std::string tx;
  void begin(unsigned long) {}
  int available() const { return static_cast<int>(rx.size()); }
  int read() {
    if (rx.empty()) return -1;
    char c = rx.front();
    rx.pop_front();
    return static_cast<unsigned char>(c);
  }
  void feed(const std::string& s) {
    for (char c : s) rx.push_back(c);
  }
  void clear_tx() { tx.clear(); }
  void print(const char* s) { tx += s; }
  void print(int v) { tx += std::to_string(v); }
  void println(const char* s) { tx += s; tx += '\n'; }
  void println(int v) { tx += std::to_string(v); tx += '\n'; }
};

static MockSerial Serial;
using byte = std::uint8_t;
// Standard Arduino IDE auto-generated forward declarations for .ino sketches:
void forward();
void backward();
void left();
void right();
void stopMotor();

// Include the ACTUAL repository Arduino sketch verbatim!
#include "../../motor_control/soccer_bot_motor_driver.ino"

static void check_wheel_pins(int exp_l, int exp_r) {
  exp_l = constrain(exp_l, -255, 255);
  exp_r = constrain(exp_r, -255, 255);
  if (exp_l > 0) {
    assert(g_digital[IN1] == LOW && g_digital[IN2] == HIGH && g_analog[ENA] == exp_l);
  } else if (exp_l < 0) {
    assert(g_digital[IN1] == HIGH && g_digital[IN2] == LOW && g_analog[ENA] == -exp_l);
  } else {
    assert(g_digital[IN1] == LOW && g_digital[IN2] == LOW && g_analog[ENA] == 0);
  }
  if (exp_r > 0) {
    assert(g_digital[IN3] == HIGH && g_digital[IN4] == LOW && g_analog[ENB] == exp_r);
  } else if (exp_r < 0) {
    assert(g_digital[IN3] == LOW && g_digital[IN4] == HIGH && g_analog[ENB] == -exp_r);
  } else {
    assert(g_digital[IN3] == LOW && g_digital[IN4] == LOW && g_analog[ENB] == 0);
  }
}

int main() {
  setup();
  check_wheel_pins(0, 0);

  // 1. Exhaustive 261,121 signed PWM frames fed byte-by-byte through loop()
  long total_frames = 0;
  long mixed_zero_verified = 0;
  char buf[32];
  for (int l = -255; l <= 255; ++l) {
    for (int r = -255; r <= 255; ++r) {
      std::snprintf(buf, sizeof(buf), "M:%d,%d\n", l, r);
      Serial.feed(buf);
      loop();
      check_wheel_pins(l, r);
      total_frames++;
      if ((l == 0) != (r == 0)) mixed_zero_verified++;
    }
  }
  assert(total_frames == 511L * 511L);
  assert(mixed_zero_verified == 1020L);

  // 2. Out-of-range saturation clamping
  const int clamp_tests[][4] = {
      {300, 260, 255, 255},
      {-300, 0, -255, 0},
      {0, -999, 0, -255},
      {120, -400, 120, -255},
      {99999, -99999, 255, -255},
  };
  int clamp_passed = 0;
  for (const auto& t : clamp_tests) {
    std::snprintf(buf, sizeof(buf), "M:%d,%d\n", t[0], t[1]);
    Serial.feed(buf);
    loop();
    check_wheel_pins(t[2], t[3]);
    clamp_passed++;
  }

  // 3. Malformed frames and buffer overflow trigger safe stop
  const char* bad_frames[] = {
      "M:bad\n",
      "M:100\n",
      "M:12abc,50\n",
      "M:,50\n",
      "M:50,\n",
      "M:1,2,3\n",
      "M;10,10\n",
      "M:123456789012345678901234567890\n",
  };
  int bad_passed = 0;
  for (const char* bf : bad_frames) {
    Serial.feed("M:180,180\n");
    loop();
    check_wheel_pins(180, 180);
    Serial.feed(bf);
    loop();
    check_wheel_pins(0, 0);
    bad_passed++;
  }

  // 4. Backward-compatible single-char F/B/L/R/S and speed presets '1'-'5'
  const int preset_pwm[] = {100, 135, 175, 215, 255};
  int legacy_passed = 0;
  for (int i = 0; i < 5; ++i) {
    Serial.feed(std::string(1, static_cast<char>('1' + i)));
    Serial.feed("F"); loop(); check_wheel_pins(preset_pwm[i], preset_pwm[i]);
    Serial.feed("B"); loop(); check_wheel_pins(-preset_pwm[i], -preset_pwm[i]);
    Serial.feed("L"); loop(); check_wheel_pins(-preset_pwm[i], preset_pwm[i]);
    Serial.feed("R"); loop(); check_wheel_pins(preset_pwm[i], -preset_pwm[i]);
    Serial.feed("S"); loop(); check_wheel_pins(0, 0);
    legacy_passed += 5;
  }

  // 5. Command-age watchdog expiry boundary test (749 ms / 750 ms / 751 ms)
  g_millis = 1000UL;
  Serial.feed("M:150,200\n");
  loop();
  check_wheel_pins(150, 200);

  g_millis = 1749UL;
  loop();
  check_wheel_pins(150, 200);

  g_millis = 1750UL;
  loop();
  check_wheel_pins(150, 200);

  Serial.clear_tx();
  g_millis = 1751UL;
  loop();
  check_wheel_pins(0, 0);
  assert(Serial.tx.find("WATCHDOG: Stop") != std::string::npos);

  // Save JSON report
  std::ofstream out("manuscript/data/hazbot_firmware_host_test.json");
  out << "{\n"
      << "  \"analysis\": \"Host-side C++ unit test compiling verbatim soccer_bot_motor_driver.ino\",\n"
      << "  \"compiler\": \"g++ -std=c++17 -Wall -Wextra -Werror\",\n"
      << "  \"date\": \"2026-12-29\",\n"
      << "  \"pwm_frames_verified\": " << total_frames << ",\n"
      << "  \"mixed_zero_frames_verified\": " << mixed_zero_verified << ",\n"
      << "  \"clamping_tests_passed\": " << clamp_passed << ",\n"
      << "  \"malformed_and_overflow_safe_stops\": " << bad_passed << ",\n"
      << "  \"legacy_command_preset_checks\": " << legacy_passed << ",\n"
      << "  \"watchdog_active_at_ms\": 750,\n"
      << "  \"watchdog_stopped_at_ms\": 751,\n"
      << "  \"passed\": true,\n"
      << "  \"scope\": \"Software-mocked Arduino API execution only; AVR target compilation (avr-gcc/arduino-cli) and loaded physical RPM tracking remain pending hardware work.\"\n"
      << "}\n";

  std::cout << "PASS: frames=" << total_frames
            << " mixed_zero=" << mixed_zero_verified
            << " clamp=" << clamp_passed
            << " malformed_overflow=" << bad_passed
            << " legacy=" << legacy_passed
            << " watchdog=750->751ms\n";
  return 0;
}
