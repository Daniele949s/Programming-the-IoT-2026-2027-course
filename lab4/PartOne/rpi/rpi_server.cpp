#include "rpi_server.hpp"
#include <iostream>
#include <iomanip>
#include <sstream>
#include <string>
#include <cstring>
#include <vector>
#include <thread>
#include <chrono>
#include <regex>
#include <sys/types.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <unistd.h>
#include <fcntl.h>
#include <netdb.h>

// ============================================================================
// STEP 3: SERVICE VECTORS DEFINITION
// ============================================================================
std::vector<ServiceVector> get_registered_service_vectors(const std::string& rpi_id) {
    return {
        { rpi_id, "Read_Distance",  0, "none",             "sensor",   "float (cm)" },
        { rpi_id, "Set_LEDs",       3, "red_yellow_green", "actuator", "void"       },
        { rpi_id, "Set_Red_LED",    1, "state",            "actuator", "void"       },
        { rpi_id, "Set_Yellow_LED", 1, "state",            "actuator", "void"       },
        { rpi_id, "Set_Green_LED",  1, "state",            "actuator", "void"       },
        { rpi_id, "Turn_Off_LEDs",  0, "none",             "actuator", "void"       }
    };
}

void print_service_vectors(const std::string& rpi_id) {
    auto vectors = get_registered_service_vectors(rpi_id);
    std::cout << "======================================================================\n";
    std::cout << "  STEP 3: REPORTING AVAILABLE SERVICES AS SERVICE VECTORS\n";
    std::cout << "  Platform ID: " << rpi_id << "\n";
    std::cout << "  Vector format: (RPi identifier, service name, num_inputs, params)\n";
    std::cout << "======================================================================\n";
    for (size_t i = 0; i < vectors.size(); ++i) {
        std::cout << "  " << (i + 1) << ". " << std::left << std::setw(42) << vectors[i].to_string()
                  << " [" << vectors[i].type << " -> " << vectors[i].return_type << "]\n";
    }
    std::cout << "======================================================================\n";
}

namespace {

bool send_all(int sock_fd, const std::string& data) {
    size_t total_sent = 0;
    while (total_sent < data.size()) {
        ssize_t sent = send(sock_fd, data.data() + total_sent, data.size() - total_sent, 0);
        if (sent <= 0) return false;
        total_sent += sent;
    }
    return true;
}

std::string make_http_response(int status_code, const std::string& status_text, const std::string& json_body) {
    std::ostringstream oss;
    oss << "HTTP/1.1 " << status_code << " " << status_text << "\r\n"
        << "Content-Type: application/json\r\n"
        << "Content-Length: " << json_body.size() << "\r\n"
        << "Access-Control-Allow-Origin: *\r\n"
        << "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
        << "Access-Control-Allow-Headers: Content-Type\r\n"
        << "Connection: close\r\n\r\n"
        << json_body;
    return oss.str();
}

int extract_param(const std::string& text, const std::string& key, int default_val = 0) {
    size_t pos = 0;
    while ((pos = text.find(key, pos)) != std::string::npos) {
        // Word boundary check before key
        if (pos > 0 && isalnum(static_cast<unsigned char>(text[pos - 1]))) {
            pos += key.size();
            continue;
        }
        // Word boundary check after key
        size_t after_key = pos + key.size();
        if (after_key < text.size() && isalnum(static_cast<unsigned char>(text[after_key]))) {
            pos += key.size();
            continue;
        }
        // Find separator ':' or '='
        size_t sep = text.find_first_of(":=", after_key);
        if (sep != std::string::npos && sep - after_key < 10) {
            size_t val_pos = text.find_first_not_of(" \t\r\n\\\"", sep + 1);
            if (val_pos != std::string::npos) {
                if (text.compare(val_pos, 4, "true") == 0) return 1;
                if (text.compare(val_pos, 5, "false") == 0) return 0;
                size_t start = text.find_first_of("0123456789-", sep + 1);
                if (start != std::string::npos && start - sep < 10) {
                    try {
                        return std::stoi(text.substr(start));
                    } catch (...) {}
                }
            }
        }
        pos += key.size();
    }
    return default_val;
}

float extract_float(const std::string& text, const std::string& key, float default_val = -1.0f) {
    size_t pos = 0;
    while ((pos = text.find(key, pos)) != std::string::npos) {
        if (pos > 0 && isalnum(static_cast<unsigned char>(text[pos - 1]))) {
            pos += key.size();
            continue;
        }
        size_t after_key = pos + key.size();
        if (after_key < text.size() && isalnum(static_cast<unsigned char>(text[after_key]))) {
            pos += key.size();
            continue;
        }
        size_t sep = text.find_first_of(":=", after_key);
        if (sep != std::string::npos && sep - after_key < 10) {
            size_t start = text.find_first_of("0123456789-.", sep + 1);
            if (start != std::string::npos && start - sep < 10) {
                try {
                    return std::stof(text.substr(start));
                } catch (...) {}
            }
        }
        pos += key.size();
    }
    return default_val;
}

std::string build_services_json(const std::string& rpi_id) {
    auto vectors = get_registered_service_vectors(rpi_id);
    std::ostringstream oss;
    oss << "[\n";
    for (size_t i = 0; i < vectors.size(); ++i) {
        const auto& v = vectors[i];
        oss << "  {\n"
            << "    \"rpi_id\": \"" << v.rpi_id << "\",\n"
            << "    \"name\": \"" << v.name << "\",\n"
            << "    \"num_inputs\": " << v.num_inputs << ",\n"
            << "    \"inputs\": \"" << v.inputs << "\",\n"
            << "    \"type\": \"" << v.type << "\",\n"
            << "    \"return_type\": \"" << v.return_type << "\"\n"
            << "  }" << (i + 1 < vectors.size() ? "," : "") << "\n";
    }
    oss << "]";
    return oss.str();
}

} // anonymous namespace

