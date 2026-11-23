"""
atlas.py - Atlas Middleware Communication & Discovery Engine
Handles:
- IP Multicast UDP Listener (232.1.1.1:1235) for real-time tweet discovery
- TCP Unicast Socket Client (port 6668) for remote microservice calls
- Discovery registry and observer notification hooks
"""

import os
import re
import json
import time
import socket
import struct
import random
import datetime
import threading

MULTICAST_GROUP = "232.1.1.1"
MULTICAST_PORT = 1235
DEFAULT_THING_PORT = 6668
DEFAULT_SPACE_ID = "VSS"

DISCOVERY_STATE = {
    "status": "Scanning",
    "last_tweet": None,
    "first_tweet_received": False,
    "things": {},        # {thing_id: {...}}
    "entities": {},      # {entity_id: {...}}
    "services": {},      # {service_name: {...}}
    "relationships": {}  # {relation_name: {...}}
}

# Fallback hardware simulator when physical Pi is offline
SIMULATED_STATE = {
    "distance": 12.0,
    "leds": {"red": 0, "yellow": 0, "green": 0}
}

_discovery_listeners = []
_state_lock = threading.RLock()

def register_discovery_listener(callback):
    """Registers a callback fn(event_type, data) for discovery updates"""
    _discovery_listeners.append(callback)

def notify_listeners(event_type, data):
    for cb in _discovery_listeners:
        try:
            cb(event_type, data)
        except Exception:
            pass

