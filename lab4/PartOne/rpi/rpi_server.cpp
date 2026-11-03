#include "rpi_server.hpp"
#include <iostream>
#include <sstream>
#include <string>
#include <cstring>
#include <vector>
#include <thread>
#include <chrono>
#include <sys/types.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <unistd.h>
#include <fcntl.h>
#include <netdb.h>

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
        << "Connection: close\r\n"
        << "\r\n"
        << json_body;
    return oss.str();
}

int extract_param(const std::string& text, const std::string& key, int default_val = 0) {
    // Try JSON: "key": <val>
    std::string needle = "\"" + key + "\"";
    size_t pos = text.find(needle);
    if (pos != std::string::npos) {
        size_t colon = text.find(':', pos);
        if (colon != std::string::npos) {
            size_t start = text.find_first_of("0123456789-", colon);
            if (start != std::string::npos) {
                return std::stoi(text.substr(start));
            }
        }
    }
    // Try URL query: key=<val>
    needle = key + "=";
    pos = text.find(needle);
    if (pos != std::string::npos) {
        size_t start = pos + needle.size();
        return std::stoi(text.substr(start));
    }
    return default_val;
}

} // anonymous namespace

bool register_services_with_edge(const std::string& edge_ip, 
                                 int edge_port, 
                                 const std::string& rpi_id, 
                                 int rpi_port) {
    std::cout << "[REGISTRATION] Connecting to Edge device at " << edge_ip << ":" << edge_port << "...\n";

    int sock = socket(AF_INET, SOCK_STREAM, 0);
    if (sock < 0) {
        std::cerr << "[REGISTRATION ERROR] Could not create socket!\n";
        return false;
    }

    struct sockaddr_in serv_addr;
    std::memset(&serv_addr, 0, sizeof(serv_addr));
    serv_addr.sin_family = AF_INET;
    serv_addr.sin_port = htons(edge_port);

    if (inet_pton(AF_INET, edge_ip.c_str(), &serv_addr.sin_addr) <= 0) {
        struct hostent* he = gethostbyname(edge_ip.c_str());
        if (he == nullptr) {
            std::cerr << "[REGISTRATION ERROR] Invalid address / hostname: " << edge_ip << "\n";
            close(sock);
            return false;
        }
        std::memcpy(&serv_addr.sin_addr, he->h_addr_list[0], he->h_length);
    }

    struct timeval timeout;
    timeout.tv_sec = 3;
    timeout.tv_usec = 0;
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
    setsockopt(sock, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout));

    if (connect(sock, (struct sockaddr*)&serv_addr, sizeof(serv_addr)) < 0) {
        std::cerr << "[REGISTRATION WARNING] Could not connect to Edge at " 
                  << edge_ip << ":" << edge_port << " (Ensure Edge server is running)\n";
        close(sock);
        return false;
    }

    // JSON payload describing the RPi and its service vectors for 3-LED + Sensor setup
    std::ostringstream json_payload;
    json_payload << "{\n"
                 << "  \"rpi_id\": \"" << rpi_id << "\",\n"
                 << "  \"port\": " << rpi_port << ",\n"
                 << "  \"services\": [\n"
                 << "    {\n"
                 << "      \"rpi_id\": \"" << rpi_id << "\",\n"
                 << "      \"name\": \"Read_Distance\",\n"
                 << "      \"num_inputs\": 0,\n"
                 << "      \"inputs\": \"none\",\n"
                 << "      \"type\": \"sensor\",\n"
                 << "      \"return_type\": \"float (cm)\"\n"
                 << "    },\n"
                 << "    {\n"
                 << "      \"rpi_id\": \"" << rpi_id << "\",\n"
                 << "      \"name\": \"Set_LEDs\",\n"
                 << "      \"num_inputs\": 3,\n"
                 << "      \"inputs\": \"red, yellow, green\",\n"
                 << "      \"type\": \"actuator\",\n"
                 << "      \"return_type\": \"void\"\n"
                 << "    },\n"
                 << "    {\n"
                 << "      \"rpi_id\": \"" << rpi_id << "\",\n"
                 << "      \"name\": \"Set_Red_LED\",\n"
                 << "      \"num_inputs\": 1,\n"
                 << "      \"inputs\": \"state\",\n"
                 << "      \"type\": \"actuator\",\n"
                 << "      \"return_type\": \"void\"\n"
                 << "    },\n"
                 << "    {\n"
                 << "      \"rpi_id\": \"" << rpi_id << "\",\n"
                 << "      \"name\": \"Set_Yellow_LED\",\n"
                 << "      \"num_inputs\": 1,\n"
                 << "      \"inputs\": \"state\",\n"
                 << "      \"type\": \"actuator\",\n"
                 << "      \"return_type\": \"void\"\n"
                 << "    },\n"
                 << "    {\n"
                 << "      \"rpi_id\": \"" << rpi_id << "\",\n"
                 << "      \"name\": \"Set_Green_LED\",\n"
                 << "      \"num_inputs\": 1,\n"
                 << "      \"inputs\": \"state\",\n"
                 << "      \"type\": \"actuator\",\n"
                 << "      \"return_type\": \"void\"\n"
                 << "    },\n"
                 << "    {\n"
                 << "      \"rpi_id\": \"" << rpi_id << "\",\n"
                 << "      \"name\": \"Turn_Off_LEDs\",\n"
                 << "      \"num_inputs\": 0,\n"
                 << "      \"inputs\": \"none\",\n"
                 << "      \"type\": \"actuator\",\n"
                 << "      \"return_type\": \"void\"\n"
                 << "    }\n"
                 << "  ]\n"
                 << "}";

    std::string body = json_payload.str();
    std::ostringstream request;
    request << "POST /api/register HTTP/1.1\r\n"
            << "Host: " << edge_ip << ":" << edge_port << "\r\n"
            << "Content-Type: application/json\r\n"
            << "Content-Length: " << body.size() << "\r\n"
            << "Connection: close\r\n\r\n"
            << body;

    if (!send_all(sock, request.str())) {
        std::cerr << "[REGISTRATION ERROR] Failed to send registration packet!\n";
        close(sock);
        return false;
    }

    char buffer[1024];
    ssize_t bytes_read = recv(sock, buffer, sizeof(buffer) - 1, 0);
    close(sock);

    if (bytes_read > 0) {
        buffer[bytes_read] = '\0';
        std::string response(buffer);
        if (response.find("200 OK") != std::string::npos || response.find("201 Created") != std::string::npos) {
            std::cout << "[REGISTRATION SUCCESS] 6 Service vectors successfully reported to Edge device!\n";
            std::cout << "  -> (" << rpi_id << ", Read_Distance, 0, none)\n";
            std::cout << "  -> (" << rpi_id << ", Set_LEDs, 3, red_yellow_green)\n";
            std::cout << "  -> (" << rpi_id << ", Set_Red_LED, 1, state)\n";
            std::cout << "  -> (" << rpi_id << ", Set_Yellow_LED, 1, state)\n";
            std::cout << "  -> (" << rpi_id << ", Set_Green_LED, 1, state)\n";
            std::cout << "  -> (" << rpi_id << ", Turn_Off_LEDs, 0, none)\n";
            return true;
        }
    }

    std::cerr << "[REGISTRATION WARNING] Edge returned non-OK response or closed connection.\n";
    return false;
}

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

    std::cout << "\n====================================================\n";
    std::cout << "  RPi REST Microservice Server listening on port " << port << "\n";
    std::cout << "====================================================\n";
    std::cout << "Available Endpoints:\n";
    std::cout << "  GET  /api/services\n";
    std::cout << "  GET  /api/services/Read_Distance\n";
    std::cout << "  POST /api/services/Set_LEDs        (Params: red, yellow, green)\n";
    std::cout << "  POST /api/services/Set_Red_LED     (Param:  state)\n";
    std::cout << "  POST /api/services/Set_Yellow_LED  (Param:  state)\n";
    std::cout << "  POST /api/services/Set_Green_LED   (Param:  state)\n";
    std::cout << "  POST /api/services/Turn_Off_LEDs\n";
    std::cout << "====================================================\n\n";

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
        // GET /api/services
        else if (path == "/" || path == "/api/services") {
            std::string body = "[\n"
                               "  {\"rpi_id\":\"RPi_1\",\"name\":\"Read_Distance\",\"num_inputs\":0,\"inputs\":\"none\",\"return_type\":\"float (cm)\"},\n"
                               "  {\"rpi_id\":\"RPi_1\",\"name\":\"Set_LEDs\",\"num_inputs\":3,\"inputs\":\"red, yellow, green\",\"return_type\":\"void\"},\n"
                               "  {\"rpi_id\":\"RPi_1\",\"name\":\"Set_Red_LED\",\"num_inputs\":1,\"inputs\":\"state\",\"return_type\":\"void\"},\n"
                               "  {\"rpi_id\":\"RPi_1\",\"name\":\"Set_Yellow_LED\",\"num_inputs\":1,\"inputs\":\"state\",\"return_type\":\"void\"},\n"
                               "  {\"rpi_id\":\"RPi_1\",\"name\":\"Set_Green_LED\",\"num_inputs\":1,\"inputs\":\"state\",\"return_type\":\"void\"},\n"
                               "  {\"rpi_id\":\"RPi_1\",\"name\":\"Turn_Off_LEDs\",\"num_inputs\":0,\"inputs\":\"none\",\"return_type\":\"void\"}\n"
                               "]";
            response = make_http_response(200, "OK", body);
        }
        // GET/POST Read_Distance
        else if (path.find("/api/services/Read_Distance") != std::string::npos) {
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
            std::cout << "[API CALL] Read_Distance -> " << distance << " cm\n";
        }
        // POST/GET Set_LEDs or Set_LED_Color (backward compatibility)
        else if (path.find("/api/services/Set_LEDs") != std::string::npos ||
                 path.find("/api/services/Set_LED_Color") != std::string::npos) {
            int red = extract_param(request_str, "red", extract_param(request_str, "r", 0));
            // Accept "yellow", "y", or fallback to 3rd param "b" from previous version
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
            std::cout << "[API CALL] Set_LEDs -> (Red=" << red << ", Yellow=" << yellow << ", Green=" << green << ")\n";
        }
        // POST/GET Set_Red_LED
        else if (path.find("/api/services/Set_Red_LED") != std::string::npos) {
            int state = extract_param(request_str, "state", 1);
            if (services.set_red) services.set_red(state);
            std::string body = "{\"rpi_id\":\"RPi_1\",\"service\":\"Set_Red_LED\",\"state\":" + std::to_string(state) + "}";
            response = make_http_response(200, "OK", body);
            std::cout << "[API CALL] Set_Red_LED -> " << state << "\n";
        }
        // POST/GET Set_Yellow_LED
        else if (path.find("/api/services/Set_Yellow_LED") != std::string::npos) {
            int state = extract_param(request_str, "state", 1);
            if (services.set_yellow) services.set_yellow(state);
            std::string body = "{\"rpi_id\":\"RPi_1\",\"service\":\"Set_Yellow_LED\",\"state\":" + std::to_string(state) + "}";
            response = make_http_response(200, "OK", body);
            std::cout << "[API CALL] Set_Yellow_LED -> " << state << "\n";
        }
        // POST/GET Set_Green_LED
        else if (path.find("/api/services/Set_Green_LED") != std::string::npos) {
            int state = extract_param(request_str, "state", 1);
            if (services.set_green) services.set_green(state);
            std::string body = "{\"rpi_id\":\"RPi_1\",\"service\":\"Set_Green_LED\",\"state\":" + std::to_string(state) + "}";
            response = make_http_response(200, "OK", body);
            std::cout << "[API CALL] Set_Green_LED -> " << state << "\n";
        }
        // POST/GET Turn_Off_LEDs or Turn_Off_LED
        else if (path.find("/api/services/Turn_Off_LED") != std::string::npos) {
            if (services.turn_off_all) {
                services.turn_off_all();
            }
            std::string body = "{\"rpi_id\":\"RPi_1\",\"service\":\"Turn_Off_LEDs\",\"status\":\"OK\"}";
            response = make_http_response(200, "OK", body);
            std::cout << "[API CALL] Turn_Off_LEDs\n";
        }
        else {
            std::string body = "{\"error\":\"Endpoint not found\",\"path\":\"" + path + "\"}";
            response = make_http_response(404, "Not Found", body);
        }

        send_all(client_fd, response);
        close(client_fd);
    }

    close(server_fd);
    std::cout << "[SERVER INFO] RPi REST server closed gracefully.\n";
}
