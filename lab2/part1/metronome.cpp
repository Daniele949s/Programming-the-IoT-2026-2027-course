#include "metronome.hpp"
#include <iostream>
#include <ostream>
#include <chrono>
#include <string>
using std::cout;
using std::endl;


int get_current_ms(){
    auto now=std::chrono::steady_clock::now();
    return std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()).count();
}

metronome::metronome()
    : m_timing(false),
      m_beat_count(0),
      m_current_bpm(0),
      m_min_bpm(0),
      m_max_bpm(0),
      m_last_tap_ms(0)
{
    for (int i = 0; i < beat_samples; ++i) {
        m_beats[i] = 0;
    }
}

metronome::~metronome() {}


void metronome::switch_mode(){
    if(m_timing)
        stop_timing();
    else
        start_timing();
}

void metronome::start_timing() { //LEARNING mode
    m_timing = true;
    m_beat_count = 0; // reset values when starting timing
    m_last_tap_ms = 0;
    m_current_bpm = 0;
    for (int i = 0; i < beat_samples; ++i) {
        m_beats[i] = 0;
    }

    std::cout << "THREAD: bpm."<< m_current_bpm << std::endl;
}

void metronome::stop_timing() {
    m_timing = false;
    
    // In PLAY mode we can calculate BMP value
    if (m_beat_count >= beat_samples) {
        int total_ms = 0;
        
        // Somma tutti i delta registrati nell'array
        for (int i = 0; i < beat_samples; ++i) {
            total_ms += m_beats[i];
        }
        
        // Calcola la media degli intervalli
        int average_ms = total_ms / beat_samples;
        
        // Evita divisioni per zero
        if (average_ms > 0) {
            // Formula: BPM = 60000 ms / intervallo_medio_ms
            int new_bpm = 60000 / average_ms;
            set_bpm(new_bpm); // Usiamo il metodo set_bpm per aggiornare anche min/max
        }
    }
}

void metronome::tap() {
    if (!m_timing) return; // Ignore it if we are not in learning mode
    std::cout << "METRONOME: registered rising edge TAP." << std::endl;

    int current_ms = get_current_ms();

    // If is the first tap, just record the time and return
    // Is impossible to calculate a delta yet
    if (m_last_tap_ms == 0) {
        m_last_tap_ms = current_ms;
        std::cout << "METRONOME: tap number: "<< m_beat_count << "/" <<beat_samples << std::endl;
        return; 
    }

    // Calculate the time difference between the current tap and the previous one
    int delta_ms = current_ms - m_last_tap_ms;
    
    // Save the current tap for the next delta calculation
    m_last_tap_ms = current_ms;

    // Shift register right
    for (int i = beat_samples -1 ; i > 0; i--) {
        m_beats[i] = m_beats[i - 1];
    }

    // Insert the new delta at the end of array
    m_beats[0] = delta_ms;

    // Increase the count of recorded beats, not exceeding the maximux allowed
    if (m_beat_count < beat_samples) {
        m_beat_count++;
    }
    std::cout << "METRONOME: tap number: "<< m_beat_count << "/" <<beat_samples << std::endl;

}

void metronome::set_bpm(int new_bpm) {
    m_current_bpm = new_bpm;

    if (new_bpm > 0) {
        // Update maximum 
        if (new_bpm > m_max_bpm) {
            m_max_bpm = new_bpm;
        }
        
        // Update minimum
        if (m_min_bpm == 0 || new_bpm < m_min_bpm) {
            m_min_bpm = new_bpm;
        }
    }
}


int metronome::get_min(){
    return m_min_bpm;
}


int metronome::get_max(){
    return m_max_bpm;
}

int metronome::get_bpm(){
    return m_current_bpm;
}

std::string metronome::get_mode(){
    if(m_timing)
        return "learn";
    else
        return "play";
}

void metronome::reset_min() {
    m_min_bpm = 0;
}

void metronome::reset_max() {
    m_max_bpm = 0;
}