def seed_default_space():
    """Initial seed representing RPi_1 so the IDE is immediately functional"""
    thing_id = "RPi_1"
    now = datetime.datetime.now().isoformat()
    with _state_lock:
        DISCOVERY_STATE["things"][thing_id] = {
            "thing_id": thing_id,
            "space_id": DEFAULT_SPACE_ID,
            "name": "SmartDistanceSensor",
            "model": "Raspberry Pi 4B",
            "vendor": "Raspberry Pi",
            "owner": "FDFGROUP",
            "description": "Smart distance sensor with ultrasonic HC-SR04 and 3-LED panel with boot diagnostic test",
            "os": "Raspbian",
            "ip": "127.0.0.1",
            "port": str(DEFAULT_THING_PORT),
            "network_name": "GL-SFT1200-1bd",
            "last_seen": now
        }

        services_list = [
            {
                "name": "Read_Distance",
                "thing_id": thing_id,
                "entity_id": "Sensor",
                "space_id": DEFAULT_SPACE_ID,
                "vendor": "FDFGROUP",
                "api": "Read_Distance(void):int",
                "type": "Report",
                "category": "Sensor",
                "app_category": "Environment Monitor",
                "description": "Measures obstacle distance via ultrasonic pulse time-of-flight",
                "inputs": "None",
                "num_inputs": 0
            },
            {
                "name": "Boot_Diagnostics",
                "thing_id": thing_id,
                "entity_id": "TrafficLightPanel",
                "space_id": DEFAULT_SPACE_ID,
                "vendor": "FDFGROUP",
                "api": "Boot_Diagnostics(void):void",
                "type": "Action",
                "category": "Actuator",
                "app_category": "Automation",
                "description": "Hardware self-test sequence cycling Red -> Yellow -> Green LEDs",
                "inputs": "None",
                "num_inputs": 0
            },
            {
                "name": "Set_Red_LED",
                "thing_id": thing_id,
                "entity_id": "TrafficLightPanel",
                "space_id": DEFAULT_SPACE_ID,
                "vendor": "FDFGROUP",
                "api": "Set_Red_LED(int state):void",
                "type": "Action",
                "category": "Actuator",
                "app_category": "Lighting",
                "description": "Actuates Red LED (1 = ON, 0 = OFF)",
                "inputs": "state (int)",
                "num_inputs": 1
            },
            {
                "name": "Set_Yellow_LED",
                "thing_id": thing_id,
                "entity_id": "TrafficLightPanel",
                "space_id": DEFAULT_SPACE_ID,
                "vendor": "FDFGROUP",
                "api": "Set_Yellow_LED(int state):void",
                "type": "Action",
                "category": "Actuator",
                "app_category": "Lighting",
                "description": "Actuates Yellow LED (1 = ON, 0 = OFF)",
                "inputs": "state (int)",
                "num_inputs": 1
            },
            {
                "name": "Set_Green_LED",
                "thing_id": thing_id,
                "entity_id": "TrafficLightPanel",
                "space_id": DEFAULT_SPACE_ID,
                "vendor": "FDFGROUP",
                "api": "Set_Green_LED(int state):void",
                "type": "Action",
                "category": "Actuator",
                "app_category": "Lighting",
                "description": "Actuates Green LED (1 = ON, 0 = OFF)",
                "inputs": "state (int)",
                "num_inputs": 1
            },
            {
                "name": "Set_LEDs",
                "thing_id": thing_id,
                "entity_id": "TrafficLightPanel",
                "space_id": DEFAULT_SPACE_ID,
                "vendor": "FDFGROUP",
                "api": "Set_LEDs(int r, int y, int g):void",
                "type": "Action",
                "category": "Actuator",
                "app_category": "Lighting",
                "description": "Sets states of all 3 LEDs simultaneously",
                "inputs": "red, yellow, green (int)",
                "num_inputs": 3
            },
            {
                "name": "Turn_Off_LEDs",
                "thing_id": thing_id,
                "entity_id": "TrafficLightPanel",
                "space_id": DEFAULT_SPACE_ID,
                "vendor": "FDFGROUP",
                "api": "Turn_Off_LEDs(void):void",
                "type": "Action",
                "category": "Actuator",
                "app_category": "Lighting",
                "description": "Turns off all three LEDs",
                "inputs": "None",
                "num_inputs": 0
            }
        ]
        for s in services_list:
            DISCOVERY_STATE["services"][s["name"]] = s

        relationships_list = [
            {
                "name": "Order_BootThenRead",
                "thing_id": thing_id,
                "space_id": DEFAULT_SPACE_ID,
                "category": "Order-based",
                "type": "Order",
                "description": "Execute Boot_Diagnostics to test hardware before Read_Distance",
                "fs_name": "Boot_Diagnostics",
                "ss_name": "Read_Distance",
                "condition": "Success"
            },
            {
                "name": "Condition_ProximityAlert",
                "thing_id": thing_id,
                "space_id": DEFAULT_SPACE_ID,
                "category": "Condition-based",
                "type": "Condition",
                "description": "If Read_Distance is under 10cm, activate Set_Red_LED",
                "fs_name": "Read_Distance",
                "ss_name": "Set_Red_LED",
                "condition": "< 10 cm"
            }
        ]
        for r in relationships_list:
            DISCOVERY_STATE["relationships"][r["name"]] = r

