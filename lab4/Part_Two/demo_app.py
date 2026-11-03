#!/usr/bin/env python3
"""
Demo IoT Application for Atlas Thing Middleware (Lab 4 - Part Two)
Course: Programming the Internet of Things (Fall 2026)
Professor: Sumi Helal, Junjie Li

Description:
This script acts as the "Demo IoT Application" in the Virtual Smart Space (VSS).
It connects to the Atlas Thing Middleware running on the Raspberry Pi over a TCP socket
on port 6668, and unicasts JSON-formatted Service Call tweets to invoke:
  1. Turn_Off_LEDs (reset panel)
  2. Read_Distance (ultrasonic measurement)
  3. Set_LEDs (reactive proximity control)
"""

import socket
import json
import time
import sys

# Target Raspberry Pi configuration (change IP to the Pi's IP on your network)
DEFAULT_THING_IP = "127.0.0.1"   # Use Pi's IP when running remotely, e.g. "192.168.8.225"
PORT = 6668

THING_ID = "RPi_1"
SPACE_ID = "VSS"

def call_service(thing_ip, service_name, service_inputs="()"):
    """
    Sends a Service Call tweet to Atlas via TCP unicast socket on port 6668.
    Returns the decoded JSON response string.
    """
    request_tweet = {
        "Tweet Type": "Service call",
        "Thing ID": THING_ID,
        "Space ID": SPACE_ID,
        "Service Name": service_name,
        "Service Inputs": service_inputs
    }
    
    payload = json.dumps(request_tweet)
    print(f"\n[DEMO APP] ---> Calling '{service_name}' with inputs '{service_inputs}'...")
    
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(5.0)
            sock.connect((thing_ip, PORT))
            sock.sendall(payload.encode("utf-8"))
            response = sock.recv(4096).decode("utf-8", errors="replace")
            print(f"[DEMO APP] <--- Received response:\n       {response.strip()}")
            return response
    except Exception as e:
        print(f"[DEMO APP] [ERROR] Communication failed: {e}")
        return None

def main():
    target_ip = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_THING_IP
    print("=" * 60)
    print(f" Atlas Demo IoT Application - Smart Space: {SPACE_ID}")
    print(f" Target Thing: {THING_ID} ({target_ip}:{PORT})")
    print("=" * 60)

    # 1. Reset: Turn off all LEDs
    print("\n--- Step 1: Turn off all LEDs ---")
    call_service(target_ip, "Turn_Off_LEDs", "()")
    time.sleep(1)

    # 2. Test Actuator: Turn on Green LED (0, 0, 1)
    print("\n--- Step 2: Set Green LED (Safe state) ---")
    call_service(target_ip, "Set_LEDs", "(0,0,1)")
    time.sleep(2)

    # 3. Test Actuator: Turn on Yellow LED (0, 1, 0)
    print("\n--- Step 3: Set Yellow LED (Warning state) ---")
    call_service(target_ip, "Set_LEDs", "(0,1,0)")
    time.sleep(2)

    # 4. Test Actuator: Turn on Red LED (1, 0, 0)
    print("\n--- Step 4: Set Red LED (Proximity alarm) ---")
    call_service(target_ip, "Set_LEDs", "(1,0,0)")
    time.sleep(2)

    # 5. Measure Distance
    print("\n--- Step 5: Read Distance from Ultrasonic Sensor ---")
    call_service(target_ip, "Read_Distance", "()")
    time.sleep(1)

    # 6. Turn off LEDs at conclusion
    print("\n--- Step 6: Cleanup - Turn off all LEDs ---")
    call_service(target_ip, "Turn_Off_LEDs", "()")

    print("\n" + "=" * 60)
    print(" Demo IoT Application sequence completed successfully!")
    print("=" * 60)

if __name__ == "__main__":
    main()
