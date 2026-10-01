#include "metronome.hpp"
#include <chrono>
#include <string>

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
    
}

void metronome::start_timing() {
    m_timing = true;
    m_beat_count = 0; // Azzera i campioni per una nuova misurazione
    m_last_tap_ms = 0;
    for (int i = 0; i < beat_samples; ++i) {
        m_beats[i] = 0;
    }
}

void metronome::stop_timing() {
    m_timing = false;
    
    // Quando usciamo dal learn mode, se abbiamo abbastanza campioni calcoliamo il BPM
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
    if (!m_timing) return; // Sicurezza: se non siamo in learn mode, ignora.

    int current_ms = get_current_ms();

    // Se è il primo tap in assoluto, registriamo solo il tempo e usciamo
    // (non possiamo ancora calcolare un delta)
    if (m_last_tap_ms == 0) {
        m_last_tap_ms = current_ms;
        return; 
    }

    // 1. Calcola la differenza di tempo dall'ultimo tap
    int delta_ms = current_ms - m_last_tap_ms;
    
    // 2. Registra questo istante come "ultimo tap" per la prossima volta
    m_last_tap_ms = current_ms;

    // 3. Shift Register: sposta tutti i vecchi valori verso sinistra di una posizione
    // Esempio con 3 samples: beats[0] = beats[1], beats[1] = beats[2]
    for (int i = 0; i < beat_samples - 1; ++i) {
        m_beats[i] = m_beats[i + 1];
    }

    // 4. Inserisci il nuovo delta nell'ultima posizione disponibile
    m_beats[beat_samples - 1] = delta_ms;

    // 5. Incrementa il contatore dei tap (fino a un massimo pari alla dimensione dell'array)
    if (m_beat_count < beat_samples) {
        m_beat_count++;
    }
}

// ---------------------------------------------------------
// IMPOSTAZIONE MANUALE (DA REST API O DA STOP_TIMING)
// ---------------------------------------------------------
void metronome::set_bpm(int new_bpm) {
    m_current_bpm = new_bpm;

    if (new_bpm > 0) {
        // Aggiorna il massimo
        if (new_bpm > m_max_bpm) {
            m_max_bpm = new_bpm;
        }
        
        // Aggiorna il minimo (gestendo il caso in cui sia ancora a 0, cioè "non settato")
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
    if(m_timing){
        return "learn";
    }
    else
        return "play";
}
