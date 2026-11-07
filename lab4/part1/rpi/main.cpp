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
#include "semaphore.hpp"
#include "rest.hpp"

using namespace web;
using namespace web::http;

constexpr int PIN_TRIG        = 5;   // GPIO 5  - Ultrasonic Trigger
constexpr int PIN_ECHO        = 6;   // GPIO 6  - Ultrasonic Echo
constexpr int PIN_LED_RED     = 21;  // GPIO 21 - Red LED
constexpr int PIN_LED_YELLOW  = 20;  // GPIO 20 - Yellow LED
constexpr int PIN_LED_GREEN   = 16;  // GPIO 16 - Green LED

static UltrasonicSensor sensor(PIN_TRIG, PIN_ECHO);
static SemaphoreActuator actuator(PIN_LED_RED, PIN_LED_YELLOW, PIN_LED_GREEN);
static std::atomic<bool> keep_running(true);

float service_read_distance() {
    return sensor.get_distance_cm();
}

void service_set_leds(int red, int yellow, int green) {
    actuator.set_leds(red, yellow, green);
}

void service_set_red_led(int state) {
    actuator.set_red_led(state);
}

void service_set_yellow_led(int state) {
    actuator.set_yellow_led(state);
}

void service_set_green_led(int state) {
    actuator.set_green_led(state);
}

void service_turn_off_leds() {
    actuator.set_leds(0, 0, 0);
}

// Header configuration for HTTP communication
void reply_cors(http_request msg, status_code status, json::value body = json::value::null()) {
    http_response response(status);
    response.headers().add("Access-Control-Allow-Origin", "*");
    response.headers().add("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS");
    response.headers().add("Access-Control-Allow-Headers", "Content-Type");
    if (!body.is_null()) {
        response.set_body(body);
    } else {
        json::value empty_ok = json::value::object();
        empty_ok[U("status")] = json::value::string(U("ok"));
        response.set_body(empty_ok);
    }
    msg.reply(response);
}


//send vectors to edge node
void register_with_edge(const std::string& edge_ip, int edge_port, int rpi_port = 8080) {
    std::cout << "Registering services to Edge: " << edge_ip << ":" << edge_port << "\n";
    try {
        client::http_client client(U("http://" + edge_ip + ":" + std::to_string(edge_port)));

        json::value payload = json::value::object();
        payload[U("rpi_id")] = json::value::string(U("RPi_1"));
        payload[U("port")]   = json::value::number(rpi_port);

        //utility to create the vectors of functionalities to send to the edge node
        auto make_vector = [](const std::string& name, int inputs, const std::string& input_names) {
            json::value s = json::value::object();
            s[U("rpi_id")]     = json::value::string(U("RPi_1"));
            s[U("name")]       = json::value::string(U(name));
            s[U("num_inputs")] = json::value::number(inputs);
            s[U("inputs")]     = json::value::string(U(input_names));
            return s;
        };

        //populating vectors
        json::value services_arr = json::value::array(6);
        services_arr[0] = make_vector("Read_Distance", 0, "None");
        services_arr[1] = make_vector("Set_LEDs",      3, "Red [0,1], Yellow [0,1], Green [0,1]");
        services_arr[2] = make_vector("Set_Red_LED",   1, "State [0,1]");
        services_arr[3] = make_vector("Set_Yellow_LED",1, "State [0,1]");
        services_arr[4] = make_vector("Set_Green_LED", 1, "State [0,1]");
        services_arr[5] = make_vector("Turn_Off_LEDs", 0, "None");

        payload[U("services")] = services_arr;

        client.request(methods::POST, U("/api/register"), payload).then([](http_response resp) {
            if (resp.status_code() == status_codes::OK) {
                std::cout << "Service vectors registered successfully on Edge node\n";
            }
        }).wait();
    } catch (const std::exception& e) {
        std::cerr << "[Warning] Could not connect to Edge server (" << e.what() << ").\n";
    }
}


void signal_handler(int signum) {
    (void)signum;
    keep_running = false;
    service_turn_off_leds();
    std::cout << "\n[INFO] Stopping services..." << std::endl;
}

bool init_hardware() {
    wiringPiSetupGpio();
    if (!sensor.init()) {
        std::cerr << "[ERROR] Ultrasonic sensor initialization failed" << std::endl;
        return false;
    }

    if(!actuator.init()) {
        std::cerr << "[ERROR] Semaphore actuator initialization failed" << std::endl;
        return false;
    }

    service_turn_off_leds();

    return true;
}


