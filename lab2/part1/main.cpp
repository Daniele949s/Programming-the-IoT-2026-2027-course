#include <chrono>
#include <thread>
using namespace std::chrono_literals;

#include <cpprest/http_msg.h>
#include <wiringPi.h>

#include "metronome.hpp"
#include "rest.hpp"
#include <string>

// ** Remember to update these numbers to your personal setup. **
#define BTN_bpm 26
#define BTN_MODE 21

#define LED_GREEN 24
#define LED_RED 25


metronome my_metronome; // Global instance of the metronome class;

// Mark as volatile to ensure it works multi-threaded.
volatile bool btn_mode_pressed = false;
volatile bool btn_tap_pressed = false;
volatile bool last_mode = false;
volatile bool last_tap = false;
std::string mode="";

// Run an additional loop separate from the main one.
// !!!! in teoria va modificato in modo che utilizzi i bpm nella sleep
void blink() {
	bool on = false;
	std::chrono::milliseconds period;
	auto pulse = std::chrono::milliseconds(50);;
	int bpm = 0;

	

	while(true){
		mode=my_metronome.get_mode();
		// std::cout << "THREAD: dentro while blink." << std::endl;
		if(mode == "play"){
			bpm=my_metronome.get_bpm();
			// std::cout << "THREAD: bpm."<< bpm << std::endl;
			
			
			if (bpm==0){
				digitalWrite(LED_GREEN,LOW);
				// std::cout << "THREAD: bpm=0."<< bpm << std::endl;
				std::this_thread::sleep_for(50ms);
				continue;
			}
			else{
				// Calculated the blinking period: 60000 ms devided by the BPM
				period = std::chrono::milliseconds(60000 / bpm);
			}
			digitalWrite(LED_GREEN, HIGH);
			std::this_thread::sleep_for(pulse); //duration of the pulse
			digitalWrite(LED_GREEN, LOW);
			std::this_thread::sleep_for(period-pulse);
		} else {
			digitalWrite(LED_GREEN, LOW);
            std::this_thread::sleep_for(50ms);
		}
	}
}

void reply_cors(web::http::http_request msg, web::http::status_code status, web::json::value body = web::json::value::null()) {
	web::http::http_response response(status);
	response.headers().add("Access-Control-Allow-Origin", "*");
	response.headers().add("Access-Control-Allow-Methods", "GET, PUT, DELETE, OPTIONS");
	response.headers().add("Access-Control-Allow-Headers", "Content-Type");
	if (!body.is_null()) {
		response.set_body(body);
	}
	msg.reply(response);
}

