#include "semaphore.hpp"
#include <wiringPi.h>
#include <thread>
#include <vector>
#include <numeric>
#include <algorithm>
#include <iostream>


SemaphoreActuator::SemaphoreActuator(int red_pin, int yellow_pin, int green_pin)
    : m_red_pin(red_pin),
      m_yellow_pin(yellow_pin),
      m_green_pin(green_pin)      
{
}

SemaphoreActuator::~SemaphoreActuator() {
    digitalWrite(m_red_pin, LOW);
    digitalWrite(m_green_pin, LOW);
    digitalWrite(m_yellow_pin, LOW);
}

bool SemaphoreActuator::init() {
    if (wiringPiSetupGpio() == -1) {
        std::cerr << "[SemaphoreActuator] Error: init wiringPi failed" << std::endl;
        return false;
    }

    pinMode(m_red_pin, OUTPUT);
    pinMode(m_yellow_pin, OUTPUT);
    pinMode(m_green_pin, OUTPUT);

    delay(50);

    return true;
}

void SemaphoreActuator::set_leds(int red, int yellow, int green){
    digitalWrite(m_red_pin,    (red > 0) ? HIGH : LOW);
    digitalWrite(m_yellow_pin, (yellow > 0) ? HIGH : LOW);
    digitalWrite(m_green_pin,  (green > 0) ? HIGH : LOW);
}

void SemaphoreActuator::set_red_led(int state){
    digitalWrite(m_red_pin,    (state > 0) ? HIGH : LOW);
}

void SemaphoreActuator::set_yellow_led(int state){
    digitalWrite(m_yellow_pin,    (state > 0) ? HIGH : LOW);
}


void SemaphoreActuator::set_green_led(int state){
    digitalWrite(m_green_pin,    (state > 0) ? HIGH : LOW);
}