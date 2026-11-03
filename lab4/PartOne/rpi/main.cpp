#include <iostream>
#include <chrono>
#include <thread>
#include <csignal>
#include <atomic>
#include <string>

#include <wiringPi.h>
#include <cpprest/http_listener.h>
#include <cpprest/http_client.h>
#include <cpprest/json.h>

#include "ultrasonic.hpp"
#include "rest.hpp"

using namespace web;
using namespace web::http;

// ============================================================================
// HARDWARE CONFIGURATION (BCM GPIO Numbering)
// ============================================================================
constexpr int PIN_TRIG        = 5;   // GPIO 5  (Pin 29) - Ultrasonic Trigger
constexpr int PIN_ECHO        = 6;   // GPIO 6  (Pin 31) - Ultrasonic Echo
constexpr int PIN_LED_RED     = 21;  // GPIO 21 (Pin 40) - Red LED
constexpr int PIN_LED_YELLOW  = 20;  // GPIO 20 (Pin 38) - Yellow LED
constexpr int PIN_LED_GREEN   = 16;  // GPIO 16 (Pin 36) - Green LED

constexpr bool COMMON_ANODE = false;

static UltrasonicSensor g_sensor(PIN_TRIG, PIN_ECHO);
static std::atomic<bool> g_keep_running(true);

// ============================================================================
// PART 1 - STEP 2: PHYSICAL SERVICES IMPLEMENTED AS INDEPENDENT FUNCTIONS
// ============================================================================

float service_read_distance() {
    return g_sensor.get_distance_cm();
}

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

void service_set_red_led(int state) {
    digitalWrite(PIN_LED_RED, (COMMON_ANODE ? (state > 0 ? LOW : HIGH) : (state > 0 ? HIGH : LOW)));
}

void service_set_yellow_led(int state) {
    digitalWrite(PIN_LED_YELLOW, (COMMON_ANODE ? (state > 0 ? LOW : HIGH) : (state > 0 ? HIGH : LOW)));
}

void service_set_green_led(int state) {
    digitalWrite(PIN_LED_GREEN, (COMMON_ANODE ? (state > 0 ? LOW : HIGH) : (state > 0 ? HIGH : LOW)));
}

void service_turn_off_leds() {
    service_set_leds(0, 0, 0);
}

// ============================================================================
// HELPER: CORS RESPONSE (Same pattern as Lab 2)
// ============================================================================
void reply_cors(http_request msg, status_code status, json::value body = json::value::null()) {
    http_response response(status);
    response.headers().add("Access-Control-Allow-Origin", "*");
    response.headers().add("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS");
    response.headers().add("Access-Control-Allow-Headers", "Content-Type");
    if (!body.is_null()) {
        response.set_body(body);
    }
    msg.reply(response);
}