// ============================================================================
// STEP 3: EDGE REGISTRATION CLIENT (HTTP POST)
// ============================================================================
bool register_services_with_edge(const std::string& edge_ip, 
                                 int edge_port, 
                                 const std::string& rpi_id, 
                                 int rpi_port) {
    std::cout << "[STEP 3 REGISTRATION] Attempting to report service vectors to Edge at " 
              << edge_ip << ":" << edge_port << "...\n";

    auto vectors = get_registered_service_vectors(rpi_id);
    std::ostringstream json_payload;
    json_payload << "{\n"
                 << "  \"rpi_id\": \"" << rpi_id << "\",\n"
                 << "  \"port\": " << rpi_port << ",\n"
                 << "  \"services\": " << build_services_json(rpi_id) << "\n"
                 << "}";

    HttpResponse resp = http_request(edge_ip, edge_port, "POST", "/api/register", json_payload.str());
    if (resp.success) {
        std::cout << "[STEP 3 REGISTRATION SUCCESS] " << vectors.size() 
                  << " service vectors successfully reported to Edge device!\n";
        return true;
    } else {
        std::cout << "[STEP 3 REGISTRATION NOTICE] Edge server not responding at "
                  << edge_ip << ":" << edge_port << " (HTTP " << resp.status_code 
                  << "). Services remain locally active.\n";
        return false;
    }
}

