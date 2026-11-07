#!/usr/bin/env python3
import time
import json
import threading
import paho.mqtt.client as mqtt
from gpiozero import Button, LED

from metronome import Metronome

#PINS
BTN_BPM = 26
BTN_MODE = 21
LED_GREEN = 24
LED_RED = 25

#TOPICS
TOPIC_BASE = "metronome/fdfgroup/"
TOPIC_CMD = TOPIC_BASE + "cmd/"
TOPIC_STATE = TOPIC_BASE + "state/"
TOPIC_EVENT = TOPIC_BASE + "event/"
TOPIC_STATUS = TOPIC_BASE + "status"

PORT = 1883

my_metronome = Metronome()
stop_event = threading.Event()

btn_mode = Button(BTN_MODE, pull_up=False, bounce_time=0.05)
btn_tap = Button(BTN_BPM, pull_up=False, bounce_time=0.05)
led_green = LED(LED_GREEN)
led_red = LED(LED_RED)


#GENERAL PUBLISH FUNCTION
def publish_state():
    print("Publishing state")
    mode_json = json.dumps({"mode": my_metronome.get_mode()})
    bpm_json = json.dumps({"bpm": my_metronome.get_bpm()})
    min_json = json.dumps({"min": my_metronome.get_min()})
    max_json = json.dumps({"max": my_metronome.get_max()})
    mqtt_client.publish(TOPIC_STATE + "mode", mode_json, qos=1, retain=True)
    mqtt_client.publish(TOPIC_STATE + "bpm", bpm_json, qos=1, retain=True)
    mqtt_client.publish(TOPIC_STATE + "min", min_json, qos=1, retain=True)
    mqtt_client.publish(TOPIC_STATE + "max", max_json, qos=1, retain=True)

#CONNECTION HANDLER
def on_connect(client, userdata, flags, rc, *args):
    print("Connected to broker with result code: ", rc)
    client.subscribe(TOPIC_CMD + "#", qos=1)
    client.publish(TOPIC_STATUS, json.dumps({"status": "online"}), qos=1, retain=True)
    publish_state()


#MESSAGE HANDLER
def on_message(client, userdata, msg):
    #print(msg.topic, msg.payload.decode())
    payload = json.loads(msg.payload.decode())
    topic = msg.topic.split('/')[-1]

    #set_bpm
    if topic == 'set_bpm':
        bpm = int(payload['bpm'])
        my_metronome.set_bpm(bpm)
        publish_state()

    #set_mode
    elif topic == 'set_mode':
        mode = payload['mode']
        current_mode = my_metronome.get_mode()
        if mode == 'learn' and current_mode != 'learn':
            my_metronome.start_timing()
            publish_state()
        elif mode == 'play' and current_mode != 'play':
            my_metronome.stop_timing()
            publish_state()
    
    #reset_min
    elif topic == 'reset_min':
        my_metronome.reset_min()
        min_json = json.dumps({"min": my_metronome.get_min()})
        mqtt_client.publish(TOPIC_STATE + "min", min_json, qos=1, retain=True)

    #reset_max
    elif topic == 'reset_max':
        my_metronome.reset_max()
        max_json = json.dumps({"max": my_metronome.get_max()})
        mqtt_client.publish(TOPIC_STATE + "max", max_json, qos=1, retain=True)

    elif topic == 'tap': 
        on_tap_pressed()

#mqtt_client INITILIZATION
mqtt_client = mqtt.Client()
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message

#LAST WILL MESSAGE
mqtt_client.will_set(
    TOPIC_STATUS,
    json.dumps({"status": "offline"}),
    qos=1,
    retain=True
)

#Connecting to MQTT broker
mqtt_client.connect('localhost', PORT)

#Mode Button handler
def on_mode_pressed():
    print("MAIN: registered rising edge MODE\n switch mode")
    my_metronome.switch_mode()
    mode = my_metronome.get_mode()
    print(f"MAIN: MODE = {mode}")
    if mode == "learn":
        mode_json = json.dumps({"mode": mode})
        mqtt_client.publish(TOPIC_STATE + "mode", mode_json, qos=1, retain=True)
    else:
        print(f"MAIN: bpm = {my_metronome.get_bpm()}\n")
        publish_state()


#Tap Button handler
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
            mqtt_client.publish(TOPIC_EVENT + "beat", json.dumps({"timestamp": time.time(), "bpm": bpm}), qos=0, retain=False)
            # qos=0 because knowing when the green LED blinks is not that much important, compared to the overhead it would add in the communication 
            # if the message has to be re-sent more times.


            time.sleep(actual_pulse)
            led_green.off()
            time.sleep(actual_off)
        else:
            led_green.off()
            time.sleep(0.050)


def main():
    print("MAIN: Starting Metronome")

    #Starting MQTT loop
    mqtt_client.loop_start()

    #Starting blink loop in a separated thread
    blink_thread = threading.Thread(target=blink_loop, daemon=True)
    blink_thread.start()

    try:
        print("MAIN: Metronome ready. Press Ctrl+C to terminate.")
        while not stop_event.is_set():
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nMAIN: Shutting down")
    finally:
        stop_event.set()

    #publish offline status and disconnect from MQTT broker
    try:
        mqtt_client.publish(TOPIC_STATUS, json.dumps({"status": "offline"}), qos=1, retain=True)
        mqtt_client.loop_stop()
        mqtt_client.disconnect()
    except Exception:
        pass
    finally:
        led_green.off()
        led_red.off()
        led_green.close()
        led_red.close()
        btn_mode.close()
        btn_tap.close()
        print("MAIN: Stopped.")

if __name__ == "__main__":
    main()
