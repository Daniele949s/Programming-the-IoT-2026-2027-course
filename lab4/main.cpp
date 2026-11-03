#include <iostream>
#include <iomanip>
#include <chrono>
#include <thread>
#include <csignal>
#include <atomic>
#include <wiringPi.h>
#include "ultrasonic.hpp"

// ============================================================================
// CONFIGURAZIONE HARDWARE (Numerazione GPIO BCM)
// ============================================================================
constexpr int PIN_TRIG      = 5;  // GPIO 5 (Pin fisico 29) - Sensore Ultrasuoni
constexpr int PIN_ECHO      = 6;  // GPIO 6 (Pin fisico 31) - Sensore Ultrasuoni
constexpr int PIN_LED_RED   = 17; // GPIO 17 (Pin fisico 11) - Canale Rosso RGB
constexpr int PIN_LED_GREEN = 18; // GPIO 18 (Pin fisico 12) - Canale Verde RGB
constexpr int PIN_LED_BLUE  = 27; // GPIO 27 (Pin fisico 13) - Canale Blu RGB

// false = Catodo comune (GND), true = Anodo comune (3.3V)
constexpr bool COMMON_ANODE = false;

// Istanza globale del sensore
static UltrasonicSensor g_sensor(PIN_TRIG, PIN_ECHO);
static std::atomic<bool> g_keep_running(true);

// ============================================================================
// PARTE 1 - STEP 2: IMPLEMENTAZIONE DEI SERVIZI COME FUNZIONI INDIPENDENTI
// Le funzioni sono completamente disaccoppiate: nessuna logica le lega qui!
// ============================================================================

/**
 * @brief SERVIZIO 1 (Sensore): Misura e restituisce la distanza corrente.
 * 
 * Vettore del servizio riportato all'Edge:
 * (RPi_1, Read_Distance, 0, none)
 * 
 * @return float Distanza in cm (oppure valore negativo in caso di errore/timeout)
 */
float service_read_distance() {
    return g_sensor.get_distance_cm();
}

/**
 * @brief SERVIZIO 2 (Attuatore): Imposta lo stato del LED RGB.
 * 
 * Vettore del servizio riportato all'Edge:
 * (RPi_1, Set_LED_Color, 3, r_g_b)
 * 
 * @param r Livello del canale Rosso (1 = acceso, 0 = spento)
 * @param g Livello del canale Verde (1 = acceso, 0 = spento)
 * @param b Livello del canale Blu   (1 = acceso, 0 = spento)
 */
void service_set_led_color(int r, int g, int b) {
    if (COMMON_ANODE) {
        digitalWrite(PIN_LED_RED,   (r > 0) ? LOW : HIGH);
        digitalWrite(PIN_LED_GREEN, (g > 0) ? LOW : HIGH);
        digitalWrite(PIN_LED_BLUE,  (b > 0) ? LOW : HIGH);
    } else {
        digitalWrite(PIN_LED_RED,   (r > 0) ? HIGH : LOW);
        digitalWrite(PIN_LED_GREEN, (g > 0) ? HIGH : LOW);
        digitalWrite(PIN_LED_BLUE,  (b > 0) ? HIGH : LOW);
    }
}

/**
 * @brief Servizio ausiliario per spegnere tutti i canali del LED.
 */
void service_turn_off_led() {
    service_set_led_color(0, 0, 0);
}

// ============================================================================
// GESTIONE SEGNALI E INIZIALIZZAZIONE
// ============================================================================
void signal_handler(int signum) {
    (void)signum;
    g_keep_running = false;
    service_turn_off_led();
    std::cout << "\n[INFO] Arresto del programma..." << std::endl;
}

bool init_hardware() {
    // Inizializza sensore ultrasuoni
    g_sensor.set_temperature(21.0f);
    if (!g_sensor.init()) {
        std::cerr << "[ERRORE] Inizializzazione sensore a ultrasuoni fallita!" << std::endl;
        return false;
    }

    // Inizializza pin GPIO del LED RGB
    pinMode(PIN_LED_RED, OUTPUT);
    pinMode(PIN_LED_GREEN, OUTPUT);
    pinMode(PIN_LED_BLUE, OUTPUT);
    service_turn_off_led();

    return true;
}

// ============================================================================
// MAIN: PROGRAMMA DI COLLAUDO DEI SINGOLI SERVIZI
// Dimostra che ciascun servizio funziona in modo autonomo (Step 2 - Test Step)
// ============================================================================
int main(int argc, char* argv[]) {
    (void)argc;
    (void)argv;

    std::signal(SIGINT, signal_handler);

    std::cout << "====================================================\n";
    std::cout << "  Lab 4 - Part One: IoT Physical Services (RPi)    \n";
    std::cout << "====================================================\n";
    std::cout << "Servizi esportati per l'Edge Layer:\n";
    std::cout << "  1. service_read_distance()        -> Ritorna float (cm)\n";
    std::cout << "  2. service_set_led_color(r, g, b) -> Accende canali RGB\n";
    std::cout << "  3. service_turn_off_led()         -> Spegne il LED\n";
    std::cout << "====================================================\n\n";

    if (!init_hardware()) {
        return 1;
    }

    std::cout << "[TEST FASE 1] Collaudo autonomo dell'Attuatore (LED RGB)...\n";
    std::cout << "  -> Accensione ROSSO (1, 0, 0)\n";
    service_set_led_color(1, 0, 0);
    std::this_thread::sleep_for(std::chrono::milliseconds(800));

    std::cout << "  -> Accensione VERDE (0, 1, 0)\n";
    service_set_led_color(0, 1, 0);
    std::this_thread::sleep_for(std::chrono::milliseconds(800));

    std::cout << "  -> Accensione BLU (0, 0, 1)\n";
    service_set_led_color(0, 0, 1);
    std::this_thread::sleep_for(std::chrono::milliseconds(800));

    std::cout << "  -> Spegnimento LED\n";
    service_turn_off_led();
    std::cout << "[TEST FASE 1 COMPLETATO] Attuatore funzionante.\n\n";

    std::cout << "[TEST FASE 2] Collaudo autonomo del Sensore (Ultrasuoni)...\n";
    std::cout << "Lettura campioni da service_read_distance() (Ctrl+C per terminare):\n\n";

    while (g_keep_running) {
        // Invocazione isolata del solo servizio di lettura
        float distance = service_read_distance();

        if (distance > 0.0f) {
            std::cout << "\r[SERVICE CALL] service_read_distance() = " 
                      << std::fixed << std::setprecision(1) << std::setw(5) << distance << " cm    " << std::flush;
        } else {
            std::cout << "\r[SERVICE CALL] service_read_distance() = [Nessun ostacolo rilevato]     " << std::flush;
        }

        std::this_thread::sleep_for(std::chrono::milliseconds(250));
    }

    service_turn_off_led();
    std::cout << "\n[INFO] Servizi arrestati pulitamente.\n";
    return 0;
}
