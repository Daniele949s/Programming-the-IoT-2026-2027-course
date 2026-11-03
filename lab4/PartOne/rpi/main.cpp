#include <iostream>
#include <iomanip>
#include <chrono>
#include <thread>
#include <csignal>
#include <atomic>
#include <string>
#include <wiringPi.h>
#include "ultrasonic.hpp"
#include "rpi_server.hpp"

// ============================================================================
// HARDWARE CONFIGURATION (BCM GPIO Numbering)
// ============================================================================
constexpr int PIN_TRIG        = 5;   // GPIO 5  (Pin 29) - Ultrasonic Trigger
constexpr int PIN_ECHO        = 6;   // GPIO 6  (Pin 31) - Ultrasonic Echo
constexpr int PIN_LED_RED     = 21;  // GPIO 21 (Pin 40) - Red LED
constexpr int PIN_LED_YELLOW  = 20;  // GPIO 20 (Pin 38) - Yellow LED
constexpr int PIN_LED_GREEN   = 16;  // GPIO 16 (Pin 36) - Green LED

// false = Common Cathode (GND), true = Common Anode (3.3V)
constexpr bool COMMON_ANODE = false;

// Global sensor instance
static UltrasonicSensor g_sensor(PIN_TRIG, PIN_ECHO);
static std::atomic<bool> g_keep_running(true);

// ============================================================================
// PART 1 - STEP 2: PHYSICAL SERVICES IMPLEMENTED AS INDEPENDENT FUNCTIONS
// These functions are decoupled; they do not contain orchestration logic.
// ============================================================================

/**
 * @brief SERVICE 1 (Sensor): Measures and returns current distance.
 * Vector: (RPi_1, Read_Distance, 0, none)
 * @return float Distance in cm, or negative value on error/timeout.
 */
float service_read_distance() {
    return g_sensor.get_distance_cm();
}

/**
 * @brief SERVICE 2 (Actuator): Sets the state of all 3 LEDs simultaneously.
 * Vector: (RPi_1, Set_LEDs, 3, red_yellow_green)
 * @param red    1 = ON, 0 = OFF
 * @param yellow 1 = ON, 0 = OFF
 * @param green  1 = ON, 0 = OFF
 */
void service_set_leds(int red, int yellow, int green) {
    if (COMMON_ANODE) {
        digitalWrite(PIN_LED_RED,    (red > 0) ? LOW : HIGH);
        digitalWrite(PIN_LED_YELLOW, (yellow > 0) ? LOW : HIGH);
        digitalWrite(PIN_LED_GREEN,  (green > 0) ? LOW : HIGH);
    } else {
        digitalWrite(PIN_LED_RED,    (red > 0) ? HIGH : LOW);
        digitalWrite(PIN_LED_YELLOW, (yellow > 0) ? HIGH : LOW);
        digitalWrite(PIN_LED_GREEN,  (green > 0) ? HIGH : LOW);
    }
}

// Backward compatibility alias for earlier code
void service_set_led_color(int r, int g, int b) {
    service_set_leds(r, b, g); // In earlier code, 3rd parameter mapped to yellow
}

/**
 * @brief SERVICE 3 (Actuator): Controls the Red LED individually.
 * Vector: (RPi_1, Set_Red_LED, 1, state)
 */
void service_set_red_led(int state) {
    digitalWrite(PIN_LED_RED, (COMMON_ANODE ? (state > 0 ? LOW : HIGH) : (state > 0 ? HIGH : LOW)));
}

/**
 * @brief SERVICE 4 (Actuator): Controls the Yellow LED individually.
 * Vector: (RPi_1, Set_Yellow_LED, 1, state)
 */
void service_set_yellow_led(int state) {
    digitalWrite(PIN_LED_YELLOW, (COMMON_ANODE ? (state > 0 ? LOW : HIGH) : (state > 0 ? HIGH : LOW)));
}

/**
 * @brief SERVICE 5 (Actuator): Controls the Green LED individually.
 * Vector: (RPi_1, Set_Green_LED, 1, state)
 */
void service_set_green_led(int state) {
    digitalWrite(PIN_LED_GREEN, (COMMON_ANODE ? (state > 0 ? LOW : HIGH) : (state > 0 ? HIGH : LOW)));
}

/**
 * @brief SERVICE 6 (Actuator): Turns off all 3 LEDs.
 * Vector: (RPi_1, Turn_Off_LEDs, 0, none)
 */
void service_turn_off_leds() {
    service_set_leds(0, 0, 0);
}

void service_turn_off_led() {
    service_turn_off_leds();
}

