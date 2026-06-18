/*
 * Square Wave Frequency Reader
 * Hardware : Arduino Mega 2560
 * Signal   : 0–2V square wave on pin A0
 * Output   : Serial (115200 baud) CSV → "voltage,frequency"
 *
 * Max measurable frequency ≈ 1–2 kHz (analogRead limit ~100 µs/sample).
 * For higher frequencies use a digital interrupt pin instead.
 */

#define ANALOG_PIN      A0
#define THRESHOLD_ADC   204    // ~1V midpoint for 0-2V signal (2V → ADC 409 on 5V ref)
#define SEND_INTERVAL   50     // ms between serial transmissions (20 Hz update)
#define NUM_PERIODS     10     // average this many periods for stable reading
#define FREQ_TIMEOUT_MS 2000   // zero-out freq if no edge detected for this long

static unsigned long periodBuf[NUM_PERIODS];
static int  periodHead   = 0;
static int  periodsFilled = 0;
static unsigned long lastRiseMicros = 0;
static unsigned long lastRiseMillis = 0;
static bool prevHigh = false;

static unsigned long lastSendMs = 0;

void setup() {
  Serial.begin(115200);
  analogReference(DEFAULT);  // 5V reference
  Serial.println("READY");
}

void loop() {
  int raw = analogRead(ANALOG_PIN);
  bool isHigh = (raw > THRESHOLD_ADC);

  // --- Rising edge detection ---
  if (isHigh && !prevHigh) {
    unsigned long nowUs = micros();
    unsigned long nowMs = millis();

    if (lastRiseMicros > 0) {
      unsigned long period = nowUs - lastRiseMicros;
      // Accept periods in range 100 µs – 2 s  (0.5 Hz – 10 kHz)
      if (period >= 100UL && period <= 2000000UL) {
        periodBuf[periodHead] = period;
        periodHead = (periodHead + 1) % NUM_PERIODS;
        if (periodsFilled < NUM_PERIODS) periodsFilled++;
      }
    }
    lastRiseMicros = nowUs;
    lastRiseMillis = nowMs;
  }
  prevHigh = isHigh;

  // --- Periodic serial output ---
  unsigned long nowMs = millis();
  if (nowMs - lastSendMs >= SEND_INTERVAL) {
    float freq = 0.0f;

    // Timeout: no edge for FREQ_TIMEOUT_MS → signal gone
    if (lastRiseMillis > 0 && (nowMs - lastRiseMillis) > FREQ_TIMEOUT_MS) {
      periodsFilled = 0;
      periodHead    = 0;
      lastRiseMicros = 0;
    }

    if (periodsFilled > 0) {
      unsigned long sum = 0;
      for (int i = 0; i < periodsFilled; i++) sum += periodBuf[i];
      float avgPeriodUs = (float)sum / periodsFilled;
      freq = 1000000.0f / avgPeriodUs;
    }

    float voltage = analogRead(ANALOG_PIN) * (5.0f / 1023.0f);

    // Format: voltage,frequency  (easy to parse in Python)
    Serial.print(voltage, 3);
    Serial.print(",");
    Serial.println(freq, 2);

    lastSendMs = nowMs;
  }
}
