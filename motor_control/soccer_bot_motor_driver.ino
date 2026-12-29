// ============================================================
// soccer_bot_motor_driver.ino
// Arduino UNO + L298N Dual H-Bridge Motor Driver
// Supports:
//   - Legacy single-character commands: F, B, L, R, S, presets '1'-'5'
//   - Independent signed PWM frames:    M:<left>,<right>\n  ([-255, 255])
//   - Command-age watchdog stop after WATCHDOG_TIMEOUT_MS without refresh
// Note: Encoder pins are configured as INPUT_PULLUP; closed-loop encoder
//       ISR/PID velocity feedback is not yet instrumented in this sketch.
// ============================================================

// --- Pin Definitions ---
const int ENA = 5;   // Left Motor PWM (L298N ENA)
const int ENB = 6;   // Right Motor PWM (L298N ENB)

const int IN1 = 9;   // Left Motor Dir A (L298N IN1)
const int IN2 = 10;  // Left Motor Dir B (L298N IN2)
const int IN3 = 11;  // Right Motor Dir A (L298N IN3)
const int IN4 = 12;  // Right Motor Dir B (L298N IN4)

// Encoder Pins (reserved; not yet wired to ISR/PID loop)
const int LEFT_ENC_A  = 2;
const int LEFT_ENC_B  = 3;
const int RIGHT_ENC_A = 4;
const int RIGHT_ENC_B = 7;

// Default Full Speed (0 - 255) for legacy single-letter commands
int motorSpeed = 255; // Full 100% power for maximum torque

// Command-age watchdog (stops motors if host stops refreshing commands)
const unsigned long WATCHDOG_TIMEOUT_MS = 750UL;
unsigned long lastCommandMs = 0UL;
bool motorsActive = false;

// Line buffer for M:<left>,<right>\n frames
char frameBuf[24];
byte frameIdx = 0;
bool readingFrame = false;

void setLeftWheel(int pwm) {
  pwm = constrain(pwm, -255, 255);
  if (pwm > 0) {
    digitalWrite(IN1, LOW);
    digitalWrite(IN2, HIGH);
    analogWrite(ENA, pwm);
  } else if (pwm < 0) {
    digitalWrite(IN1, HIGH);
    digitalWrite(IN2, LOW);
    analogWrite(ENA, -pwm);
  } else {
    digitalWrite(IN1, LOW);
    digitalWrite(IN2, LOW);
    analogWrite(ENA, 0);
  }
}

void setRightWheel(int pwm) {
  pwm = constrain(pwm, -255, 255);
  if (pwm > 0) {
    digitalWrite(IN3, HIGH);
    digitalWrite(IN4, LOW);
    analogWrite(ENB, pwm);
  } else if (pwm < 0) {
    digitalWrite(IN3, LOW);
    digitalWrite(IN4, HIGH);
    analogWrite(ENB, -pwm);
  } else {
    digitalWrite(IN3, LOW);
    digitalWrite(IN4, LOW);
    analogWrite(ENB, 0);
  }
}

void applyDifferentialPwm(int leftPwm, int rightPwm) {
  leftPwm = constrain(leftPwm, -255, 255);
  rightPwm = constrain(rightPwm, -255, 255);
  setLeftWheel(leftPwm);
  setRightWheel(rightPwm);
  motorsActive = (leftPwm != 0 || rightPwm != 0);
  lastCommandMs = millis();
}

bool parseStrictInt(const char* s, int* out) {
  if (s == NULL || *s == '\0') {
    return false;
  }
  long val = 0;
  bool neg = false;
  const char* p = s;
  if (*p == '-') {
    neg = true;
    p++;
  } else if (*p == '+') {
    p++;
  }
  if (*p == '\0') {
    return false;
  }
  while (*p != '\0') {
    if (*p < '0' || *p > '9') {
      return false;
    }
    val = val * 10 + (*p - '0');
    if (val > 10000L) {
      val = 10000L; // Saturate safely without integer overflow
    }
    p++;
  }
  *out = (int)(neg ? -val : val);
  return true;
}

