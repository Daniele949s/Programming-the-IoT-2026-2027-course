#!/usr/bin/env python3
import time
import json
import threading
import paho.mqtt.client as mqtt
from gpiozero import Button, LED
import json

from metronome import Metronome

# Pin configuration
BTN_BPM = 26
BTN_MODE = 21
LED_GREEN = 24
LED_RED = 25

# Topic definition
TOPIC_BASE = "metronome/fdfgroup/"
TOPIC_CMD = TOPIC_BASE + "cmd/"
TOPIC_STATE = TOPIC_BASE + "state/"
TOPIC_EVENT = TOPIC_BASE + "event/"
TOPIC_STATUS = TOPIC_BASE + "status"

PORT = 1883

def on_message(client, usedata, message):
    print("distinguire se è un set_bpm o un set_mode")


btn_mode = Button(BTN_MODE, pull_up=False, bounce_time=0.05)
btn_tap = Button(BTN_BPM, pull_up=False, bounce_time=0.05)
led_green = LED(LED_GREEN)
led_red = LED(LED_RED)

mqtt_client = mqtt.Client()
mqtt_client.connect('localhost',1883)

mqtt_client.on_message = on_message
mqtt_client.subscribe(TOPIC_CMD + "#")


my_metronome = Metronome()
stop_event = threading.Event()

# Handling changing mode
def on_mode_pressed():
    print("MAIN: registered rising edge MODE\n switch mode")
    my_metronome.switch_mode()
    mode = my_metronome.get_mode()

    #publish the new mode
    mode_json = json.dumps({"mode": mode})
    mqtt_client.publish(TOPIC_STATE + "mode", mode_json, qos=1, retain=True)

    print(f"MAIN: MODE = {mode}")

    if mode == "learn":
        print("\n------------------START LEARNING------------------\n")
    else:
        print("\n------------------START PLAYING------------------\n")
        print(f"MAIN: bpm = {my_metronome.get_bpm()}\n")

        #publish bpm, min, max (updated values)
        bpm_json = json.dumps({"bpm": my_metronome.get_bpm()})
        min_json = json.dumps({"min": my_metronome.get_min()})
        max_json = json.dumps({"max": my_metronome.get_max()})

        mqtt_client.publish(TOPIC_STATE + "bpm", bpm_json, qos=1, retain=True)
        mqtt_client.publish(TOPIC_STATE + "min", min_json, qos=1, retain=True)
        mqtt_client.publish(TOPIC_STATE + "max", max_json, qos=1, retain=True)



# Handling tap button
def pulse_red():
    led_red.on()
    time.sleep(0.020)
    led_red.off()

def on_tap_pressed():
    if my_metronome.get_mode() == "learn":
        my_metronome.tap()
        threading.Thread(target=pulse_red, daemon=True).start()

btn_mode.when_pressed = on_mode_pressed
btn_tap.when_pressed = on_tap_pressed


# Thread for blinking the green LED (in PLAY mode)
def blink_loop():
    pulse_duration = 0.050 

    while not stop_event.is_set():
        if my_metronome.get_mode() == "play":
            bpm = my_metronome.get_bpm()
            if bpm <= 0:
                led_green.off()
                time.sleep(0.050)
                continue

            period = 60.0 / bpm
            actual_pulse = min(pulse_duration, period / 2.0)
            actual_off = max(0.0, period - actual_pulse)

            led_green.on()
            time.sleep(actual_pulse)
            led_green.off()
            time.sleep(actual_off)
        else:
            led_green.off()
            time.sleep(0.050)


# Main
def main():
    print("MAIN: Starting Metronome")

    # Starting the blink thread
    blink_thread = threading.Thread(target=blink_loop, daemon=True)
    blink_thread.start()

    try:
        print("MAIN: Metronome ready. Press Ctrl+C to terminate.")
        mqtt_client.loop_start()
        while not stop_event.is_set():
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nMAIN: Shutting down")
    finally:
        mqtt_client.disconnect()
        stop_event.set()
        led_green.off()
        led_red.off()
        led_green.close()
        led_red.close()
        btn_mode.close()
        btn_tap.close()
        print("MAIN: Stopped.")

if __name__ == "__main__":
    main()
