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
  8. Continuous distance monitoring loop (until Ctrl+C)
"""

import socket
import json
import time
import sys
import re

DEFAULT_THING_IP = "127.0.0.1"   # Replace with Raspberry Pi IP (e.g. "192.168.8.224")
PORT = 6668

THING_ID = "RPi_1"
SPACE_ID = "VSS"

def call_service(thing_ip, service_name, service_inputs="()", verbose=True):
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
    if verbose:
        print(f"\n[DEMO APP] ---> Calling '{service_name}' with inputs '{service_inputs}'...")
    
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(5.0)
            sock.connect((thing_ip, PORT))
            sock.sendall(payload.encode("utf-8"))
            response = sock.recv(4096).decode("utf-8", errors="replace")
            if verbose:
                print(f"[DEMO APP] <--- Response:\n       {response.strip()}")
            return response
    except Exception as e:
        if verbose:
            print(f"[DEMO APP] [ERROR] Communication failed: {e}")
        return None

def service_read_distance(thing_ip):
    """
    Invokes the Read_Distance service and parses the float distance from the Atlas tweet response.
    """
    res = call_service(thing_ip, "Read_Distance", "()", verbose=False)
    if not res:
        return -1.0
    try:
        data = json.loads(res)
        val = data.get("Service Result", data.get("Result", data.get("value", "-1.0")))
        return float(val)
    except Exception:
        m = re.search(r'"Service Result"\s*:\s*"([0-9.-]+)"', res)
        if m:
            return float(m.group(1))
        return -1.0

def service_set_leds(thing_ip, red, yellow, green):
    """
    Sets the 3 LEDs (Red, Yellow, Green) according to the requested states (1 = ON, 0 = OFF).
    """
    call_service(thing_ip, "Set_Red_LED", f"({red})", verbose=False)
    call_service(thing_ip, "Set_Yellow_LED", f"({yellow})", verbose=False)
    call_service(thing_ip, "Set_Green_LED", f"({green})", verbose=False)

def run_continuous_monitoring(thing_ip):
    """
    Recreates the continuous proximity monitoring loop in Python:
      - distance < 5.0 cm and > 0.0 cm: Red ON
      - 5.0 cm <= distance < 10.0 cm:   Yellow ON
      - distance >= 10.0 cm:             Green ON
      - distance < 0.0 cm (error/range): All LEDs ON
    Runs until Ctrl+C is pressed.
    """
    print("\n" + "=" * 65)
    print(" [9] Continuous Distance Monitoring Loop (Press Ctrl+C to stop)")
    print("=" * 65)

    current_leds = None
    try:
        while True:
            distance = service_read_distance(thing_ip)

            if 0.0 < distance < 5.0:
                target_leds = (1, 0, 0)
            elif 5.0 <= distance < 10.0:
                target_leds = (0, 1, 0)
            elif distance >= 10.0 and distance <20.0:
                target_leds = (0, 0, 1)
            elif distance < 0.0:
                target_leds = (1, 1, 1)
            elif distance >= 20.0:
                target_leds = (1, 1, 1)
            else:
                target_leds = (0, 0, 0)

            # Update LEDs only when state changes to avoid unnecessary socket traffic
            if target_leds != current_leds:
                service_set_leds(thing_ip, *target_leds)
                current_leds = target_leds

            sys.stdout.write(f"\r[TEST] Distance: {distance:.2f} cm    ")
            sys.stdout.flush()
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n\n[INFO] Monitoring loop interrupted by user (Ctrl+C). Turning off LEDs...")
        call_service(thing_ip, "Turn_Off_LEDs", "()", verbose=False)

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

    # # 2. Reset all LEDs
    # print("\n--- [2] Reset all LEDs: Turn_Off_LEDs() ---")
    # call_service(target_ip, "Turn_Off_LEDs", "()")
    # time.sleep(1)

    # # 3. Individual Red LED
    # print("\n--- [3] Modular Service: Set_Red_LED(1) then Set_Red_LED(0) ---")
    # call_service(target_ip, "Set_Red_LED", "(1)")
    # time.sleep(1.5)
    # call_service(target_ip, "Set_Red_LED", "(0)")
    # time.sleep(0.5)

    # # 4. Individual Yellow LED
    # print("\n--- [4] Modular Service: Set_Yellow_LED(1) then Set_Yellow_LED(0) ---")
    # call_service(target_ip, "Set_Yellow_LED", "(1)")
    # time.sleep(1.5)
    # call_service(target_ip, "Set_Yellow_LED", "(0)")
    # time.sleep(0.5)

    # # 5. Individual Green LED
    # print("\n--- [5] Modular Service: Set_Green_LED(1) then Set_Green_LED(0) ---")
    # call_service(target_ip, "Set_Green_LED", "(1)")
    # time.sleep(1.5)
    # call_service(target_ip, "Set_Green_LED", "(0)")
    # time.sleep(0.5)

    # # 6. Sensor reading
    # print("\n--- [6] Sensor Service: Read_Distance() ---")
    # res = call_service(target_ip, "Read_Distance", "()")
    # time.sleep(1)

    # # 7. Condition-based execution demo
    # print("\n--- [7] Condition-based Reactive Logic ---")
    # print("Evaluating distance threshold (< 15 cm -> Red LED, >= 15 cm -> Green LED):")
    # try:
    #     data = json.loads(res) if res else {}
    #     val_str = data.get("Service Result", data.get("Result", data.get("value", 20.0)))
    #     distance = float(val_str)
    #     print(f"Measured distance: {distance} cm")
    #     if distance < 15.0:
    #         print("Triggering condition: Object is NEAR! Activating Red LED...")
    #         call_service(target_ip, "Set_Red_LED", "(1)")
    #     else:
    #         print("Triggering condition: Area is CLEAR! Activating Green LED...")
    #         call_service(target_ip, "Set_Green_LED", "(1)")
    # except Exception:
    #     print("Distance check executed. Setting Safe state (Green LED):")
    #     call_service(target_ip, "Set_Green_LED", "(1)")

    # time.sleep(0.2)
    # # 8. Final Cleanup before loop
    # print("\n--- [8] Demo Checks Completed: Turn_Off_LEDs() ---")
    # call_service(target_ip, "Turn_Off_LEDs", "()")

    # print("\n" + "=" * 65)
    # print(" Modular Demo Initial Checks Finished Successfully!")
    # print("=" * 65)

    # Continuous Monitoring Loop until Ctrl+C
    run_continuous_monitoring(target_ip)

if __name__ == "__main__":
    main()
