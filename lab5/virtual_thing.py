#!/usr/bin/env python3
"""
virtual_thing.py - Virtual Atlas IoT Thing Simulator
Simulates RPi_1 running Atlas Thing Middleware for testing the Atlas IoT IDE.
- Broadcasts JSON tweets over IP Multicast (232.1.1.1:1235)
- Listens on TCP Unicast Socket (port 6668) to answer Atlas service calls
"""

import sys
import time
import json
import socket
import struct
import random
import threading

MULTICAST_GROUP = "232.1.1.1"
MULTICAST_PORT = 1235
SERVER_PORT = 6668
SPACE_ID = "VSS"
THING_ID = "RPi_1"

# In-memory virtual hardware state
led_state = {"red": 0, "yellow": 0, "green": 0}
simulated_distance = 12.0

TWEETS = [
    {
        "Tweet Type": "Identity_Thing",
        "Thing ID": THING_ID,
        "Space ID": SPACE_ID,
        "Name": "SmartDistanceSensor",
        "Model": "Model 4B",
        "Vendor": "Raspberry Pi",
        "Owner": "FDFGROUP",
        "Description": "Smart distance sensor with ultrasonic HC-SR04 and 3 LEDs with boot diagnostic test.",
        "OS": "Raspbian"
    },
    {
        "Tweet Type": "Identity_Language",
        "Thing ID": THING_ID,
        "Space ID": SPACE_ID,
        "Network Name": "GL-SFT1200-1bd",
        "Communication Language": "Sockets",
        "IP": "127.0.0.1",
        "Port": str(SERVER_PORT)
    },
    {
        "Tweet Type": "Identity_Entity",
        "Thing ID": THING_ID,
        "Space ID": SPACE_ID,
        "Name": "HC-SR04",
        "ID": "Sensor",
        "Type": "Hardware",
        "Owner": "FDFGROUP",
        "Vendor": "Elegoo",
        "Description": "Ultrasonic distance sensor HC-SR04"
    },
    {
        "Tweet Type": "Identity_Entity",
        "Thing ID": THING_ID,
        "Space ID": SPACE_ID,
        "Name": "LED_Panel",
        "ID": "TrafficLightPanel",
        "Type": "Hardware",
        "Owner": "FDFGROUP",
        "Vendor": "Generic",
        "Description": "Traffic light 3-LED panel (Red, Yellow, Green)"
    },
    {
        "Tweet Type": "Service",
        "Name": "Read_Distance",
        "Thing ID": THING_ID,
        "Entity ID": "Sensor",
        "Space ID": SPACE_ID,
        "Vendor": "FDFGROUP",
        "API": "Read_Distance(void):int",
        "Type": "Report",
        "AppCategory": "Environment Monitor",
        "Description": "Measures obstacle distance via ultrasonic pulse time-of-flight",
        "Keywords": "ultrasonic,distance,proximity"
    },
    {
        "Tweet Type": "Service",
        "Name": "Boot_Diagnostics",
        "Thing ID": THING_ID,
        "Entity ID": "TrafficLightPanel",
        "Space ID": SPACE_ID,
        "Vendor": "FDFGROUP",
        "API": "Boot_Diagnostics(void):void",
        "Type": "Action",
        "AppCategory": "Automation",
        "Description": "Self-test sequence cycling Red -> Yellow -> Green LEDs",
        "Keywords": "diagnostics,led,test"
    },
    {
        "Tweet Type": "Service",
        "Name": "Set_Red_LED",
        "Thing ID": THING_ID,
        "Entity ID": "TrafficLightPanel",
        "Space ID": SPACE_ID,
        "Vendor": "FDFGROUP",
        "API": "Set_Red_LED(int state):void",
        "Type": "Action",
        "AppCategory": "Lighting",
        "Description": "Sets the Red LED on (1) or off (0)",
        "Keywords": "led,red,actuator"
    },
    {
        "Tweet Type": "Service",
        "Name": "Set_Yellow_LED",
        "Thing ID": THING_ID,
        "Entity ID": "TrafficLightPanel",
        "Space ID": SPACE_ID,
        "Vendor": "FDFGROUP",
        "API": "Set_Yellow_LED(int state):void",
        "Type": "Action",
        "AppCategory": "Lighting",
        "Description": "Sets the Yellow LED on (1) or off (0)",
        "Keywords": "led,yellow,actuator"
    },
    {
        "Tweet Type": "Service",
        "Name": "Set_Green_LED",
        "Thing ID": THING_ID,
        "Entity ID": "TrafficLightPanel",
        "Space ID": SPACE_ID,
        "Vendor": "FDFGROUP",
        "API": "Set_Green_LED(int state):void",
        "Type": "Action",
        "AppCategory": "Lighting",
        "Description": "Sets the Green LED on (1) or off (0)",
        "Keywords": "led,green,actuator"
    },
    {
        "Tweet Type": "Service",
        "Name": "Turn_Off_LEDs",
        "Thing ID": THING_ID,
        "Entity ID": "TrafficLightPanel",
        "Space ID": SPACE_ID,
        "Vendor": "FDFGROUP",
        "API": "Turn_Off_LEDs(void):void",
        "Type": "Action",
        "AppCategory": "Lighting",
        "Description": "Turns off all three LEDs simultaneously",
        "Keywords": "led,reset,actuator"
    },
    {
        "Tweet Type": "Relationship",
        "Thing ID": THING_ID,
        "Space ID": SPACE_ID,
        "Name": "Order_BootThenRead",
        "Owner": "FDFGROUP",
        "Category": "Cooperative",
        "Type": "Order-based",
        "Description": "Execute Boot_Diagnostics to test hardware before Read_Distance",
        "FS name": "Boot_Diagnostics",
        "SS name": "Read_Distance"
    },
    {
        "Tweet Type": "Relationship",
        "Thing ID": THING_ID,
        "Space ID": SPACE_ID,
        "Name": "Condition_ProximityAlert",
        "Owner": "FDFGROUP",
        "Category": "Cooperative",
        "Type": "Condition-based",
        "Description": "If Read_Distance is under 10cm, activate Set_Red_LED",
        "FS name": "Read_Distance",
        "SS name": "Set_Red_LED"
    }
]