def process_tweet(tweet_text, sender_ip="127.0.0.1"):
    """Parses an Atlas tweet and updates in-memory registry"""
    try:
        tweet = json.loads(tweet_text)
    except Exception:
        return

    ttype = tweet.get("Tweet Type", "")
    thing_id = tweet.get("Thing ID", "RPi_1")
    space_id = tweet.get("Space ID", DEFAULT_SPACE_ID)
    now = datetime.datetime.now().isoformat()

    updated = False
    with _state_lock:
        DISCOVERY_STATE["last_tweet"] = now
        DISCOVERY_STATE["first_tweet_received"] = True
        DISCOVERY_STATE["status"] = "Listening"

        if ttype == "Identity_Thing":
            if thing_id not in DISCOVERY_STATE["things"]:
                DISCOVERY_STATE["things"][thing_id] = {}
            DISCOVERY_STATE["things"][thing_id].update({
                "thing_id": thing_id,
                "space_id": space_id,
                "name": tweet.get("Name", thing_id),
                "model": tweet.get("Model", ""),
                "vendor": tweet.get("Vendor", ""),
                "owner": tweet.get("Owner", ""),
                "description": tweet.get("Description", ""),
                "os": tweet.get("OS", ""),
                "last_seen": now
            })
            updated = True

        elif ttype == "Identity_Language":
            if thing_id not in DISCOVERY_STATE["things"]:
                DISCOVERY_STATE["things"][thing_id] = {"thing_id": thing_id, "space_id": space_id}
            ip = tweet.get("IP", sender_ip)
            port = tweet.get("Port", str(DEFAULT_THING_PORT))
            DISCOVERY_STATE["things"][thing_id].update({
                "ip": ip,
                "port": port,
                "network_name": tweet.get("Network Name", ""),
                "communication_language": tweet.get("Communication Language", "Sockets"),
                "last_seen": now
            })
            updated = True

        elif ttype == "Identity_Entity":
            entity_id = tweet.get("ID", tweet.get("Name", "Entity"))
            DISCOVERY_STATE["entities"][entity_id] = {
                "entity_id": entity_id,
                "thing_id": thing_id,
                "name": tweet.get("Name", entity_id),
                "type": tweet.get("Type", "Hardware"),
                "owner": tweet.get("Owner", ""),
                "vendor": tweet.get("Vendor", ""),
                "description": tweet.get("Description", "")
            }
            updated = True

        elif ttype == "Service":
            name = tweet.get("Name")
            if name:
                stype = tweet.get("Type", "Action")
                cat = "Sensor" if stype == "Report" or "read" in name.lower() or "distance" in name.lower() else "Actuator"
                DISCOVERY_STATE["services"][name] = {
                    "name": name,
                    "thing_id": thing_id,
                    "entity_id": tweet.get("Entity ID", "Entity"),
                    "space_id": space_id,
                    "vendor": tweet.get("Vendor", ""),
                    "api": tweet.get("API", f"{name}()"),
                    "type": stype,
                    "category": cat,
                    "app_category": tweet.get("AppCategory", ""),
                    "description": tweet.get("Description", ""),
                    "inputs": tweet.get("Keywords", ""),
                    "num_inputs": 1 if "int" in tweet.get("API", "") else (3 if "r, int y" in tweet.get("API", "") else 0)
                }
                updated = True

        elif ttype == "Relationship":
            rname = tweet.get("Name", f"Rel_{len(DISCOVERY_STATE['relationships'])+1}")
            fs_name = tweet.get("FS name", "")
            ss_name = tweet.get("SS name", "")
            rcat = tweet.get("Category", tweet.get("Type", "Order-based"))
            DISCOVERY_STATE["relationships"][rname] = {
                "name": rname,
                "thing_id": thing_id,
                "space_id": space_id,
                "category": rcat,
                "type": tweet.get("Type", "Order"),
                "description": tweet.get("Description", f"{fs_name} -> {ss_name}"),
                "fs_name": fs_name,
                "ss_name": ss_name,
                "condition": "Success" if "order" in rcat.lower() else "< 10 cm"
            }
            updated = True

    if updated:
        notify_listeners("discovery_update", get_discovery_snapshot())

def _multicast_loop(stop_event):
    """Background listener for Atlas UDP multicast packets"""
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(('', MULTICAST_PORT))
        mreq = struct.pack("4sl", socket.inet_aton(MULTICAST_GROUP), socket.INADDR_ANY)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        sock.settimeout(2.0)
        DISCOVERY_STATE["status"] = "Listening"
    except Exception as e:
        DISCOVERY_STATE["status"] = "Ready (Fallback)"
        return

    while not stop_event.is_set():
        try:
            data, addr = sock.recvfrom(8192)
            if data:
                process_tweet(data.decode('utf-8', errors='replace').strip(), addr[0])
        except socket.timeout:
            continue
        except Exception:
            time.sleep(1)
    if sock:
        sock.close()

def start_discovery_listener():
    """Spawns the background multicast thread"""
    seed_default_space()
    stop_event = threading.Event()
    t = threading.Thread(target=_multicast_loop, args=(stop_event,), daemon=True)
    t.start()
    return stop_event

def get_discovery_snapshot():
    with _state_lock:
        return {
            "status": DISCOVERY_STATE["status"],
            "last_tweet": DISCOVERY_STATE["last_tweet"],
            "first_tweet_received": DISCOVERY_STATE["first_tweet_received"],
            "things": list(DISCOVERY_STATE["things"].values()),
            "services": sorted(list(DISCOVERY_STATE["services"].values()), key=lambda s: s["name"].lower()),
            "relationships": list(DISCOVERY_STATE["relationships"].values())
        }

