import time
import threading

class Metronome:
    BEAT_SAMPLES = 4

    def __init__(self):
        self._lock = threading.RLock()
        self._timing = False  # False = "play", True = "learn"
        self._beats = [0] * self.BEAT_SAMPLES
        self._beat_count = 0  # Number of intervals recorder (max BEAT_SAMPLES)
        self._current_bpm = 0
        self._min_bpm = 0
        self._max_bpm = 0
        self._last_tap_ms = 0
        self._number_taps = 0 # Number of intervals effectively recorded during a learning session

    def get_mode(self) -> str:
        """Return 'learn' or 'play' depending on the current mode"""
        with self._lock:
            return "learn" if self._timing else "play"

    def is_timing(self) -> bool:
        """Return True if actual mode is LEARNING, False if it is PLAYING"""
        with self._lock:
            return self._timing

    def switch_mode(self):
        with self._lock:
            if self._timing:
                self.stop_timing()
            else:
                self.start_timing()

    def start_timing(self):
        """Start the LEARNING mode"""
        print("\n------------------START LEARNING------------------\n")

        with self._lock:
            self._timing = True
            self._beat_count = 0
            self._last_tap_ms = 0
            self._number_taps = 0
            self._beats = [0] * self.BEAT_SAMPLES
            print(f"THREAD: started learn mode, current bpm is {self._current_bpm}")

    def stop_timing(self):
        """Start the PLAYING mode"""
        print("\n------------------START PLAYING------------------\n")

        with self._lock:
            self._timing = False
            # At least 4 taps (3 intervals) are needed to compute a new BPM value 
            if self._beat_count >= 3:
                samples = min(self._beat_count, self.BEAT_SAMPLES)
                total_ms = sum(self._beats[:samples])
                average_ms = total_ms // samples
                if average_ms > 0:
                    new_bpm = 60000 // average_ms
                    self.set_bpm(new_bpm)

    def tap(self):
        """Register a tap event"""
        with self._lock:
            if not self._timing:
                return

            print("METRONOME: registered rising edge TAP.")
            now_ms = int(time.time() * 1000)

            # if it's the first tap in the sequence
            if self._last_tap_ms == 0:
                self._last_tap_ms = now_ms
                print(f"METRONOME: tap number: {self._number_taps+1}")
                self._number_taps += 1
                return

            delta_ms = now_ms - self._last_tap_ms
            self._last_tap_ms = now_ms

            # right shift of beats sample
            for i in range(self.BEAT_SAMPLES - 1, 0, -1):
                self._beats[i] = self._beats[i - 1]
            self._beats[0] = delta_ms

            if self._beat_count < self.BEAT_SAMPLES:
                self._beat_count += 1

            print(f"METRONOME: tap number: {self._number_taps+1}")
            self._number_taps += 1
            
    def set_bpm(self, bpm: int):
        """Set current BPM"""
        with self._lock:
            self._current_bpm = bpm
            if bpm > 0:
                if bpm > self._max_bpm:
                    self._max_bpm = bpm
                if self._min_bpm == 0 or bpm < self._min_bpm:
                    self._min_bpm = bpm

    def get_bpm(self) -> int:
        with self._lock:
            return self._current_bpm

    def get_min(self) -> int:
        with self._lock:
            return self._min_bpm

    def get_max(self) -> int:
        with self._lock:
            return self._max_bpm

    def reset_min(self):
        with self._lock:
            self._min_bpm = 0

    def reset_max(self):
        with self._lock:
            self._max_bpm = 0