def broadcast_tweets(stop_event):
    """Periodically broadcasts Atlas tweets via IP Multicast (UDP 232.1.1.1:1235)"""
    ttl = struct.pack('b', 1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, ttl)
    
    # Enable loopback so local processes on same machine hear it
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)

    print(f"[Virtual Thing] Multicast broadcaster started ({MULTICAST_GROUP}:{MULTICAST_PORT})")
    
    while not stop_event.is_set():
        for tweet in TWEETS:
            if stop_event.is_set():
                break
            payload = json.dumps(tweet).encode('utf-8')
            try:
                sock.sendto(payload, (MULTICAST_GROUP, MULTICAST_PORT))
            except Exception as e:
                # If network interface down, ignore
                pass
            time.sleep(0.3)
        time.sleep(5.0)
    sock.close()

def handle_service_request(req_data):
    """Processes Atlas service call tweet and returns response tweet"""
    global simulated_distance, led_state
    
    svc_name = req_data.get("Service Name", "")
    inputs_str = str(req_data.get("Service Inputs", "()")).strip("()")
    
    res_val = "0"
    
    if svc_name == "Read_Distance":
        # Simulate varying distance between 2cm and 25cm
        simulated_distance = round(max(2.0, min(25.0, simulated_distance + random.uniform(-3.0, 3.0))), 2)
        res_val = str(simulated_distance)
        print(f"[Virtual Thing] Service Call -> Read_Distance() => {res_val} cm")
        
    elif svc_name == "Boot_Diagnostics":
        print("[Virtual Thing] Service Call -> Boot_Diagnostics() [Self-test OK]")
        led_state = {"red": 0, "yellow": 0, "green": 0}
        res_val = "0"
        
    elif svc_name == "Set_Red_LED":
        val = int(inputs_str) if inputs_str.isdigit() else 1
        led_state["red"] = val
        print(f"[Virtual Thing] Service Call -> Set_Red_LED({val}) | LEDs: {led_state}")
        res_val = "0"
        
    elif svc_name == "Set_Yellow_LED":
        val = int(inputs_str) if inputs_str.isdigit() else 1
        led_state["yellow"] = val
        print(f"[Virtual Thing] Service Call -> Set_Yellow_LED({val}) | LEDs: {led_state}")
        res_val = "0"
        
    elif svc_name == "Set_Green_LED":
        val = int(inputs_str) if inputs_str.isdigit() else 1
        led_state["green"] = val
        print(f"[Virtual Thing] Service Call -> Set_Green_LED({val}) | LEDs: {led_state}")
        res_val = "0"
        
    elif svc_name == "Set_LEDs":
        parts = [p.strip() for p in inputs_str.split(',') if p.strip()]
        if len(parts) >= 3:
            led_state["red"] = int(parts[0])
            led_state["yellow"] = int(parts[1])
            led_state["green"] = int(parts[2])
        print(f"[Virtual Thing] Service Call -> Set_LEDs({inputs_str}) | LEDs: {led_state}")
        res_val = "0"
        
    elif svc_name == "Turn_Off_LEDs":
        led_state = {"red": 0, "yellow": 0, "green": 0}
        print(f"[Virtual Thing] Service Call -> Turn_Off_LEDs() | LEDs: {led_state}")
        res_val = "0"
    else:
        print(f"[Virtual Thing] Service Call -> Unknown service '{svc_name}'")
        res_val = "0"
        
    response_tweet = {
        "Tweet Type": "Service call response",
        "Thing ID": THING_ID,
        "Space ID": SPACE_ID,
        "Service Name": svc_name,
        "Service Result": res_val,
        "LED State": led_state
    }
    return response_tweet