void parseMotorFrame(char* buf) {
  // Expected format after leading 'M': ":<left>,<right>"
  if (buf[0] != ':') {
    stopMotor();
    return;
  }
  char* comma = strchr(buf + 1, ',');
  if (comma == NULL) {
    stopMotor();
    return;
  }
  *comma = '\0';
  int leftPwm = 0;
  int rightPwm = 0;
  if (!parseStrictInt(buf + 1, &leftPwm) || !parseStrictInt(comma + 1, &rightPwm)) {
    stopMotor();
    Serial.println("ERR: Malformed M frame");
    return;
  }
  applyDifferentialPwm(leftPwm, rightPwm);
  Serial.print("CMD: M ");
  Serial.print(constrain(leftPwm, -255, 255));
  Serial.print(",");
  Serial.println(constrain(rightPwm, -255, 255));
}

void setup() {
  // Motor Output Pins
  pinMode(ENA, OUTPUT);
  pinMode(ENB, OUTPUT);
  pinMode(IN1, OUTPUT);
  pinMode(IN2, OUTPUT);
  pinMode(IN3, OUTPUT);
  pinMode(IN4, OUTPUT);

  // Encoder Input Pins with Pullup
  pinMode(LEFT_ENC_A, INPUT_PULLUP);
  pinMode(LEFT_ENC_B, INPUT_PULLUP);
  pinMode(RIGHT_ENC_A, INPUT_PULLUP);
  pinMode(RIGHT_ENC_B, INPUT_PULLUP);

  stopMotor(); // Safe initial state

  Serial.begin(9600);
  Serial.println("Soccer Bot Motor Driver Configured & Ready.");
}

void loop() {
  while (Serial.available() > 0) {
    char cmd = Serial.read();

    if (readingFrame) {
      if (cmd == '\n' || cmd == '\r') {
        frameBuf[frameIdx] = '\0';
        parseMotorFrame(frameBuf);
        frameIdx = 0;
        readingFrame = false;
      } else if (frameIdx < sizeof(frameBuf) - 1) {
        frameBuf[frameIdx++] = cmd;
      } else {
        // Frame overflow: discard safely and stop
        frameIdx = 0;
        readingFrame = false;
        stopMotor();
      }
      continue;
    }

    switch (cmd) {
      case 'M':
      case 'm':
        readingFrame = true;
        frameIdx = 0;
        break;
      case 'F':
      case 'f':
        forward();
        Serial.println("CMD: Forward");
        break;
      case 'B':
      case 'b':
        backward();
        Serial.println("CMD: Backward");
        break;
      case 'L':
      case 'l':
        left();
        Serial.println("CMD: Left");
        break;
      case 'R':
      case 'r':
        right();
        Serial.println("CMD: Right");
        break;
      case 'S':
      case 's':
        stopMotor();
        Serial.println("CMD: Stop");
        break;
      case '1':
        motorSpeed = 100; // Super Slow
        break;
      case '2':
        motorSpeed = 135; // Slow
        break;
      case '3':
        motorSpeed = 175; // Medium
        break;
      case '4':
        motorSpeed = 215; // Fast
        break;
      case '5':
        motorSpeed = 255; // Full Speed
        break;
      case '\r':
      case '\n':
      case ' ':
        break;
      default:
        break;
    }
  }

  // Failsafe watchdog: stop wheels if no command refreshed within timeout
  if (motorsActive && (unsigned long)(millis() - lastCommandMs) > WATCHDOG_TIMEOUT_MS) {
    stopMotor();
    Serial.println("WATCHDOG: Stop");
  }
}

// 1. FORWARD
void forward() {
  applyDifferentialPwm(motorSpeed, motorSpeed);
}

// 2. BACKWARD
void backward() {
  applyDifferentialPwm(-motorSpeed, -motorSpeed);
}

// 3. LEFT TURN
void left() {
  applyDifferentialPwm(-motorSpeed, motorSpeed);
}

// 4. RIGHT TURN
void right() {
  applyDifferentialPwm(motorSpeed, -motorSpeed);
}

// 5. STOP
void stopMotor() {
  applyDifferentialPwm(0, 0);
}
