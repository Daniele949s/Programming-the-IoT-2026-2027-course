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
      m_sound_speed_mps(343.4f)
{
}

UltrasonicSensor::~UltrasonicSensor() {
    digitalWrite(m_trig_pin, LOW);
}

bool UltrasonicSensor::init() {
    if (wiringPiSetupGpio() == -1) {
        std::cerr << "[UltrasonicSensor] Error: init wiringPi failed" << std::endl;
        return false;
    }

    pinMode(m_trig_pin, OUTPUT);
    pinMode(m_echo_pin, INPUT);

    pullUpDnControl(m_echo_pin, PUD_DOWN);

    digitalWrite(m_trig_pin, LOW);
    delay(50);

    return true;
}

float UltrasonicSensor::get_distance_cm() {
    // echo has to be LOW before sending a new trigger signal.
    auto pre_wait = std::chrono::steady_clock::now();
    while (digitalRead(m_echo_pin) == HIGH) {
        auto elapsed = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::steady_clock::now() - pre_wait).count();
        if (elapsed > 30000) {
            pinMode(m_echo_pin, OUTPUT);
            digitalWrite(m_echo_pin, LOW);
            delayMicroseconds(200);
            pinMode(m_echo_pin, INPUT);
            pullUpDnControl(m_echo_pin, PUD_DOWN);
            return -4.0f; // Signal echo is locked HIGH (error)
        }
    }

    // Makes sure trigger pin is LOW
    digitalWrite(m_trig_pin, LOW);
    delayMicroseconds(4);

    digitalWrite(m_trig_pin, HIGH);
    delayMicroseconds(12);
    digitalWrite(m_trig_pin, LOW);

    // Waiting for Echo pin to be HIGH
    auto wait_start = std::chrono::steady_clock::now();
    while (digitalRead(m_echo_pin) == LOW) {
        auto elapsed = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::steady_clock::now() - wait_start).count();
        if (elapsed > TIMEOUT_US) {
            return -1.0f;
        }
    }

    // Measures how long it takes for the signal to be received
    auto pulse_start = std::chrono::steady_clock::now();
    while (digitalRead(m_echo_pin) == HIGH) {
        auto elapsed = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::steady_clock::now() - pulse_start).count();
        if (elapsed > TIMEOUT_US) {
            return -2.0f;
        }
    }
    auto pulse_end = std::chrono::steady_clock::now();

    long long duration_us = std::chrono::duration_cast<std::chrono::microseconds>(pulse_end - pulse_start).count();

    if (duration_us > 35000) {
        return -2.0f;
    }

    // Calculates the distance based on the elapsed time
    float distance_cm = (duration_us * m_sound_speed_mps) / 20000.0f;
    
    if (distance_cm < 2.0f || distance_cm > 400.0f) {
        return -3.0f; 
    }

    return distance_cm;
}