def run_tcp_server(stop_event):
    """Listens on TCP 6668 for incoming Atlas service calls"""
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind(('0.0.0.0', SERVER_PORT))
    server_sock.listen(5)
    server_sock.settimeout(1.0)
    print(f"[Virtual Thing] TCP Unicast server listening on port {SERVER_PORT}...")
    
    while not stop_event.is_set():
        try:
            client_sock, client_addr = server_sock.accept()
        except socket.timeout:
            continue
        except Exception:
            break
            
        try:
            client_sock.settimeout(3.0)
            data = client_sock.recv(4096).decode('utf-8', errors='replace')
            if data:
                try:
                    req_json = json.loads(data)
                except Exception:
                    req_json = {"Service Name": "unknown"}
                resp = handle_service_request(req_json)
                client_sock.sendall(json.dumps(resp).encode('utf-8'))
        except Exception as e:
            print(f"[Virtual Thing] Error serving client {client_addr}: {e}")
        finally:
            client_sock.close()
            
    server_sock.close()

import signal

def main():
    print("=" * 60)
    print(f" Starting Virtual Atlas IoT Thing [{THING_ID}]")
    print(f" Space: {SPACE_ID} | TCP Port: {SERVER_PORT} | Multicast: {MULTICAST_GROUP}:{MULTICAST_PORT}")
    print("=" * 60)
    
    stop_event = threading.Event()
    
    def on_term(signum, frame):
        stop_event.set()
        sys.exit(0)
    signal.signal(signal.SIGTERM, on_term)
    
    t_multicast = threading.Thread(target=broadcast_tweets, args=(stop_event,), daemon=True)
    t_tcp = threading.Thread(target=run_tcp_server, args=(stop_event,), daemon=True)
    
    t_multicast.start()
    t_tcp.start()
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping Virtual Atlas Thing...")
        stop_event.set()
        time.sleep(0.5)

if __name__ == "__main__":
    main()