def call_service(thing_id, service_name, service_inputs="()", log_cb=None):
    """Invokes microservice via TCP unicast socket to port 6668"""
    with _state_lock:
        thing = DISCOVERY_STATE["things"].get(thing_id, {})
    thing_ip = thing.get("ip", "127.0.0.1")
    thing_port = int(thing.get("port", DEFAULT_THING_PORT))
    space_id = thing.get("space_id", DEFAULT_SPACE_ID)

    req_tweet = {
        "Tweet Type": "Service call",
        "Thing ID": thing_id,
        "Space ID": space_id,
        "Service Name": service_name,
        "Service Inputs": service_inputs
    }
    payload = json.dumps(req_tweet)
    if log_cb:
        log_cb(f"[{thing_id}] ---> TCP Call '{service_name}{service_inputs}'")

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(2.5)
            sock.connect((thing_ip, thing_port))
            sock.sendall(payload.encode("utf-8"))
            resp = sock.recv(4096).decode("utf-8", errors="replace").strip()
            if log_cb:
                log_cb(f"[{thing_id}] <--- TCP Response: {resp}")
            try:
                data = json.loads(resp)
                val = data.get("Service Result", data.get("Result", data.get("value", "0")))
                return float(val) if is_number(val) else val
            except Exception:
                m = re.search(r'"Service Result"\s*:\s*"([0-9.-]+)"', resp)
                return float(m.group(1)) if m else 0.0
    except Exception as e:
        if log_cb:
            log_cb(f"[{thing_id}] TCP connection notice ({e}). Using local simulator.")
        return _simulate_service(service_name, service_inputs, log_cb)

def is_number(s):
    try:
        float(s)
        return True
    except (ValueError, TypeError):
        return False

def _simulate_service(service_name, service_inputs, log_cb=None):
    """Fallback local response when Pi is offline"""
    if service_name == "Read_Distance":
        delta = random.uniform(-2.5, 2.5)
        SIMULATED_STATE["distance"] = round(max(2.0, min(25.0, SIMULATED_STATE["distance"] + delta)), 2)
        dist = SIMULATED_STATE["distance"]
        if log_cb:
            log_cb(f"[SIMULATOR] Read_Distance() => {dist} cm")
        return dist
    elif service_name == "Boot_Diagnostics":
        if log_cb:
            log_cb("[SIMULATOR] Boot_Diagnostics(): Red -> Yellow -> Green OK")
        return 0.0
    elif "Red" in service_name:
        SIMULATED_STATE["leds"]["red"] = 1 if "1" in str(service_inputs) else 0
        if log_cb:
            log_cb(f"[SIMULATOR] Red LED = {SIMULATED_STATE['leds']['red']}")
        return 0.0
    elif "Yellow" in service_name:
        SIMULATED_STATE["leds"]["yellow"] = 1 if "1" in str(service_inputs) else 0
        if log_cb:
            log_cb(f"[SIMULATOR] Yellow LED = {SIMULATED_STATE['leds']['yellow']}")
        return 0.0
    elif "Green" in service_name:
        SIMULATED_STATE["leds"]["green"] = 1 if "1" in str(service_inputs) else 0
        if log_cb:
            log_cb(f"[SIMULATOR] Green LED = {SIMULATED_STATE['leds']['green']}")
        return 0.0
    elif "Set_LEDs" in service_name:
        nums = [int(x) for x in re.findall(r'\d+', str(service_inputs))]
        if len(nums) >= 3:
            SIMULATED_STATE["leds"] = {"red": nums[0], "yellow": nums[1], "green": nums[2]}
        if log_cb:
            log_cb(f"[SIMULATOR] Set_LEDs: {SIMULATED_STATE['leds']}")
        return 0.0
    elif "Turn_Off" in service_name:
        SIMULATED_STATE["leds"] = {"red": 0, "yellow": 0, "green": 0}
        if log_cb:
            log_cb("[SIMULATOR] Turn_Off_LEDs: all OFF")
        return 0.0
    return 0.0
