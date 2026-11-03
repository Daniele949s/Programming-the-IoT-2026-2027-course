#pragma once

#include <string>
#include <functional>
#include <atomic>

/**
 * @brief Lightweight POSIX HTTP REST Server and Registration Client for Raspberry Pi.
 * Implements Step 3 (Reporting Service Vectors) and Step 5 (Exposing API Endpoints).
 * Supports 3 discrete LEDs (Red, Yellow, Green) and the HC-SR04 ultrasonic distance sensor.
 * Uses standard C++14 and POSIX sockets (zero external library dependencies).
 */

// Service callback signatures
using ReadDistanceCallback  = std::function<float()>;
using SetLedsCallback        = std::function<void(int red, int yellow, int green)>;
using SetSingleLedCallback  = std::function<void(int state)>;
using TurnOffLedsCallback   = std::function<void()>;

/**
 * @brief Struct bundling all service callbacks for the 3-LED + Sensor setup.
 */
struct RPiServices {
    ReadDistanceCallback read_distance;
    SetLedsCallback       set_leds;
    SetSingleLedCallback set_red;
    SetSingleLedCallback set_yellow;
    SetSingleLedCallback set_green;
    TurnOffLedsCallback  turn_off_all;
};

/**
 * @brief Sends an HTTP POST registration request to the Edge server.
 * Reports the service vectors as required by Lab 4 Step 3:
 * (RPi_1, Read_Distance, 0, none)
 * (RPi_1, Set_LEDs, 3, red_yellow_green)
 * (RPi_1, Set_Red_LED, 1, state)
 * (RPi_1, Set_Yellow_LED, 1, state)
 * (RPi_1, Set_Green_LED, 1, state)
 * (RPi_1, Turn_Off_LEDs, 0, none)
 * 
 * @param edge_ip IP address of the Edge device (laptop)
 * @param edge_port Port of the Edge server (default: 5000)
 * @param rpi_id Identifier of this RPi (e.g. "RPi_1")
 * @param rpi_port Port on which this RPi HTTP server listens (default: 8080)
 * @return true if registration succeeded, false otherwise.
 */
bool register_services_with_edge(const std::string& edge_ip, 
                                 int edge_port = 5001, 
                                 const std::string& rpi_id = "RPi_1", 
                                 int rpi_port = 8080);

/**
 * @brief Starts the RPi HTTP REST service server.
 * Blocks and serves incoming API requests until keep_running is false.
 * 
 * Endpoints handled:
 * - GET  /api/services                 -> Returns JSON array of service vectors
 * - GET  /api/services/Read_Distance   -> Calls read_distance()
 * - POST /api/services/Set_LEDs        -> Calls set_leds(red, yellow, green)
 * - POST /api/services/Set_LED_Color   -> Alias for Set_LEDs
 * - POST /api/services/Set_Red_LED     -> Calls set_red(state)
 * - POST /api/services/Set_Yellow_LED  -> Calls set_yellow(state)
 * - POST /api/services/Set_Green_LED   -> Calls set_green(state)
 * - POST /api/services/Turn_Off_LEDs   -> Calls turn_off_all()
 * 
 * @param port Port to listen on (default: 8080)
 * @param keep_running Atomic flag for graceful termination (e.g. on SIGINT)
 * @param services Callbacks bundle
 */
void run_rpi_http_server(int port,
                         std::atomic<bool>& keep_running,
                         const RPiServices& services);
