#pragma once

#include <chrono>
#include <cstdint>

class UltrasonicSensor {
public:
    UltrasonicSensor(int trig_pin = 5, int echo_pin = 6);

    ~UltrasonicSensor();

    bool init();

    float get_distance_cm();

    int get_trig_pin() const { return m_trig_pin; }
    int get_echo_pin() const { return m_echo_pin; }

private:
    int m_trig_pin;
    int m_echo_pin;
    float m_sound_speed_mps; // Velocità del suono in metri al secondo

    // Max Time to wait (microseconds)
    static constexpr uint32_t TIMEOUT_US = 50000;
};