// ============================================================================
// HARDWARE INITIALIZATION & SIGNAL HANDLING
// ============================================================================
void signal_handler(int signum) {
    (void)signum;
    g_keep_running = false;
    service_turn_off_leds();
    std::cout << "\n[INFO] Stopping services..." << std::endl;
}

bool init_hardware() {
    g_sensor.set_temperature(21.0f);
    if (!g_sensor.init()) {
        std::cerr << "[ERROR] Ultrasonic sensor initialization failed!" << std::endl;
        return false;
    }

    pinMode(PIN_LED_RED, OUTPUT);
    pinMode(PIN_LED_YELLOW, OUTPUT);
    pinMode(PIN_LED_GREEN, OUTPUT);
    service_turn_off_leds();

    return true;
}

// ============================================================================
// MAIN ENTRY POINT
// ============================================================================
int main(int argc, char* argv[]) {
    std::signal(SIGINT, signal_handler);

    std::cout << "====================================================\n";
    std::cout << "  Lab 4 - Part One: IoT Physical Services (RPi)    \n";
    std::cout << "  Setup: 3 LEDs (Red, Yellow, Green) + Ultrasonic  \n";
    std::cout << "====================================================\n";
    std::cout << "Exported Microservices for Edge Layer:\n";
    std::cout << "  1. (RPi_1, Read_Distance,  0, none)\n";
    std::cout << "  2. (RPi_1, Set_LEDs,       3, red_yellow_green)\n";
    std::cout << "  3. (RPi_1, Set_Red_LED,    1, state)\n";
    std::cout << "  4. (RPi_1, Set_Yellow_LED, 1, state)\n";
    std::cout << "  5. (RPi_1, Set_Green_LED,  1, state)\n";
    std::cout << "  6. (RPi_1, Turn_Off_LEDs,  0, none)\n";
    std::cout << "====================================================\n\n";

    if (!init_hardware()) {
        return 1;
    }

    // MODE 1: Standalone Hardware Test (if --test passed)
    if (argc > 1 && std::string(argv[1]) == "--test") {
        std::cout << "[LOCAL TEST] Testing individual LEDs...\n";
        std::cout << "  -> RED ON\n";
        service_set_leds(1, 0, 0);
        std::this_thread::sleep_for(std::chrono::milliseconds(800));

        std::cout << "  -> YELLOW ON\n";
        service_set_leds(0, 1, 0);
        std::this_thread::sleep_for(std::chrono::milliseconds(800));

        std::cout << "  -> GREEN ON\n";
        service_set_leds(0, 0, 1);
        std::this_thread::sleep_for(std::chrono::milliseconds(800));

        std::cout << "  -> ALL OFF\n";
        service_turn_off_leds();

        std::cout << "\n[LOCAL TEST] Continuous distance reading (Ctrl+C to stop):\n";
        while (g_keep_running) {
            float distance = service_read_distance();
            if (distance < 5.0f && distance > 0.0f) {
                service_set_leds(1, 0, 0); // RED
            } else if (distance >= 5.0f && distance < 10.0f) {
                service_set_leds(0, 1, 0); // YELLOW
            } else if (distance >= 10.0f) {
                service_set_leds(0, 0, 1); // GREEN
            }

            if (distance > 0.0f) {
                std::cout << "\r[TEST] Distance: " << std::fixed << std::setprecision(1) << std::setw(5) << distance << " cm    " << std::flush;
            } else {
                std::cout << "\r[TEST] Distance: [Out of Range]      " << std::flush;
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(250));
        }
    }
    // MODE 2: Edge Network Microservice Server (Steps 3 & 5)
    else {
        std::string edge_ip = (argc > 1) ? argv[1] : "127.0.0.1";
        int edge_port = (argc > 2) ? std::stoi(argv[2]) : 5000;
        int rpi_port = 8080;

        // Step 3: Register service vectors with the Edge device
        register_services_with_edge(edge_ip, edge_port, "RPi_1", rpi_port);

        // Bundle callbacks for HTTP service endpoints
        RPiServices services;
        services.read_distance = service_read_distance;
        services.set_leds       = service_set_leds;
        services.set_red       = service_set_red_led;
        services.set_yellow    = service_set_yellow_led;
        services.set_green     = service_set_green_led;
        services.turn_off_all  = service_turn_off_leds;

        // Step 5: Start HTTP server to receive and execute Edge Mini-IDE commands
        run_rpi_http_server(rpi_port, g_keep_running, services);
    }

    service_turn_off_leds();
    std::cout << "\n[INFO] Clean exit.\n";
    return 0;
}
