#!/usr/bin/env python3
import socket
import json
import time
import sys
import re

DEFAULT_THING_IP = "127.0.0.1" 
PORT = 6668

THING_ID = "RPi_1"
SPACE_ID = "VSS"

def call_service(thing_ip, service_name, service_inputs="()", verbose=True):
    """
    Sends a Service Call to Atlas.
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
    Invokes the Read_Distance service and parses the response.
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
    Implement the continous monitoring loop:
      - distance < 5.0 cm and > 0.0 cm:                     Red ON
      - 5.0 cm <= distance < 10.0 cm:                       Yellow ON
      - distance >= 10.0 cm:                                Green ON
      - distance < 0.0 cm or > 20.0 cm(error/out of range): All LEDs ON
    Runs until the program is interrupted
    """
    print("\n" + "-" * 65)
    print(" Distance Monitoring Loop (Press Ctrl+C to stop)")
    print("-" * 65)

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
    print("-" * 65)
    print(f" Atlas Demo IoT Application - Space ID: {SPACE_ID}")
    print(f" Target Thing: {THING_ID} ({target_ip}:{PORT})")
    print("-" * 65)

    # Boot Diagnostics
    print("\n--- Autodiagnostic Service ---")
    call_service(target_ip, "Boot_Diagnostics", "()")
    time.sleep(3)

    # Starting monitoring loop of sensed distance and LED control
    run_continuous_monitoring(target_ip)

if __name__ == "__main__":
    main()
