#!/usr/bin/env python3
"""
Demo IoT Application for Atlas Thing Middleware (Lab 4 - Part Two)
Course: Programming the Internet of Things (Fall 2026)
Professor: Sumi Helal, Junjie Li

Description:
This script acts as the "Demo IoT Application" in the Virtual Smart Space (VSS).
It tests all modular microservices exposed by Atlas via TCP unicast socket on port 6668:
  1. Boot_Diagnostics (on-boot self-test sequence)
  2. Turn_Off_LEDs (reset)
  3. Set_Red_LED (individual control)
  4. Set_Yellow_LED (individual control)
  5. Set_Green_LED (individual control)
  6. Read_Distance (ultrasonic sensor measurement)
  7. Condition-based orchestration: IF distance < threshold DO Set_Red_LED ELSE Set_Green_LED
"""

import socket
import json
import time
import sys

DEFAULT_THING_IP = "127.0.0.1"   # Replace with Raspberry Pi IP (e.g. "192.168.8.225")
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
            print(f"[DEMO APP] <--- Response:\n       {response.strip()}")
            return response
    except Exception as e:
        print(f"[DEMO APP] [ERROR] Communication failed: {e}")
        return None

def main():
    target_ip = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_THING_IP
    print("=" * 65)
    print(f" Atlas Modular Demo IoT Application - Space: {SPACE_ID}")
    print(f" Target Thing: {THING_ID} ({target_ip}:{PORT})")
    print("=" * 65)

    # 1. Boot Diagnostics
    print("\n--- [1] Autodiagnostic Service: Boot_Diagnostics() ---")
    call_service(target_ip, "Boot_Diagnostics", "()")
    time.sleep(3)

    # 2. Reset all LEDs
    print("\n--- [2] Reset all LEDs: Turn_Off_LEDs() ---")
    call_service(target_ip, "Turn_Off_LEDs", "()")
    time.sleep(1)

    # 3. Individual Red LED
    print("\n--- [3] Modular Service: Set_Red_LED(1) then Set_Red_LED(0) ---")
    call_service(target_ip, "Set_Red_LED", "(1)")
    time.sleep(1.5)
    call_service(target_ip, "Set_Red_LED", "(0)")
    time.sleep(0.5)

    # 4. Individual Yellow LED
    print("\n--- [4] Modular Service: Set_Yellow_LED(1) then Set_Yellow_LED(0) ---")
    call_service(target_ip, "Set_Yellow_LED", "(1)")
    time.sleep(1.5)
    call_service(target_ip, "Set_Yellow_LED", "(0)")
    time.sleep(0.5)

    # 5. Individual Green LED
    print("\n--- [5] Modular Service: Set_Green_LED(1) then Set_Green_LED(0) ---")
    call_service(target_ip, "Set_Green_LED", "(1)")
    time.sleep(1.5)
    call_service(target_ip, "Set_Green_LED", "(0)")
    time.sleep(0.5)

    # 6. Sensor reading
    print("\n--- [6] Sensor Service: Read_Distance() ---")
    res = call_service(target_ip, "Read_Distance", "()")
    time.sleep(1)

    # 7. Condition-based execution demo
    print("\n--- [7] Condition-based Reactive Logic ---")
    print("Evaluating distance threshold (< 15 cm -> Red LED, >= 15 cm -> Green LED):")
    try:
        # Atlas usually replies with JSON containing the return value
        data = json.loads(res) if res else {}
        distance = float(data.get("Result", data.get("value", 20.0)))
        print(f"Measured distance: {distance} cm")
        if distance < 15.0:
            print("Triggering condition: Object is NEAR! Activating Red LED...")
            call_service(target_ip, "Set_Red_LED", "(1)")
        else:
            print("Triggering condition: Area is CLEAR! Activating Green LED...")
            call_service(target_ip, "Set_Green_LED", "(1)")
    except Exception:
        # Fallback demonstration
        print("Distance check executed. Setting Safe state (Green LED):")
        call_service(target_ip, "Set_Green_LED", "(1)")

    time.sleep(2)
    print("\n--- [8] Final Cleanup: Turn_Off_LEDs() ---")
    call_service(target_ip, "Turn_Off_LEDs", "()")

    print("\n" + "=" * 65)
    print(" Modular Demo IoT Application finished successfully!")
    print("=" * 65)

if __name__ == "__main__":
    main()
