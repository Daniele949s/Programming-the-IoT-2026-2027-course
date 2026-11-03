#pragma once

#include <string>
#include <vector>
#include <functional>
#include <atomic>

/**
 * @file rpi_server.hpp
 * @brief Lightweight POSIX HTTP REST Microservice Server, Edge Registration Client,
 *        and Trivial CLI IDE Orchestrator for Raspberry Pi.
 * 
 * Lab 4: Building Microservices for your Smart Space (UniBo IoT Master Course)
 * Professor: Sumi Helal | TA: Junjie Li
 * 
 * Part One Steps implemented:
 * - Step 3: Service Vector Definition, Registration with Edge, and REST discovery endpoint
 * - Step 4: Trivial Programming Environment (CLI IDE) for Order-based and Condition-based rules
 * - Step 5 & 6: Microservice execution engine & real-time telemetry over REST API
 */

// ============================================================================
// STEP 3: SERVICE VECTOR SPECIFICATION
// Format: (RPi identifier, service name, num_inputs, input_parameter_names)
// ============================================================================
struct ServiceVector {
    std::string rpi_id;       ///< Identifier of this RPi (e.g. "RPi_1")
    std::string name;         ///< Service function name (e.g. "Read_Distance")
    int num_inputs;           ///< Number of required input parameters
    std::string inputs;       ///< Comma-separated names of input parameters
    std::string type;         ///< "sensor" or "actuator"
    std::string return_type;  ///< e.g. "float (cm)" or "void"

    std::string to_string() const {
        return "(" + rpi_id + ", " + name + ", " + std::to_string(num_inputs) + ", " + inputs + ")";
    }
};

/**
 * @brief Returns the list of service vectors provided by this RPi platform.
 */
std::vector<ServiceVector> get_registered_service_vectors(const std::string& rpi_id = "RPi_1");

/**
 * @brief Prints the formal Step 3 Service Vectors to standard output.
 */
void print_service_vectors(const std::string& rpi_id = "RPi_1");

// ============================================================================
// SERVICE CALLBACKS (Binds C++ hardware functions to REST endpoints)
// ============================================================================
using ReadDistanceCallback  = std::function<float()>;
using SetLedsCallback        = std::function<void(int red, int yellow, int green)>;
using SetSingleLedCallback  = std::function<void(int state)>;
using TurnOffLedsCallback   = std::function<void()>;

struct RPiServices {
    ReadDistanceCallback read_distance;
    SetLedsCallback       set_leds;
    SetSingleLedCallback set_red;
    SetSingleLedCallback set_yellow;
    SetSingleLedCallback set_green;
    TurnOffLedsCallback  turn_off_all;
};

// ============================================================================
// STEP 3: EDGE REGISTRATION CLIENT
// ============================================================================
/**
 * @brief Sends an HTTP POST registration packet containing the service vectors
 *        to the Edge server (default port 5001).
 */
bool register_services_with_edge(const std::string& edge_ip, 
                                 int edge_port = 5001, 
                                 const std::string& rpi_id = "RPi_1", 
                                 int rpi_port = 8080);

// ============================================================================
// STEP 3 & 5: REST MICROSERVICE HTTP SERVER
// ============================================================================
/**
 * @brief Starts the RPi HTTP REST service server.
 * Blocks and serves incoming API requests until keep_running is false.
 * 
 * Endpoints:
 * - GET  /api/services                 -> Returns JSON array of service vectors
 * - GET  /api/services/Read_Distance   -> Returns {"value": <cm>, "unit": "cm"}
 * - POST /api/services/Set_LEDs        -> Params: {"red": 0|1, "yellow": 0|1, "green": 0|1}
 * - POST /api/services/Set_Red_LED     -> Params: {"state": 0|1}
 * - POST /api/services/Set_Yellow_LED  -> Params: {"state": 0|1}
 * - POST /api/services/Set_Green_LED   -> Params: {"state": 0|1}
 * - POST /api/services/Turn_Off_LEDs   -> Turns off all LEDs
 */
void run_rpi_http_server(int port,
                         std::atomic<bool>& keep_running,
                         const RPiServices& services);

// ============================================================================
// HTTP REST CLIENT HELPER (Used by Trivial CLI IDE to invoke microservices)
// ============================================================================
struct HttpResponse {
    int status_code = 0;
    std::string body;
    bool success = false;
};

HttpResponse http_request(const std::string& host, 
                         int port, 
                         const std::string& method, 
                         const std::string& path, 
                         const std::string& json_body = "");

// ============================================================================
// STEP 4: TRIVIAL PROGRAMMING ENVIRONMENT (CLI IDE)
// Supports:
// 1) Order-based relationship:     RUN Service_A THEN Service_B
// 2) Condition-based relationship: IF Service_A < threshold DO Service_B ELSE DO Service_C
// ============================================================================
struct IdeExecutionResult {
    bool success = false;
    std::string relationship_type;
    float sensor_value = -1.0f;
    std::vector<std::string> logs;
};

/**
 * @brief Parses and executes an IoT application rule by making real REST calls.
 */
IdeExecutionResult execute_ide_rule(const std::string& rule, 
                                   const std::string& host = "127.0.0.1", 
                                   int port = 8080);

/**
 * @brief Starts an interactive text-based CLI IDE in the terminal.
 */
void run_cli_ide(const std::string& host = "127.0.0.1", 
                 int port = 8080,
                 std::atomic<bool>* keep_running = nullptr);
