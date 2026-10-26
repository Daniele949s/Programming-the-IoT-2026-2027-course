import time
import threading

class Metronome:
    BEAT_SAMPLES = 4

    def __init__(self):
        # Usiamo RLock (Reentrant Lock) così un metodo che detiene il lock
        # può chiamare tranquillamente un altro metodo della stessa classe senza deadlock
        self._lock = threading.RLock()
        self._timing = False  # False = "play", True = "learn"
        self._beats = [0] * self.BEAT_SAMPLES
        self._beat_count = 0  # Numero di intervalli registrati
        self._current_bpm = 0
        self._min_bpm = 0
        self._max_bpm = 0
        self._last_tap_ms = 0

    def get_mode(self) -> str:
        """Restituisce 'learn' o 'play'."""
        with self._lock:
            return "learn" if self._timing else "play"

    def is_timing(self) -> bool:
        """Restituisce True se il metronomo è in modalità di apprendimento (learn)."""
        with self._lock:
            return self._timing

    def switch_mode(self):
        """Alterna tra modalità play e learn."""
        with self._lock:
            if self._timing:
                self.stop_timing()
            else:
                self.start_timing()

    def start_timing(self):
        """Avvia la modalità di apprendimento (LEARN)."""
        with self._lock:
            self._timing = True
            self._beat_count = 0
            self._last_tap_ms = 0
            self._beats = [0] * self.BEAT_SAMPLES
            print(f"THREAD: started learn mode, current bpm is {self._current_bpm}")

    def stop_timing(self):
        """Termina la modalità learn (torna in PLAY) e calcola il nuovo BPM."""
        with self._lock:
            self._timing = False
            # Almeno 4 tap sono necessari (definiscono almeno 3 intervalli temporali)
            if self._beat_count >= 3:
                samples = min(self._beat_count, self.BEAT_SAMPLES)
                total_ms = sum(self._beats[:samples])
                average_ms = total_ms // samples
                if average_ms > 0:
                    new_bpm = 60000 // average_ms
                    self.set_bpm(new_bpm)

    def tap(self):
        """Registra la pressione del pulsante tap durante la modalità learn."""
        with self._lock:
            if not self._timing:
                return

            print("METRONOME: registered rising edge TAP.")
            now_ms = int(time.time() * 1000)

            # Primo tap: memorizza solo il timestamp di inizio
            if self._last_tap_ms == 0:
                self._last_tap_ms = now_ms
                print(f"METRONOME: tap number: 0/{self.BEAT_SAMPLES}")
                return

            # Tap successivi: calcola l'intervallo rispetto al tap precedente
            delta_ms = now_ms - self._last_tap_ms
            self._last_tap_ms = now_ms

            # Shift a destra dei campioni per la media mobile
            for i in range(self.BEAT_SAMPLES - 1, 0, -1):
                self._beats[i] = self._beats[i - 1]
            self._beats[0] = delta_ms

            if self._beat_count < self.BEAT_SAMPLES:
                self._beat_count += 1

            print(f"METRONOME: tap number: {self._beat_count}/{self.BEAT_SAMPLES}")

    def set_bpm(self, bpm: int):
        """Imposta il BPM corrente e aggiorna min e max."""
        with self._lock:
            self._current_bpm = bpm
            if bpm > 0:
                if bpm > self._max_bpm:
                    self._max_bpm = bpm
                if self._min_bpm == 0 or bpm < self._min_bpm:
                    self._min_bpm = bpm

    def get_bpm(self) -> int:
        """Restituisce il BPM corrente."""
        with self._lock:
            return self._current_bpm

    def get_min(self) -> int:
        """Restituisce il valore minimo registrato (o 0 se nessuno/resettato)."""
        with self._lock:
            return self._min_bpm

    def get_max(self) -> int:
        """Restituisce il valore massimo registrato (o 0 se nessuno/resettato)."""
        with self._lock:
            return self._max_bpm

    def reset_min(self):
        """Azzera il BPM minimo a 0."""
        with self._lock:
            self._min_bpm = 0

    def reset_max(self):
        """Azzera il BPM massimo a 0."""
        with self._lock:
            self._max_bpm = 0