// ============================================================================
// HTTP REST CLIENT HELPER (Used by Trivial CLI IDE)
// ============================================================================
HttpResponse http_request(const std::string& host, 
                         int port, 
                         const std::string& method, 
                         const std::string& path, 
                         const std::string& json_body) {
    HttpResponse res;
    int sock = socket(AF_INET, SOCK_STREAM, 0);
    if (sock < 0) return res;

    struct sockaddr_in serv_addr;
    std::memset(&serv_addr, 0, sizeof(serv_addr));
    serv_addr.sin_family = AF_INET;
    serv_addr.sin_port = htons(port);

    if (inet_pton(AF_INET, host.c_str(), &serv_addr.sin_addr) <= 0) {
        struct hostent* he = gethostbyname(host.c_str());
        if (!he) { close(sock); return res; }
        std::memcpy(&serv_addr.sin_addr, he->h_addr_list[0], he->h_length);
    }

    struct timeval tv;
    tv.tv_sec = 2;
    tv.tv_usec = 500000; // 2.5s timeout
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(sock, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    if (connect(sock, (struct sockaddr*)&serv_addr, sizeof(serv_addr)) < 0) {
        close(sock);
        return res;
    }

    std::ostringstream req;
    req << method << " " << path << " HTTP/1.1\r\n"
        << "Host: " << host << ":" << port << "\r\n"
        << "Connection: close\r\n";
    if (!json_body.empty() || method == "POST") {
        req << "Content-Type: application/json\r\n"
            << "Content-Length: " << json_body.size() << "\r\n\r\n"
            << json_body;
    } else {
        req << "\r\n";
    }

    std::string req_str = req.str();
    if (!send_all(sock, req_str)) {
        close(sock);
        return res;
    }

    std::string resp_str;
    char buf[2048];
    ssize_t n;
    while ((n = recv(sock, buf, sizeof(buf) - 1, 0)) > 0) {
        buf[n] = '\0';
        resp_str.append(buf, n);
    }
    close(sock);

    // Parse HTTP status code
    size_t space1 = resp_str.find(' ');
    if (space1 != std::string::npos && space1 + 4 <= resp_str.size()) {
        try {
            res.status_code = std::stoi(resp_str.substr(space1 + 1, 3));
        } catch (...) {}
    }

    // Extract body after \r\n\r\n
    size_t header_end = resp_str.find("\r\n\r\n");
    if (header_end != std::string::npos) {
        res.body = resp_str.substr(header_end + 4);
    } else {
        res.body = resp_str;
    }

    res.success = (res.status_code >= 200 && res.status_code < 300);
    return res;
}

// ============================================================================
// STEP 3 & 5: REST MICROSERVICE HTTP SERVER
// ============================================================================
void run_rpi_http_server(int port,
                         std::atomic<bool>& keep_running,
                         const RPiServices& services) {
    int server_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (server_fd < 0) {
        std::cerr << "[SERVER ERROR] Failed to create socket!\n";
        return;
    }

    int opt = 1;
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    struct sockaddr_in address;
    std::memset(&address, 0, sizeof(address));
    address.sin_family = AF_INET;
    address.sin_addr.s_addr = INADDR_ANY;
    address.sin_port = htons(port);

    if (bind(server_fd, (struct sockaddr*)&address, sizeof(address)) < 0) {
        std::cerr << "[SERVER ERROR] Bind failed on port " << port << "!\n";
        close(server_fd);
        return;
    }

    if (listen(server_fd, 10) < 0) {
        std::cerr << "[SERVER ERROR] Listen failed!\n";
        close(server_fd);
        return;
    }

    int flags = fcntl(server_fd, F_GETFL, 0);
    fcntl(server_fd, F_SETFL, flags | O_NONBLOCK);

    std::cout << "[REST SERVER] RPi Microservice Server listening on http://0.0.0.0:" << port << "\n";

    while (keep_running) {
        struct sockaddr_in client_addr;
        socklen_t client_len = sizeof(client_addr);
        int client_fd = accept(server_fd, (struct sockaddr*)&client_addr, &client_len);

        if (client_fd < 0) {
            std::this_thread::sleep_for(std::chrono::milliseconds(20));
            continue;
        }

        char buffer[4096];
        ssize_t bytes_read = recv(client_fd, buffer, sizeof(buffer) - 1, 0);
        if (bytes_read <= 0) {
            close(client_fd);
            continue;
        }
        buffer[bytes_read] = '\0';
        std::string request_str(buffer);

        std::string method, path;
        std::istringstream req_stream(request_str);
        req_stream >> method >> path;

        std::string response;

        if (method == "OPTIONS") {
            response = make_http_response(200, "OK", "{}");
        }
        // STEP 3 ENDPOINT: GET /api/services
        else if (path == "/" || path == "/api/services") {
            response = make_http_response(200, "OK", build_services_json("RPi_1"));
        }
        // STEP 5 SENSOR SERVICE: GET /api/services/Read_Distance
        else if (path.find("/api/services/Read_Distance") != std::string::npos || path == "/distance") {
            float distance = -1.0f;
            if (services.read_distance) {
                distance = services.read_distance();
            }
            std::ostringstream oss;
            oss << "{\n"
                << "  \"rpi_id\": \"RPi_1\",\n"
                << "  \"service\": \"Read_Distance\",\n"
                << "  \"status\": \"" << (distance >= 0.0f ? "OK" : "OUT_OF_RANGE") << "\",\n"
                << "  \"value\": " << distance << ",\n"
                << "  \"unit\": \"cm\"\n"
                << "}";
            response = make_http_response(200, "OK", oss.str());
        }
        // STEP 5 ACTUATOR SERVICE: POST /api/services/Set_LEDs
        else if (path.find("/api/services/Set_LEDs") != std::string::npos ||
                 path.find("/api/services/Set_LED_Color") != std::string::npos ||
                 path == "/led") {
            int red = extract_param(request_str, "red", extract_param(request_str, "r", 0));
            int yellow = extract_param(request_str, "yellow", extract_param(request_str, "y", extract_param(request_str, "b", 0)));
            int green = extract_param(request_str, "green", extract_param(request_str, "g", 0));

            if (services.set_leds) {
                services.set_leds(red, yellow, green);
            }

            std::ostringstream oss;
            oss << "{\n"
                << "  \"rpi_id\": \"RPi_1\",\n"
                << "  \"service\": \"Set_LEDs\",\n"
                << "  \"status\": \"OK\",\n"
                << "  \"params\": {\"red\": " << red << ", \"yellow\": " << yellow << ", \"green\": " << green << "}\n"
                << "}";
            response = make_http_response(200, "OK", oss.str());
        }
        // STEP 5 ACTUATOR: POST /api/services/Set_Red_LED
        else if (path.find("/api/services/Set_Red_LED") != std::string::npos) {
            int state = extract_param(request_str, "state", 1);
            if (services.set_red) services.set_red(state);
            response = make_http_response(200, "OK", "{\"rpi_id\":\"RPi_1\",\"service\":\"Set_Red_LED\",\"state\":" + std::to_string(state) + "}");
        }
        // STEP 5 ACTUATOR: POST /api/services/Set_Yellow_LED
        else if (path.find("/api/services/Set_Yellow_LED") != std::string::npos) {
            int state = extract_param(request_str, "state", 1);
            if (services.set_yellow) services.set_yellow(state);
            response = make_http_response(200, "OK", "{\"rpi_id\":\"RPi_1\",\"service\":\"Set_Yellow_LED\",\"state\":" + std::to_string(state) + "}");
        }
        // STEP 5 ACTUATOR: POST /api/services/Set_Green_LED
        else if (path.find("/api/services/Set_Green_LED") != std::string::npos) {
            int state = extract_param(request_str, "state", 1);
            if (services.set_green) services.set_green(state);
            response = make_http_response(200, "OK", "{\"rpi_id\":\"RPi_1\",\"service\":\"Set_Green_LED\",\"state\":" + std::to_string(state) + "}");
        }
        // STEP 5 ACTUATOR: POST /api/services/Turn_Off_LEDs
        else if (path.find("/api/services/Turn_Off_LED") != std::string::npos) {
            if (services.turn_off_all) {
                services.turn_off_all();
            }
            response = make_http_response(200, "OK", "{\"rpi_id\":\"RPi_1\",\"service\":\"Turn_Off_LEDs\",\"status\":\"OK\"}");
        }
        else {
            response = make_http_response(404, "Not Found", "{\"error\":\"Endpoint not found\",\"path\":\"" + path + "\"}");
        }

        send_all(client_fd, response);
        close(client_fd);
    }

    close(server_fd);
    std::cout << "[REST SERVER] Server stopped.\n";
}

// ============================================================================
// STEP 4: TRIVIAL PROGRAMMING ENVIRONMENT (CLI IDE)
// ============================================================================
namespace {

struct ParsedCall {
    std::string service_name;
    std::string method;
    std::string path;
    std::string json_body;
    bool valid = false;
};

ParsedCall parse_service_expression(std::string call_str) {
    ParsedCall result;
    // Strip leading/trailing whitespace
    size_t first = call_str.find_first_not_of(" \t");
    size_t last = call_str.find_last_not_of(" \t");
    if (first == std::string::npos) return result;
    call_str = call_str.substr(first, last - first + 1);

    // Strip optional "RPi_1." or "CALL "
    if (call_str.compare(0, 5, "CALL ") == 0) call_str = call_str.substr(5);
    if (call_str.compare(0, 6, "RPi_1.") == 0) call_str = call_str.substr(6);

    // Extract name and arguments
    size_t paren_open = call_str.find('(');
    size_t paren_close = call_str.find(')');
    std::string name = call_str;
    std::string args = "";

    if (paren_open != std::string::npos) {
        name = call_str.substr(0, paren_open);
        if (paren_close != std::string::npos && paren_close > paren_open) {
            args = call_str.substr(paren_open + 1, paren_close - paren_open - 1);
        }
    }

    // Trim name
    size_t n_first = name.find_first_not_of(" \t");
    size_t n_last = name.find_last_not_of(" \t");
    if (n_first != std::string::npos) {
        name = name.substr(n_first, n_last - n_first + 1);
    }

    result.service_name = name;

    if (name == "Read_Distance") {
        result.method = "GET";
        result.path = "/api/services/Read_Distance";
        result.valid = true;
    } else if (name == "Set_LEDs" || name == "Set_LED_Color") {
        result.method = "POST";
        result.path = "/api/services/Set_LEDs";
        int r = 0, y = 0, g = 0;
        std::stringstream ss(args);
        std::string token;
        int idx = 0;
        while (std::getline(ss, token, ',')) {
            try {
                int val = std::stoi(token);
                if (idx == 0) r = val;
                else if (idx == 1) y = val;
                else if (idx == 2) g = val;
            } catch (...) {}
            idx++;
        }
        result.json_body = "{\"red\":" + std::to_string(r) + ",\"yellow\":" + std::to_string(y) + ",\"green\":" + std::to_string(g) + "}";
        result.valid = true;
    } else if (name == "Set_Red_LED") {
        result.method = "POST";
        result.path = "/api/services/Set_Red_LED";
        int state = 1;
        try { if (!args.empty()) state = std::stoi(args); } catch (...) {}
        result.json_body = "{\"state\":" + std::to_string(state) + "}";
        result.valid = true;
    } else if (name == "Set_Yellow_LED") {
        result.method = "POST";
        result.path = "/api/services/Set_Yellow_LED";
        int state = 1;
        try { if (!args.empty()) state = std::stoi(args); } catch (...) {}
        result.json_body = "{\"state\":" + std::to_string(state) + "}";
        result.valid = true;
    } else if (name == "Set_Green_LED") {
        result.method = "POST";
        result.path = "/api/services/Set_Green_LED";
        int state = 1;
        try { if (!args.empty()) state = std::stoi(args); } catch (...) {}
        result.json_body = "{\"state\":" + std::to_string(state) + "}";
        result.valid = true;
    } else if (name == "Turn_Off_LEDs" || name == "Turn_Off_LED") {
        result.method = "POST";
        result.path = "/api/services/Turn_Off_LEDs";
        result.valid = true;
    }

    return result;
}

} // anonymous namespace

IdeExecutionResult execute_ide_rule(const std::string& rule, const std::string& host, int port) {
    IdeExecutionResult result;

    // ------------------------------------------------------------------------
    // CASE 1: ORDER-BASED RELATIONSHIP (RUN A THEN B)
    // "Service B may run only after service A runs successfully to completion."
    // ------------------------------------------------------------------------
    std::regex order_regex(R"(RUN\s+(.+?)\s+THEN\s+(.+))", std::regex_constants::icase);
    std::smatch order_match;

    if (std::regex_match(rule, order_match, order_regex)) {
        result.relationship_type = "Order-based (Sequential)";
        std::string call_a_str = order_match[1].str();
        std::string call_b_str = order_match[2].str();

        result.logs.push_back("[STEP 5 ORCHESTRATOR] Order-based Relationship: '" + call_a_str + "' THEN '" + call_b_str + "'");

        ParsedCall call_a = parse_service_expression(call_a_str);
        if (!call_a.valid) {
            result.logs.push_back("[ERROR] Invalid Service A: " + call_a_str);
            return result;
        }

        // Invoke Service A over REST
        result.logs.push_back("[REST API CALL 1] " + call_a.method + " http://" + host + ":" + std::to_string(port) + call_a.path);
        HttpResponse resp_a = http_request(host, port, call_a.method, call_a.path, call_a.json_body);

        if (!resp_a.success) {
            result.logs.push_back("[ERROR] Service A failed with HTTP " + std::to_string(resp_a.status_code));
            return result;
        }

        result.logs.push_back("  -> Service A Response: " + resp_a.body);
        if (call_a.service_name == "Read_Distance") {
            result.sensor_value = extract_float(resp_a.body, "value");
        }

        // Service A succeeded to completion -> Now execute Service B
        ParsedCall call_b = parse_service_expression(call_b_str);
        if (!call_b.valid) {
            result.logs.push_back("[ERROR] Invalid Service B: " + call_b_str);
            return result;
        }

        result.logs.push_back("[REST API CALL 2] " + call_b.method + " http://" + host + ":" + std::to_string(port) + call_b.path + " " + call_b.json_body);
        HttpResponse resp_b = http_request(host, port, call_b.method, call_b.path, call_b.json_body);

        if (!resp_b.success) {
            result.logs.push_back("[ERROR] Service B failed with HTTP " + std::to_string(resp_b.status_code));
            return result;
        }

        result.logs.push_back("  -> Service B Response: " + resp_b.body);
        result.logs.push_back("[STEP 6 RESULTS] Application executed successfully!");
        result.success = true;
        return result;
    }

    // ------------------------------------------------------------------------
    // CASE 2: CONDITION-BASED RELATIONSHIP (IF A < threshold DO B [ELSE DO C])
    // "Service B runs conditionally based on a specific outcome resulting from running Service A."
    // ------------------------------------------------------------------------
    std::regex cond_regex(
        R"(IF\s+(.+?)\s*(<=|>=|==|!=|<|>)\s*([0-9.]+)\s+DO\s+(.+?)(?:\s+ELSE\s+DO\s+(.+))?)",
        std::regex_constants::icase
    );
    std::smatch cond_match;

    if (std::regex_match(rule, cond_match, cond_regex)) {
        result.relationship_type = "Condition-based";
        std::string cond_call_str = cond_match[1].str();
        std::string op_str        = cond_match[2].str();
        float threshold           = std::stof(cond_match[3].str());
        std::string do_call_str   = cond_match[4].str();
        std::string else_call_str = cond_match[5].matched ? cond_match[5].str() : "";

        result.logs.push_back("[STEP 5 ORCHESTRATOR] Condition-based Relationship: IF (" + cond_call_str + " " + op_str + " " + std::to_string(threshold) + ")");

        ParsedCall call_sensor = parse_service_expression(cond_call_str);
        if (!call_sensor.valid) {
            result.logs.push_back("[ERROR] Invalid Condition Service: " + cond_call_str);
            return result;
        }

        // Query sensor value via REST
        result.logs.push_back("[REST API CALL 1] " + call_sensor.method + " http://" + host + ":" + std::to_string(port) + call_sensor.path);
        HttpResponse sensor_resp = http_request(host, port, call_sensor.method, call_sensor.path);

        if (!sensor_resp.success) {
            result.logs.push_back("[ERROR] Sensor service failed with HTTP " + std::to_string(sensor_resp.status_code));
            return result;
        }

        float sensor_val = extract_float(sensor_resp.body, "value", -1.0f);
        result.sensor_value = sensor_val;
        result.logs.push_back("  -> Sensor Outcome: " + std::to_string(sensor_val) + " cm");

        // Evaluate condition
        bool condition_met = false;
        if (sensor_val >= 0.0f) {
            if (op_str == "<") condition_met = (sensor_val < threshold);
            else if (op_str == "<=") condition_met = (sensor_val <= threshold);
            else if (op_str == ">") condition_met = (sensor_val > threshold);
            else if (op_str == ">=") condition_met = (sensor_val >= threshold);
            else if (op_str == "==") condition_met = (std::abs(sensor_val - threshold) < 0.1f);
            else if (op_str == "!=") condition_met = (std::abs(sensor_val - threshold) >= 0.1f);
        }

        result.logs.push_back("  -> Condition (" + std::to_string(sensor_val) + " " + op_str + " " + std::to_string(threshold) + ") -> " + (condition_met ? "TRUE" : "FALSE"));

        std::string target_call_str = "";
        if (condition_met) {
            target_call_str = do_call_str;
            result.logs.push_back("  -> [Branch Selected] Executing DO action: " + do_call_str);
        } else if (!else_call_str.empty()) {
            target_call_str = else_call_str;
            result.logs.push_back("  -> [Branch Selected] Executing ELSE DO action: " + else_call_str);
        } else {
            result.logs.push_back("  -> Condition false and no ELSE branch defined: No action.");
            result.success = true;
            return result;
        }

        ParsedCall target_call = parse_service_expression(target_call_str);
        if (!target_call.valid) {
            result.logs.push_back("[ERROR] Invalid Target Action: " + target_call_str);
            return result;
        }

        result.logs.push_back("[REST API CALL 2] " + target_call.method + " http://" + host + ":" + std::to_string(port) + target_call.path + " " + target_call.json_body);
        HttpResponse target_resp = http_request(host, port, target_call.method, target_call.path, target_call.json_body);

        if (!target_resp.success) {
            result.logs.push_back("[ERROR] Target action failed with HTTP " + std::to_string(target_resp.status_code));
            return result;
        }

        result.logs.push_back("  -> Actuator Response: " + target_resp.body);
        result.logs.push_back("[STEP 6 RESULTS] Application executed successfully!");
        result.success = true;
        return result;
    }

    // ------------------------------------------------------------------------
    // CASE 3: DIRECT SERVICE CALL (CALL ...)
    // ------------------------------------------------------------------------
    ParsedCall direct_call = parse_service_expression(rule);
    if (direct_call.valid) {
        result.relationship_type = "Direct Service Call";
        result.logs.push_back("[REST API CALL] " + direct_call.method + " http://" + host + ":" + std::to_string(port) + direct_call.path + " " + direct_call.json_body);
        HttpResponse direct_resp = http_request(host, port, direct_call.method, direct_call.path, direct_call.json_body);

        if (direct_resp.success) {
            result.logs.push_back("  -> Response: " + direct_resp.body);
            if (direct_call.service_name == "Read_Distance") {
                result.sensor_value = extract_float(direct_resp.body, "value");
            }
            result.success = true;
        } else {
            result.logs.push_back("[ERROR] Direct call failed with HTTP " + std::to_string(direct_resp.status_code));
        }
        return result;
    }

    result.logs.push_back("[SYNTAX ERROR] Rule syntax not recognized: " + rule);
    result.logs.push_back("  Examples:");
    result.logs.push_back("    RUN RPi_1.Read_Distance() THEN RPi_1.Set_LEDs(0, 1, 0)");
    result.logs.push_back("    IF RPi_1.Read_Distance() < 10.0 DO RPi_1.Set_LEDs(1, 0, 0) ELSE DO RPi_1.Set_LEDs(0, 0, 1)");
    return result;
}

void run_cli_ide(const std::string& host, int port, std::atomic<bool>* keep_running) {
    std::cout << "\n======================================================================\n";
    std::cout << "  STEP 4: TRIVIAL PROGRAMMING ENVIRONMENT (CLI IDE)\n";
    std::cout << "  Connected to Microservice Server at http://" << host << ":" << port << "\n";
    std::cout << "======================================================================\n";
    std::cout << "Supported Relationship Formats:\n";
    std::cout << "  1) Order-based:     RUN Service_A THEN Service_B\n";
    std::cout << "  2) Condition-based: IF Service_A < val DO Service_B ELSE DO Service_C\n";
    std::cout << "======================================================================\n";

    while (keep_running == nullptr || *keep_running) {
        std::cout << "\n[MINI-IDE MENU]:\n";
        std::cout << "  [1] Compose Order-based IoT App:\n";
        std::cout << "      RUN RPi_1.Read_Distance() THEN RPi_1.Set_LEDs(0, 1, 0)\n";
        std::cout << "  [2] Compose Condition-based IoT App (Proximity Alert):\n";
        std::cout << "      IF RPi_1.Read_Distance() < 10.0 DO RPi_1.Set_LEDs(1, 0, 0) ELSE DO RPi_1.Set_LEDs(0, 0, 1)\n";
        std::cout << "  [3] Run Smart Space Continuous Loop (polls condition every 500 ms)\n";
        std::cout << "  [4] Enter Custom IoT Application Rule\n";
        std::cout << "  [5] Turn Off All LEDs\n";
        std::cout << "  [0] Exit IDE\n";
        std::cout << "Select option [0-5]: " << std::flush;

        std::string choice_str;
        if (!std::getline(std::cin, choice_str)) break;
        if (choice_str.empty()) continue;

        char choice = choice_str[0];

        if (choice == '0') {
            std::cout << "[IDE] Exiting Trivial IDE...\n";
            break;
        } else if (choice == '1') {
            std::string rule = "RUN RPi_1.Read_Distance() THEN RPi_1.Set_LEDs(0, 1, 0)";
            std::cout << "\n>>> Executing Order-based Application:\n" << rule << "\n";
            auto res = execute_ide_rule(rule, host, port);
            for (const auto& log : res.logs) std::cout << "  " << log << "\n";
        } else if (choice == '2') {
            std::string rule = "IF RPi_1.Read_Distance() < 10.0 DO RPi_1.Set_LEDs(1, 0, 0) ELSE DO RPi_1.Set_LEDs(0, 0, 1)";
            std::cout << "\n>>> Executing Condition-based Application:\n" << rule << "\n";
            auto res = execute_ide_rule(rule, host, port);
            for (const auto& log : res.logs) std::cout << "  " << log << "\n";
        } else if (choice == '3') {
            std::string rule = "IF RPi_1.Read_Distance() < 10.0 DO RPi_1.Set_LEDs(1, 0, 0) ELSE DO RPi_1.Set_LEDs(0, 0, 1)";
            std::cout << "\n>>> Starting Continuous Smart Space Loop (Press Enter to stop):\n";
            std::atomic<bool> loop_active(true);
            std::thread loop_thread([&]() {
                int cycle = 1;
                while (loop_active && (keep_running == nullptr || *keep_running)) {
                    auto res = execute_ide_rule(rule, host, port);
                    std::cout << "\r[Loop #" << cycle++ << "] Dist: " 
                              << std::fixed << std::setprecision(1) << std::setw(5) << res.sensor_value 
                              << " cm | " << (res.sensor_value < 10.0f && res.sensor_value >= 0.0f ? "[ALERT: RED ON]  " : "[SAFE: GREEN ON] ") 
                              << std::flush;
                    std::this_thread::sleep_for(std::chrono::milliseconds(500));
                }
            });
            std::string stop_input;
            std::getline(std::cin, stop_input);
            loop_active = false;
            if (loop_thread.joinable()) loop_thread.join();
            execute_ide_rule("RPi_1.Turn_Off_LEDs()", host, port);
            std::cout << "\n[Loop Stopped - LEDs turned off]\n";
        } else if (choice == '4') {
            std::cout << "Enter rule: " << std::flush;
            std::string custom_rule;
            if (std::getline(std::cin, custom_rule) && !custom_rule.empty()) {
                std::cout << "\n>>> Executing Custom IoT Application:\n" << custom_rule << "\n";
                auto res = execute_ide_rule(custom_rule, host, port);
                for (const auto& log : res.logs) std::cout << "  " << log << "\n";
            }
        } else if (choice == '5') {
            std::string rule = "RPi_1.Turn_Off_LEDs()";
            auto res = execute_ide_rule(rule, host, port);
            for (const auto& log : res.logs) std::cout << "  " << log << "\n";
        }
    }
}
