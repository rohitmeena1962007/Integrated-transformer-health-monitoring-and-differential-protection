/*
 * Transformer Health Monitoring Sensor Node (Arduino C/C++)
 * - Samples top-oil/winding temperature (A0, 16x oversampled ADC)
 * - Samples tank vibration transducer (A1, 64-sample AC-coupled RMS)
 * - Evaluates local warning/trip thresholds for hardware LEDs & trip relay
 * - Streams JSON telemetry frames over UART (115200 baud) to host pipeline
 */

#include <Arduino.h>
#include <math.h>
#include <string.h>

const int PIN_TEMP_SENSOR = A0;  // Analog temperature sensor (10 mV/degC front-end)
const int PIN_VIB_SENSOR  = A1;  // Analog accelerometer / vibration channel
const int PIN_RELAY_TRIP  = 7;   // Active-HIGH trip relay driver
const int PIN_LED_WARN    = 8;   // Amber warning indicator
const int PIN_LED_OK      = 9;   // Green nominal indicator

const float TEMP_WARN_C = 75.0f;
const float TEMP_TRIP_C = 95.0f;
const float VIB_WARN_G  = 2.5f;
const float VIB_TRIP_G  = 4.5f;

const int VIB_SAMPLES = 64;
const int VIB_DELAY_US = 500;
const unsigned long EMIT_PERIOD_MS = 1000;

unsigned long lastEmitMs = 0;

float readTemperatureC() {
    long sum = 0;
    for (int i = 0; i < 16; i++) {
        sum += analogRead(PIN_TEMP_SENSOR);
        delayMicroseconds(200);
    }
    float avgAdc = sum / 16.0f;
    float volts = (avgAdc / 1023.0f) * 5.0f;
    return volts * 100.0f;  // 10 mV per degC scaling
}

float readVibrationRmsG() {
    float buf[VIB_SAMPLES];
    float mean = 0.0f;
    for (int i = 0; i < VIB_SAMPLES; i++) {
        float v = (analogRead(PIN_VIB_SENSOR) / 1023.0f) * 5.0f;
        buf[i] = v;
        mean += v;
        delayMicroseconds(VIB_DELAY_US);
    }
    mean /= VIB_SAMPLES;

    float sqSum = 0.0f;
    for (int i = 0; i < VIB_SAMPLES; i++) {
        float diff = buf[i] - mean;
        sqSum += diff * diff;
    }
    float vRms = sqrt(sqSum / VIB_SAMPLES);
    return vRms / 0.33f;  // 0.33 V/g nominal accelerometer sensitivity
}

void setHardwareOutputs(const char* status) {
    if (strcmp(status, "TRIP") == 0) {
        digitalWrite(PIN_RELAY_TRIP, HIGH);
        digitalWrite(PIN_LED_WARN, HIGH);
        digitalWrite(PIN_LED_OK, LOW);
    } else if (strcmp(status, "WARN") == 0) {
        digitalWrite(PIN_RELAY_TRIP, LOW);
        digitalWrite(PIN_LED_WARN, HIGH);
        digitalWrite(PIN_LED_OK, LOW);
    } else {
        digitalWrite(PIN_RELAY_TRIP, LOW);
        digitalWrite(PIN_LED_WARN, LOW);
        digitalWrite(PIN_LED_OK, HIGH);
    }
}

void setup() {
    Serial.begin(115200);
    pinMode(PIN_RELAY_TRIP, OUTPUT);
    pinMode(PIN_LED_WARN, OUTPUT);
    pinMode(PIN_LED_OK, OUTPUT);
    setHardwareOutputs("OK");
}

void loop() {
    unsigned long now = millis();
    if (now - lastEmitMs >= EMIT_PERIOD_MS) {
        lastEmitMs = now;

        float tempC = readTemperatureC();
        float vibG  = readVibrationRmsG();

        const char* status = "OK";
        if (tempC >= TEMP_TRIP_C || vibG >= VIB_TRIP_G) {
            status = "TRIP";
        } else if (tempC >= TEMP_WARN_C || vibG >= VIB_WARN_G) {
            status = "WARN";
        }

        setHardwareOutputs(status);

        Serial.print("{\"ts_ms\":");
        Serial.print(now);
        Serial.print(",\"temp_c\":");
        Serial.print(tempC, 2);
        Serial.print(",\"vib_rms_g\":");
        Serial.print(vibG, 3);
        Serial.print(",\"hw_status\":\"");
        Serial.print(status);
        Serial.println("\"}");
    }
}
