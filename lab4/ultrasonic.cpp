#include "ultrasonic.hpp"
#include <wiringPi.h>
#include <thread>
#include <vector>
#include <numeric>
#include <algorithm>
#include <iostream>

UltrasonicSensor::UltrasonicSensor(int trig_pin, int echo_pin)
    : m_trig_pin(trig_pin),
      m_echo_pin(echo_pin),
      m_sound_speed_mps(343.4f) // Valore a circa 20 °C
{
}

UltrasonicSensor::~UltrasonicSensor() {
    // Riporta il pin di trigger a LOW per sicurezza alla distruzione
    digitalWrite(m_trig_pin, LOW);
}

void UltrasonicSensor::set_temperature(float celsius) {
    // Formula acustica per la velocità del suono nell'aria in funzione della temperatura
    m_sound_speed_mps = 331.3f + (0.606f * celsius);
}

bool UltrasonicSensor::init() {
    // Inizializza wiringPi usando la numerazione BCM (GPIO standard)
    if (wiringPiSetupGpio() == -1) {
        std::cerr << "[UltrasonicSensor] Errore: inizializzazione wiringPi fallita!" << std::endl;
        return false;
    }

    pinMode(m_trig_pin, OUTPUT);
    pinMode(m_echo_pin, INPUT);

    // IMPORTANTE: I pin BCM da 0 a 8 sul Raspberry Pi hanno il resistore interno di pull-up attivo di default!
    // Poiché Echo è su GPIO 6, dobbiamo forzare esplicitamente il pull-down per evitare che il pin rimanga HIGH.
    pullUpDnControl(m_echo_pin, PUD_DOWN);

    // Porta il trigger a livello basso e attendi che il sensore si stabilizzi
    digitalWrite(m_trig_pin, LOW);
    delay(50); // 50 millisecondi di settling time

    return true;
}

float UltrasonicSensor::get_distance_cm() {
    // 0. Verifica preventiva: il pin Echo deve essere LOW prima di inviare un nuovo trigger.
    // Se è HIGH (es. eco precedente non completato o carica residua), attendi che scenda.
    auto pre_wait = std::chrono::steady_clock::now();
    while (digitalRead(m_echo_pin) == HIGH) {
        auto elapsed = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::steady_clock::now() - pre_wait).count();
        if (elapsed > 30000) { // 30 ms
            // Il pin Echo è bloccato su HIGH: tentativo di sblocco hardware/software
            pinMode(m_echo_pin, OUTPUT);
            digitalWrite(m_echo_pin, LOW);
            delayMicroseconds(200);
            pinMode(m_echo_pin, INPUT);
            pullUpDnControl(m_echo_pin, PUD_DOWN);
            return -4.0f; // Segnala Echo bloccato HIGH
        }
    }

    // 1. Assicura che il pin di Trigger sia LOW
    digitalWrite(m_trig_pin, LOW);
    delayMicroseconds(4);

    // 2. Invia un impulso HIGH di almeno 10 microsecondi sul pin Trig
    digitalWrite(m_trig_pin, HIGH);
    delayMicroseconds(12);
    digitalWrite(m_trig_pin, LOW);

    // 3. Attendi che il pin Echo diventi HIGH (inizio del segnale di ritorno)
    auto wait_start = std::chrono::steady_clock::now();
    while (digitalRead(m_echo_pin) == LOW) {
        auto elapsed = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::steady_clock::now() - wait_start).count();
        if (elapsed > TIMEOUT_US) {
            // Timeout: il sensore non ha risposto o non è alimentato/collegato
            return -1.0f;
        }
    }

    // 4. Misura la durata dell'impulso HIGH su Echo
    auto pulse_start = std::chrono::steady_clock::now();
    while (digitalRead(m_echo_pin) == HIGH) {
        auto elapsed = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::steady_clock::now() - pulse_start).count();
        if (elapsed > TIMEOUT_US) {
            // Timeout: l'impulso è durato troppo a lungo (nessun ostacolo riflesso)
            return -2.0f;
        }
    }
    auto pulse_end = std::chrono::steady_clock::now();

    // Durata in microsecondi
    long long duration_us = std::chrono::duration_cast<std::chrono::microseconds>(
        pulse_end - pulse_start).count();

    // Se l'impulso dura oltre 35 ms, l'HC-SR04 è andato nel suo timeout interno (nessun rimbalzo utile)
    if (duration_us > 35000) {
        return -2.0f;
    }

    // 5. Calcola la distanza:
    // Distanza = (Tempo di andata e ritorno * Velocità del suono) / 2
    // Distanza (cm) = (duration_us * m_sound_speed_mps) / 20000.0f
    float distance_cm = (duration_us * m_sound_speed_mps) / 20000.0f;

    // L'intervallo operativo tipico del sensore è 2 cm - 400 cm
    if (distance_cm < 2.0f || distance_cm > 400.0f) {
        return -3.0f; // Valore fuori portata fisica affidabile
    }

    return distance_cm;
}

float UltrasonicSensor::get_filtered_distance_cm(int samples, int delay_ms) {
    if (samples <= 0) return -1.0f;

    std::vector<float> valid_measurements;
    valid_measurements.reserve(samples);

    for (int i = 0; i < samples; ++i) {
        float d = get_distance_cm();
        if (d > 0.0f) {
            valid_measurements.push_back(d);
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(delay_ms));
    }

    if (valid_measurements.empty()) {
        return -1.0f;
    }

    // Calcolo della mediana per scartare spike/outlier
    std::sort(valid_measurements.begin(), valid_measurements.end());
    size_t mid = valid_measurements.size() / 2;
    if (valid_measurements.size() % 2 == 0) {
        return (valid_measurements[mid - 1] + valid_measurements[mid]) / 2.0f;
    } else {
        return valid_measurements[mid];
    }
}
