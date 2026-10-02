#include <chrono>
#include <thread>
#include <ostream>
#include <iostream>
using namespace std::chrono_literals;

#include <wiringPi.h>

#define BUTTON 21
#define LED 25




volatile bool btn_mode_pressed = false;

int main() {

	wiringPiSetupGpio();
	
	std::cout << "Starting" << std::endl;

	while (true) {

		btn_mode_pressed = (digitalRead(BUTTON) == HIGH);
		if (btn_mode_pressed){
			digitalWrite(LED, HIGH);
			std::cout << "LED high" << std::endl;
		}
		else {
			digitalWrite(LED, LOW);
			std::cout << "LED low" << std::endl;

		}
        std::this_thread::sleep_for(100ms);
	}

	return 0;
}