// ============================================================================
// STEP 3: REGISTER SERVICE VECTORS WITH THE EDGE LAPTOP
// ============================================================================
void register_with_edge(const std::string& edge_ip, int edge_port, int rpi_port = 8080) {
    std::cout << "[Step 3] Registering services to Edge: " << edge_ip << ":" << edge_port << "...\n";
    try {
        client::http_client client(U("http://" + edge_ip + ":" + std::to_string(edge_port)));

        json::value payload = json::value::object();
        payload[U("rpi_id")] = json::value::string(U("RPi_1"));
        payload[U("port")]   = json::value::number(rpi_port);

        auto make_vector = [](const std::string& name, int inputs, const std::string& input_names) {
            json::value s = json::value::object();
            s[U("rpi_id")]     = json::value::string(U("RPi_1"));
            s[U("name")]       = json::value::string(U(name));
            s[U("num_inputs")] = json::value::number(inputs);
            s[U("inputs")]     = json::value::string(U(input_names));
            return s;
        };

        json::value services_arr = json::value::array(6);
        services_arr[0] = make_vector("Read_Distance", 0, "none");
        services_arr[1] = make_vector("Set_LEDs",      3, "red, yellow, green");
        services_arr[2] = make_vector("Set_Red_LED",   1, "state");
        services_arr[3] = make_vector("Set_Yellow_LED",1, "state");
        services_arr[4] = make_vector("Set_Green_LED", 1, "state");
        services_arr[5] = make_vector("Turn_Off_LEDs", 0, "none");

        payload[U("services")] = services_arr;

        client.request(methods::POST, U("/api/register"), payload).then([](http_response resp) {
            if (resp.status_code() == status_codes::OK) {
                std::cout << "[Step 3] Service vectors registered successfully on Edge!\n";
            }
        }).wait();
    } catch (const std::exception& e) {
        std::cerr << "[Warning] Could not connect to Edge server (" << e.what() << "). Is server.py running?\n";
    }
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
    wiringPiSetupGpio();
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
    std::cout << "  Framework: cpprestsdk (C++ REST SDK)             \n";
    std::cout << "====================================================\n";

    if (!init_hardware()) {
        return 1;
    }

    // MODE 1: Standalone Hardware Test (if --test passed)
    if (argc > 1 && std::string(argv[1]) == "--test") {
        std::cout << "[LOCAL TEST] Cycling LEDs...\n";
        service_set_leds(1, 0, 0); std::this_thread::sleep_for(std::chrono::milliseconds(800));
        service_set_leds(0, 1, 0); std::this_thread::sleep_for(std::chrono::milliseconds(800));
        service_set_leds(0, 0, 1); std::this_thread::sleep_for(std::chrono::milliseconds(800));
        service_turn_off_leds();

        std::cout << "\n[LOCAL TEST] Continuous distance reading (Ctrl+C to stop):\n";
        while (g_keep_running) {
            float distance = service_read_distance();
            if (distance < 5.0f && distance > 0.0f) {
                service_set_leds(1, 0, 0);
            } else if (distance >= 5.0f && distance < 10.0f) {
                service_set_leds(0, 1, 0);
            } else if (distance >= 10.0f) {
                service_set_leds(0, 0, 1);
            }
            std::cout << "\r[TEST] Distance: " << distance << " cm    " << std::flush;
            std::this_thread::sleep_for(std::chrono::milliseconds(250));
        }
    }
    // MODE 2: REST Microservices via cpprestsdk (Steps 3 & 5)
    else {
        std::string edge_ip = (argc > 1) ? argv[1] : "127.0.0.1";
        int edge_port = (argc > 2) ? std::stoi(argv[2]) : 5001;

        // Step 3: Register service vectors with Edge laptop
        register_with_edge(edge_ip, edge_port);

        // Step 5: Define REST Endpoints using rest::make_endpoint (Lab 2 pattern)
        auto services_rest = rest::make_endpoint("/api/services");
        services_rest.support(methods::GET, [](http_request msg) {
            json::value res = json::value::array();
            reply_cors(msg, status_codes::OK, res);
        });

        // 1. Read_Distance
        auto dist_rest = rest::make_endpoint("/api/services/Read_Distance");
        dist_rest.support(methods::GET, [](http_request msg) {
            json::value res = json::value::object();
            res[U("service")] = json::value::string(U("Read_Distance"));
            res[U("value")]   = json::value::number(service_read_distance());
            reply_cors(msg, status_codes::OK, res);
        });

        // 2. Set_LEDs
        auto leds_rest = rest::make_endpoint("/api/services/Set_LEDs");
        leds_rest.support(methods::POST, [](http_request msg) {
            msg.extract_json().then([&msg](json::value body) {
                int r = body.has_field(U("red"))    ? body[U("red")].as_integer()    : 0;
                int y = body.has_field(U("yellow")) ? body[U("yellow")].as_integer() : 0;
                int g = body.has_field(U("green"))  ? body[U("green")].as_integer()  : 0;
                service_set_leds(r, y, g);
                reply_cors(msg, status_codes::OK);
            }).wait();
        });

        // 3. Set_Red_LED
        auto red_rest = rest::make_endpoint("/api/services/Set_Red_LED");
        red_rest.support(methods::POST, [](http_request msg) {
            msg.extract_json().then([&msg](json::value body) {
                int s = body.has_field(U("state")) ? body[U("state")].as_integer() : 1;
                service_set_red_led(s);
                reply_cors(msg, status_codes::OK);
            }).wait();
        });

        // 4. Set_Yellow_LED
        auto yellow_rest = rest::make_endpoint("/api/services/Set_Yellow_LED");
        yellow_rest.support(methods::POST, [](http_request msg) {
            msg.extract_json().then([&msg](json::value body) {
                int s = body.has_field(U("state")) ? body[U("state")].as_integer() : 1;
                service_set_yellow_led(s);
                reply_cors(msg, status_codes::OK);
            }).wait();
        });

        // 5. Set_Green_LED
        auto green_rest = rest::make_endpoint("/api/services/Set_Green_LED");
        green_rest.support(methods::POST, [](http_request msg) {
            msg.extract_json().then([&msg](json::value body) {
                int s = body.has_field(U("state")) ? body[U("state")].as_integer() : 1;
                service_set_green_led(s);
                reply_cors(msg, status_codes::OK);
            }).wait();
        });

        // 6. Turn_Off_LEDs
        auto off_rest = rest::make_endpoint("/api/services/Turn_Off_LEDs");
        off_rest.support(methods::POST, [](http_request msg) {
            service_turn_off_leds();
            reply_cors(msg, status_codes::OK);
        });

        // Start listening
        services_rest.open().wait();
        dist_rest.open().wait();
        leds_rest.open().wait();
        red_rest.open().wait();
        yellow_rest.open().wait();
        green_rest.open().wait();
        off_rest.open().wait();

        std::cout << "[Step 5] REST microservices listening on port 8080 (cpprestsdk ready)\n";

        while (g_keep_running) {
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
        }

        services_rest.close().wait();
        dist_rest.close().wait();
        leds_rest.close().wait();
        red_rest.close().wait();
        yellow_rest.close().wait();
        green_rest.close().wait();
        off_rest.close().wait();
    }

    service_turn_off_leds();
    std::cout << "[INFO] Clean exit.\n";
    return 0;
}
