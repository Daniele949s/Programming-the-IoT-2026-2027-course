#pragma once

#include <chrono>
#include <cstdint>

class SemaphoreActuator {
public:
    SemaphoreActuator(int red_pin = 21, int yellow_pin = 20, int green_pin = 16);

    ~SemaphoreActuator();

    bool init();

    void set_leds(int red, int yellow, int green);

    void set_red_led(int state);
    void set_yellow_led(int state);
    void set_green_led(int state);

private:
    int m_red_pin;
    int m_yellow_pin;
    int m_green_pin;

};
