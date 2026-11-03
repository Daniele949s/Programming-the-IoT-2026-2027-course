#pragma once

#include <chrono>
#include <cstdint>

/**
 * @brief Driver C++ per sensore a ultrasuoni Freenove / HC-SR04
 * per Raspberry Pi tramite libreria wiringPi.
 */
class UltrasonicSensor {
public:
    /**
     * @brief Costruttore con pin BCM configurabili.
     * @param trig_pin Pin GPIO (BCM) collegato al Trigger del sensore (default: 5)
     * @param echo_pin Pin GPIO (BCM) collegato all'Echo del sensore (default: 6)
     */
    UltrasonicSensor(int trig_pin = 5, int echo_pin = 6);

    ~UltrasonicSensor();

    /**
     * @brief Inizializza wiringPi (con schema BCM) e imposta la direzione dei pin.
     * @return true se l'inizializzazione ha successo, false altrimenti.
     */
    bool init();

    /**
     * @brief Esegue una misurazione singola della distanza.
     * @return Distanza in centimetri, oppure un valore negativo (< 0) in caso di timeout o errore.
     */
    float get_distance_cm();

    /**
     * @brief Esegue una media su N campioni validi per ridurre il rumore.
     * @param samples Numero di campioni da acquisire (default: 5)
     * @param delay_ms Ritardo in millisecondi tra un campione e l'altro (default: 30 ms)
     * @return Distanza filtrata in centimetri, oppure valore negativo se non ci sono campioni validi.
     */
    float get_filtered_distance_cm(int samples = 5, int delay_ms = 30);

    /**
     * @brief Imposta la temperatura ambientale per compensare la velocità del suono.
     * Formula: v = 331.3 + 0.606 * T (°C)
     * @param celsius Temperatura in gradi Celsius (default di fabbrica: 20 °C)
     */
    void set_temperature(float celsius);

    int get_trig_pin() const { return m_trig_pin; }
    int get_echo_pin() const { return m_echo_pin; }

private:
    int m_trig_pin;
    int m_echo_pin;
    float m_sound_speed_mps; // Velocità del suono in metri al secondo

    // Timeout massimo per evitare deadlock (50 ms copre ampiamente il timeout interno dell'HC-SR04 di ~38 ms)
    static constexpr uint32_t TIMEOUT_US = 50000;
};
