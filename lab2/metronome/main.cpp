#include <chrono>
#include <thread>
using namespace std::chrono_literals;

#include <cpprest/http_msg.h>
#include <wiringPi.h>

#include "metronome.hpp"
#include "rest.hpp"
#include <string>

// ** Remember to update these numbers to your personal setup. **
#define BTN_bpm 21
#define BTN_MODE 22

#define LED_GREEN 25
#define LED_RED 26


metronome my_metronome;
// Mark as volatile to ensure it works multi-threaded.
volatile bool btn_mode_pressed = false;
volatile bool btn_tap_pressed = false;
volatile bool last_mode = false;
volatile bool last_tap = false;
volatile std::string mode="";

// Run an additional loop separate from the main one.
// in teoria va modificato in modo che utilizzi i bpm nella sleep
void blink() {
	bool on = false;
	bpm=my_metronome.get_bpm();
	mode=my_metronome.get_mode();
	while(true){
		if(mode == "play"){
			if (bpm==0){
				digitalWrite(LED_GREEN,LOW);
			}
			else{
				// Calcolo del periodo: 60000 ms diviso i battiti per minuto
				auto period = std::chrono::milliseconds(60000 / bpm);
				auto pulse  = std::chrono::milliseconds(50); // Durata del "tic" visivo
			}
			digitalWrite(LED_GREEN, HIGH);
			std::this_thread::sleep_for(pulse);
			digitalWrite(LED_GREEN, LOW);
			std::this_thread::sleep_for(period-pulse);
		}
	}
}


// This program shows an example of input/output with GPIO, along with
// a dummy REST service.
// ** You will have to replace this with your metronome logic, but the
//    structure of this program is very relevant to what you need. **
int main() {
	wiringPiSetupGpio();

	// Set up the directions of the pins.
	// Be careful here, an input pin set as an output could burn out.
	pinMode(LED_GREEN, OUTPUT);
    pinMode(LED_RED, OUTPUT);
    pinMode(BTN_bpm, INPUT);
    pinMode(BTN_MODE, INPUT);
	
	

	// Configure the rest services after setting up the pins,
	// but before we start using them.
	// ** You should replace these with the BPM endpoints. **
	auto bpm_rest = rest::make_endpoint("/bpm/");

	// GET
	bpm_rest.support(web::http::methods::GET, [](web::http::http_request msg) {
		web::json::value response = web::json::value::object(); //inizializza oggetto JSON per la risposta
		response[U("bpm")] = web::json::value::number(metronome.get_bpm()); // mette nella risposta il valore di bpm, U serve per la codifica Unicode
		msg.reply(web::http::status_codes::OK, response);
	});;

	// PUT
	bpm_rest.support(web::http::methods::PUT, [](web::http::http_request msg) {
		msg.extract_json().then([](web::json::value body) {
			if (body.has_field(U("bpm"))){
				int new_bpm = body[U("bpm")].as_integer();
				metronome.set_bpm(new_bpm); // Modifica lo stato interno del metronomo
				msg.reply(web::http::status_codes::OK);
			} else {
				// Se il JSON non contiene il campo "bpm", restituisce errore
				msg.reply(web::http::status_codes::BadRequest);
			}
		}).wait();
	});;

	auto bpm_min = rest::make_endpoint("/bpm/min");
	// GET
	bpm_min.support(web::http::methods::GET, [](web::http::http_request msg) {
		web::json::value response = web::json::value::object(); //inizializza oggetto JSON per la risposta
		response[U("min")] = web::json::value::number(metronome.get_min()); // mette nella risposta il valore di bpm, U serve per la codifica Unicode
		msg.reply(web::http::status_codes::OK, response);
	});;

	// DEL
	bpm_min.support(web::http::methods::DEL, [](web::http::http_request msg) {
		metronome.reset_min();
		msg.reply(web::http::status_codes::OK);
	});;


	auto bpm_max = rest::make_endpoint("/bpm/max");
	// GET
	bpm_max.support(web::http::methods::GET, [](web::http::http_request msg) {
		web::json::value response = web::json::value::object(); //inizializza oggetto JSON per la risposta
		response[U("max")] = web::json::value::number(metronome.get_max()); // mette nella risposta il valore di bpm, U serve per la codifica Unicode
		msg.reply(web::http::status_codes::OK, response);
	});;

	// DEL
	bpm_max.support(web::http::methods::DEL, [](web::http::http_request msg) {
		metronome.reset_max();
		msg.reply(web::http::status_codes::OK);
	});;

	// // Start the endpoints in sequence.
	bpm_rest.open().wait();
	bpm_min.open().wait();
	bpm_max.open().wait();

	std::cout << "Server REST avviato sulla porta 8080." << std::endl;	
	

	// // Use a separate thread for the blinking.
	// // This way we do not have to worry about any delays
	// // caused by polling the button state / etc.
	std::thread blink_thread(blink);
	blink_thread.detach();

	// mode=["play","learn"];
	last_mode=false;
	// ** This loop manages reading button state. **
	while (true) {

		// Monitor mode
		btn_mode_pressed = (digitalRead(BTN_MODE) == HIGH);
		if(btn_mode_pressed && last_mode==false){
			std::cout << "registered rising edge MODE." << std::endl;
			my_metronome.switch_mode();
		}
		last_mode=btn_mode_pressed;

		btm_tap_pressed = (digitaRead(BTN_bpm) == HIGH);
		if(btn_tap)

		// Monitor tap bpm
		btn_tap_pressed = (digitalRead(BTN_bpm) == HIGH);
		if(btn_tap_pressed && last_tap==false){
			std::cout << "registered rising edge TAP." << std::endl;
			my_metronome.tap();
			digitalWrite(LED_RED, HIGH);
			std::this_thread::sleep_for(10ms);
			digitalWrite(LED_RED, LOW);
		}	
		last_tap=btn_tap_pressed;

		std::this_thread::sleep_for(30ms);
	}

	return 0;
}