int main() {
	wiringPiSetupGpio();

	// Set up the directions of the pins.
	// Be careful here, an input pin set as an output could burn out.
	pinMode(LED_GREEN, OUTPUT);
    pinMode(LED_RED, OUTPUT);
    pinMode(BTN_bpm, INPUT);
    pinMode(BTN_MODE, INPUT);
	
	std::cout << "MAIN: setup pinMode completed." << std::endl;	


	// /bpm/ endpoint: {GET, PUT}
	auto bpm_rest = rest::make_endpoint("/bpm/");

	// GET
	bpm_rest.support(web::http::methods::GET, [](web::http::http_request msg) {
		// std::cout << "REST: GET BPM ." << std::endl;	
		web::json::value response = web::json::value::object(); //initialize JSON object for response
		response[U("bpm")] = web::json::value::number(my_metronome.get_bpm()); // put in the JSON response the value of bpm, U() is used for Unicode encoding
		reply_cors(msg, web::http::status_codes::OK, response);
	});;

	// PUT
	bpm_rest.support(web::http::methods::PUT, [](web::http::http_request msg) {
		msg.extract_json().then([&msg](web::json::value body) {
			if (body.has_field(U("bpm"))){
				int new_bpm = body[U("bpm")].as_integer();
				std::cout << "REST: PUT BPM: "<< new_bpm << " ." << std::endl;	
				my_metronome.set_bpm(new_bpm); // Modifica lo stato interno del metronomo
				reply_cors(msg, web::http::status_codes::OK);
			} else {
				// Se il JSON non contiene il campo "bpm", restituisce errore
				reply_cors(msg, web::http::status_codes::BadRequest);
			}
		}).wait();
	});;

	// /bpm/min endpoint: {GET, DEL}
	auto bpm_min = rest::make_endpoint("/bpm/min");
	
	// GET
	bpm_min.support(web::http::methods::GET, [](web::http::http_request msg) {
		// std::cout << "REST: GET MIN." << std::endl;	
		web::json::value response = web::json::value::object(); //initialize JSON object for response
		response[U("min")] = web::json::value::number(my_metronome.get_min()); // put in the JSON response the value of bpm, U() is used for Unicode encoding
		reply_cors(msg, web::http::status_codes::OK, response);
	});;

	// DEL
	bpm_min.support(web::http::methods::DEL, [](web::http::http_request msg) {
		std::cout << "REST: DELETE MIN ." << std::endl;	
		my_metronome.reset_min();
		reply_cors(msg, web::http::status_codes::OK);
	});;

	// /bpm/max endpoint: {GET, DEL}
	auto bpm_max = rest::make_endpoint("/bpm/max");

	// GET
	bpm_max.support(web::http::methods::GET, [](web::http::http_request msg) {
		// std::cout << "REST: GET MAX ." << std::endl;	
		web::json::value response = web::json::value::object(); //initialize JSON object for response
		response[U("max")] = web::json::value::number(my_metronome.get_max()); // put in the JSON response the value of bpm, U() is used for Unicode encoding
		reply_cors(msg, web::http::status_codes::OK, response);
	});;

	// DEL
	bpm_max.support(web::http::methods::DEL, [](web::http::http_request msg) {
		std::cout << "REST: DELETE MAX ." << std::endl;	
		my_metronome.reset_max();
		reply_cors(msg, web::http::status_codes::OK);
	});;

	//Starting the endpoints in sequence.
	bpm_rest.open().wait();
	bpm_min.open().wait();
	bpm_max.open().wait();
	std::cout << "MAIN: endpoints setup completed." << std::endl;	

	std::cout << "MAIN: REST service started on port: 8080." << std::endl;	
	
	std::thread blink_thread(blink);
	blink_thread.detach();

	last_mode=false;

	// ** This loop manages reading button state. **
	while (true) {

		// Monitor MODE button
		btn_mode_pressed = (digitalRead(BTN_MODE) == HIGH);
		if(btn_mode_pressed && last_mode==false){
			std::cout << "MAIN: registered rising edge MODE;\n switch mode\n" << std::endl;
			my_metronome.switch_mode();
			mode=my_metronome.get_mode();
			std::cout << "MAIN: MODE = " << mode << std::endl;

			if(my_metronome.get_mode() == "learn"){
				std::cout << "\n------------------START LEARNING-------------." << std::endl;
			}
			else {
				std::cout << "\n------------------START PLAYING-------------." << std::endl;
				auto bpm=my_metronome.get_bpm();
				std::cout << "MAIN: bpm = "<< bpm << std::endl;
			}
		}
		last_mode=btn_mode_pressed;

		// Monitor bpm TAP button only in LEARNING MODE		
		if(my_metronome.get_mode() == "learn"){
			btn_tap_pressed = (digitalRead(BTN_bpm) == HIGH);
			if(btn_tap_pressed && last_tap==false){
				my_metronome.tap();
				digitalWrite(LED_RED, HIGH);
				std::this_thread::sleep_for(20ms);
				digitalWrite(LED_RED, LOW);
			}
			last_tap=btn_tap_pressed;
		}	
		std::this_thread::sleep_for(30ms);
	}

	return 0;
}
