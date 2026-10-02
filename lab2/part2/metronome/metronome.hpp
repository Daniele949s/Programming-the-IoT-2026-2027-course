#pragma once
#include <string>
#include <cstddef>

class metronome
{
public:
	enum { beat_samples = 4 };
	metronome();
	~metronome();

	void start_timing();
	void stop_timing();

	int get_min();
	int get_max();
	void reset_min();
	void reset_max();
	void set_bpm(int bpm);
	int get_bpm();
	bool is_timing();
	void tap();
	void switch_mode();
	std::string get_mode();

private:
	bool m_timing; //mode: true= learn, false=play
    int m_beats[beat_samples];
    int m_beat_count;

    int m_current_bpm;
    int m_min_bpm;
    int m_max_bpm;
    int m_last_tap_ms;
};