int main(int argc, char* argv[]) {
    std::signal(SIGINT, signal_handler);

    std::cout << "  ----- Lab 4 - Part One: IoT Physical Services (RPi)  -----   \n";

    if (!init_hardware()) {
        return 1;
    }

    // MODE 1: Standalone Hardware Test (if --test passed as argument)
    if (argc > 1 && std::string(argv[1]) == "--test") {
        std::cout << "[LOCAL TEST] Cycling LEDs...\n";
        service_set_leds(1, 0, 0); 
        std::this_thread::sleep_for(std::chrono::milliseconds(800));

        service_set_leds(0, 1, 0); 
        std::this_thread::sleep_for(std::chrono::milliseconds(800));
        
        service_set_leds(0, 0, 1); 
        std::this_thread::sleep_for(std::chrono::milliseconds(800));
        
        service_turn_off_leds();

        std::cout << "\n[LOCAL TEST] Continuous distance reading:\n";
        while (keep_running) {
            float distance = service_read_distance();
            if (distance < 5.0f && distance > 0.0f) {
                service_set_leds(1, 0, 0);
            } else if (distance >= 5.0f && distance < 10.0f) {
                service_set_leds(0, 1, 0);
            } else if (distance >= 10.0f) {
                service_set_leds(0, 0, 1);
            } else if(distance <0.0f){
                service_set_leds(1,1,1);
            }
            std::cout << "\r[TEST] Distance: " << distance << " cm    " << std::flush;
            std::this_thread::sleep_for(std::chrono::milliseconds(250));
        }
    }
    // MODE 2: Remote controlling from dashboard running edge node
    else {
        std::string edge_ip = (argc > 1) ? argv[1] : "127.0.0.1";
        int edge_port = (argc > 2) ? std::stoi(argv[2]) : 5001;

        // HTTP POST of the vectors
        register_with_edge(edge_ip, edge_port);

        // Define REST Endpoints
        auto services_rest = rest::make_endpoint("/api/services");
        services_rest.support(methods::GET, [](http_request msg) {
            json::value res = json::value::array();
            reply_cors(msg, status_codes::OK, res);
        });

        // 1. Read_Distance (supports both GET and POST)
        auto dist_handler = [](http_request msg) {
            json::value res = json::value::object();
            res[U("service")] = json::value::string(U("Read_Distance"));
            res[U("value")]   = json::value::number(service_read_distance());
            reply_cors(msg, status_codes::OK, res);
        };
        auto dist_rest = rest::make_endpoint("/api/services/Read_Distance");
        dist_rest.support(methods::GET, dist_handler);
        dist_rest.support(methods::POST, dist_handler);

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

        // 6. Turn_Off_LEDs (supports BOTH GET and POST)
        auto handle_turn_off = [](http_request msg) {
            service_turn_off_leds();
            json::value res = json::value::object();
            res[U("status")]  = json::value::string(U("ok"));
            res[U("service")] = json::value::string(U("Turn_Off_LEDs"));
            reply_cors(msg, status_codes::OK, res);
        };

        auto off_rest = rest::make_endpoint("/api/services/Turn_Off_LEDs");
        off_rest.support(methods::GET, handle_turn_off);
        off_rest.support(methods::POST, handle_turn_off);

        auto off_rest_sing = rest::make_endpoint("/api/services/Turn_Off_LED");
        off_rest_sing.support(methods::GET, handle_turn_off);
        off_rest_sing.support(methods::POST, handle_turn_off);

        // Start listening
        services_rest.open().wait();
        dist_rest.open().wait();
        leds_rest.open().wait();
        red_rest.open().wait();
        yellow_rest.open().wait();
        green_rest.open().wait();
        off_rest.open().wait();
        off_rest_sing.open().wait();

        std::cout << "REST microservices listening on port 8080\n";

        while (keep_running) {
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
        }

        services_rest.close().wait();
        dist_rest.close().wait();
        leds_rest.close().wait();
        red_rest.close().wait();
        yellow_rest.close().wait();
        green_rest.close().wait();
        off_rest.close().wait();
        off_rest_sing.close().wait();
    }

    service_turn_off_leds();
    std::cout << "[INFO] Clean exit.\n";
    return 0;
}
