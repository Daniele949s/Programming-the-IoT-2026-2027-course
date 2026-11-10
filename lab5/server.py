#!/usr/bin/env python3
"""
Atlas IoT Application IDE - Backend Server
FDFgroup (Filippo Del Duca, Filippo Gallinella, Daniele Maccagnan)
Programming the IoT - Module 13 & Group Project (Fall 2026)

Features:
- Multicast Discovery Listener on 232.1.1.1:1235
- Service Invocation via Atlas TCP Socket (port 6668)
- Application Manager with .iot file persistence in Atlas working directory
- Execution Engine with lifecycle control (Active, Stopped, Completed)
- Web UI Server (HTTP port 5001)
"""

import os
import sys
import time
import json
import socket
import struct
import select
import threading
import datetime
import re
from http.server import HTTPServer, SimpleHTTPRequestHandler

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5001
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, 'static')
WORKING_DIR = os.path.join(BASE_DIR, 'apps')

MULTICAST_GROUP = "232.1.1.1"
MULTICAST_PORT = 1235
DEFAULT_THING_PORT = 6668
DEFAULT_SPACE_ID = "VSS"

# Ensure working directory exists
os.makedirs(WORKING_DIR, exist_ok=True)

# -------------------------------------------------------------
# Runtime In-Memory State
# -------------------------------------------------------------
DISCOVERY_STATE = {
    "status": "Scanning",
    "last_tweet_time": None,
    "things": {},        # {thing_id: {...}}
    "entities": {},      # {entity_id: {...}}
    "services": {},      # {service_name: {...}}
    "relationships": {}  # {relation_name: {...}}
}

# Active and managed applications
# {app_id: {"name": ..., "title": ..., "code": ..., "status": "active"|"stopped"|"completed"|"error",
#           "start_time": ..., "end_time": ..., "thread": Thread, "stop_event": Event, "logs": [...]}}
MANAGED_APPS = {}
SYSTEM_LOGS = []
LOG_LOCK = threading.Lock()

def add_log(message, app_id=None):
    """Appends a timestamped log entry to system and optionally app-specific log"""
    timestamp = datetime.datetime.now().strftime("%H:%M:%S")
    formatted = f"[{timestamp}] {message}"
    with LOG_LOCK:
        SYSTEM_LOGS.append(formatted)
        if len(SYSTEM_LOGS) > 300:
            SYSTEM_LOGS.pop(0)
            
        if app_id and app_id in MANAGED_APPS:
            MANAGED_APPS[app_id]["logs"].append(formatted)
            if len(MANAGED_APPS[app_id]["logs"]) > 200:
                MANAGED_APPS[app_id]["logs"].pop(0)
    print(formatted)

# Seed initial fallback discovery data so the IDE is instantly usable out of the box
def seed_default_space():
    thing_id = "RPi_1"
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
        "last_seen": datetime.datetime.now().isoformat()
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

seed_default_space()

# -------------------------------------------------------------
# Multicast Tweet Listener
# -------------------------------------------------------------
def multicast_listener():
    """Background listener for Atlas Multicast Tweets on 232.1.1.1:1235"""
    add_log(f"[Discovery] Initializing Multicast Listener on {MULTICAST_GROUP}:{MULTICAST_PORT}...")
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(('', MULTICAST_PORT))
        mreq = struct.pack("4sl", socket.inet_aton(MULTICAST_GROUP), socket.INADDR_ANY)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        sock.settimeout(2.0)
        DISCOVERY_STATE["status"] = "Listening"
        add_log("[Discovery] Multicast listener bound successfully. Listening for live tweets...")
    except Exception as e:
        DISCOVERY_STATE["status"] = "Ready (Local fallback)"
        add_log(f"[Discovery] Could not bind multicast socket ({e}). Using local space fallback.")
        return

    while True:
        try:
            data, addr = sock.recvfrom(8192)
            if not data:
                continue
            text = data.decode('utf-8', errors='replace').strip()
            process_tweet(text, addr[0])
        except socket.timeout:
            continue
        except Exception as e:
            time.sleep(1)

def process_tweet(tweet_text, sender_ip):
    """Parses and incorporates tweet into DISCOVERY_STATE"""
    try:
        tweet = json.loads(tweet_text)
    except Exception:
        return

    ttype = tweet.get("Tweet Type", "")
    thing_id = tweet.get("Thing ID", "RPi_1")
    space_id = tweet.get("Space ID", DEFAULT_SPACE_ID)
    now = datetime.datetime.now().isoformat()
    DISCOVERY_STATE["last_tweet_time"] = now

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
        add_log(f"[Tweet Heard] Identity_Thing -> {thing_id} ({tweet.get('Name')})")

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
        add_log(f"[Tweet Heard] Identity_Language -> {thing_id} at {ip}:{port}")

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
        add_log(f"[Tweet Heard] Identity_Entity -> {entity_id} on {thing_id}")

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
            add_log(f"[Tweet Heard] Service -> {name} ({cat}) on {thing_id}")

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
        add_log(f"[Tweet Heard] Relationship -> {rname} ({fs_name} -> {ss_name})")

# -------------------------------------------------------------
# Atlas TCP Service Call Client
# -------------------------------------------------------------
# Fallback state for local simulation if live Atlas Thing is not reachable
SIMULATED_STATE = {
    "distance": 12.0,
    "leds": {"red": 0, "yellow": 0, "green": 0}
}

def call_service(thing_id, service_name, service_inputs="()", app_id=None):
    """
    Sends a Service Call tweet over TCP unicast (port 6668) to the target Atlas Thing.
    Returns parsed result float or string, and updates logs.
    """
    thing = DISCOVERY_STATE["things"].get(thing_id, {})
    thing_ip = thing.get("ip", "127.0.0.1")
    thing_port = int(thing.get("port", DEFAULT_THING_PORT))
    space_id = thing.get("space_id", DEFAULT_SPACE_ID)

    request_tweet = {
        "Tweet Type": "Service call",
        "Thing ID": thing_id,
        "Space ID": space_id,
        "Service Name": service_name,
        "Service Inputs": service_inputs
    }
    payload = json.dumps(request_tweet)
    add_log(f"[{thing_id}] ---> Calling '{service_name}{service_inputs}'", app_id)

    # Attempt real TCP connection to Atlas Thing
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(2.5)
            sock.connect((thing_ip, thing_port))
            sock.sendall(payload.encode("utf-8"))
            response = sock.recv(4096).decode("utf-8", errors="replace").strip()
            add_log(f"[{thing_id}] <--- Response: {response}", app_id)
            try:
                data = json.loads(response)
                val = data.get("Service Result", data.get("Result", data.get("value", "0")))
                return float(val) if is_number(val) else val
            except Exception:
                m = re.search(r'"Service Result"\s*:\s*"([0-9.-]+)"', response)
                if m:
                    return float(m.group(1))
                return 0.0
    except Exception as e:
        # Fallback simulation if Atlas server is not reachable
        add_log(f"[{thing_id}] Notice: TCP call unreachable ({e}). Using simulated response.", app_id)
        return simulate_local_service(service_name, service_inputs, app_id)

def is_number(s):
    try:
        float(s)
        return True
    except (ValueError, TypeError):
        return False

def simulate_local_service(service_name, service_inputs, app_id=None):
    """Fallback local response when Pi is offline"""
    import random
    if service_name == "Read_Distance":
        delta = random.uniform(-2.5, 2.5)
        SIMULATED_STATE["distance"] = round(max(2.0, min(24.0, SIMULATED_STATE["distance"] + delta)), 2)
        dist = SIMULATED_STATE["distance"]
        add_log(f"[SIMULATOR] Read_Distance() => {dist} cm", app_id)
        return dist
    elif service_name == "Boot_Diagnostics":
        add_log("[SIMULATOR] Boot_Diagnostics() completed: LEDs cycled.", app_id)
        return 0.0
    elif "Red" in service_name:
        SIMULATED_STATE["leds"]["red"] = 1 if "1" in str(service_inputs) else 0
        add_log(f"[SIMULATOR] Red LED = {SIMULATED_STATE['leds']['red']}", app_id)
        return 0.0
    elif "Yellow" in service_name:
        SIMULATED_STATE["leds"]["yellow"] = 1 if "1" in str(service_inputs) else 0
        add_log(f"[SIMULATOR] Yellow LED = {SIMULATED_STATE['leds']['yellow']}", app_id)
        return 0.0
    elif "Green" in service_name:
        SIMULATED_STATE["leds"]["green"] = 1 if "1" in str(service_inputs) else 0
        add_log(f"[SIMULATOR] Green LED = {SIMULATED_STATE['leds']['green']}", app_id)
        return 0.0
    elif "Set_LEDs" in service_name:
        nums = [int(x) for x in re.findall(r'\d+', str(service_inputs))]
        if len(nums) >= 3:
            SIMULATED_STATE["leds"] = {"red": nums[0], "yellow": nums[1], "green": nums[2]}
        add_log(f"[SIMULATOR] LEDs state: {SIMULATED_STATE['leds']}", app_id)
        return 0.0
    elif "Turn_Off" in service_name:
        SIMULATED_STATE["leds"] = {"red": 0, "yellow": 0, "green": 0}
        add_log("[SIMULATOR] All LEDs turned off.", app_id)
        return 0.0
    return 0.0

# -------------------------------------------------------------
# Rule Parser & Application Execution Engine
# -------------------------------------------------------------
def parse_call_string(call_str):
    """
    Parses a call expression like 'RPi_1.Read_Distance()' or 'Set_Red_LED(1)'
    Returns (thing_id, service_name, formatted_inputs)
    """
    call_str = call_str.strip().replace("CALL ", "").strip()
    if '(' not in call_str:
        return None, None, "()"
    
    prefix, rest = call_str.split('(', 1)
    args = rest.rstrip(')').strip()
    formatted_inputs = f"({args})" if args else "()"
    
    if '.' in prefix:
        thing_id, service_name = prefix.split('.', 1)
    else:
        thing_id = "RPi_1"
        service_name = prefix
        
    return thing_id.strip(), service_name.strip(), formatted_inputs

def execute_single_rule(rule_text, app_id=None):
    """
    Executes a single IDE rule:
    1. Condition-based: IF <sensor> <op> <val> DO <act1> [ELSE DO <act2>]
    2. Order-based: RUN <act1> THEN <act2>
    3. Direct call: CALL <act> or <act>()
    """
    rule = rule_text.strip()
    if not rule or rule.startswith('#'):
        return {"status": "skipped"}

    add_log(f"Executing: {rule}", app_id)

    # Type 3: Condition-Based
    if rule.upper().startswith("IF ") and " DO " in rule:
        # Syntax: IF cond DO action [ELSE DO else_action]
        after_if = rule[3:].strip()
        cond_part, do_part = after_if.split(" DO ", 1)
        else_action = None
        if " ELSE DO " in do_part:
            do_action, else_action = do_part.split(" ELSE DO ", 1)
        elif " ELSE " in do_part:
            do_action, else_action = do_part.split(" ELSE ", 1)
            else_action = else_action.replace("DO ", "", 1).strip()
        else:
            do_action = do_part

        # Evaluate condition
        matched_op = None
        for op in ['<=', '>=', '!=', '==', '<', '>']:
            if op in cond_part:
                matched_op = op
                break

        if not matched_op:
            add_log(f"[Syntax Error] No valid comparison operator in: {cond_part}", app_id)
            return {"status": "error", "error": "Invalid condition operator"}

        sensor_call, thresh_str = cond_part.split(matched_op, 1)
        t_id, s_name, s_args = parse_call_string(sensor_call)
        val = call_service(t_id, s_name, s_args, app_id)
        try:
            val_f = float(val)
            thresh_f = float(thresh_str.strip())
            cond_met = eval(f"{val_f} {matched_op} {thresh_f}")
            add_log(f"Condition ({val_f} {matched_op} {thresh_f}) evaluated to: {cond_met}", app_id)
        except Exception as e:
            add_log(f"Condition evaluation error: {e}", app_id)
            cond_met = False

        if cond_met:
            add_log(f"-> Executing DO branch: {do_action.strip()}", app_id)
            t_id2, s_name2, s_args2 = parse_call_string(do_action)
            call_service(t_id2, s_name2, s_args2, app_id)
        elif else_action:
            add_log(f"-> Executing ELSE branch: {else_action.strip()}", app_id)
            t_id3, s_name3, s_args3 = parse_call_string(else_action)
            call_service(t_id3, s_name3, s_args3, app_id)
        return {"status": "ok", "condition_met": cond_met}

    # Type 2: Order-Based
    elif " THEN " in rule.upper():
        clean = re.sub(r'^RUN\s+', '', rule, flags=re.IGNORECASE)
        parts = re.split(r'\s+THEN\s+', clean, flags=re.IGNORECASE)
        for idx, step in enumerate(parts):
            add_log(f"Step {idx+1}/{len(parts)}: {step.strip()}", app_id)
            t_id, s_name, s_args = parse_call_string(step)
            call_service(t_id, s_name, s_args, app_id)
        return {"status": "ok"}

    # Type 1 / Direct Service Call
    else:
        t_id, s_name, s_args = parse_call_string(rule)
        res = call_service(t_id, s_name, s_args, app_id)
        return {"status": "ok", "result": res}

def app_worker_thread(app_id):
    """Lifecycle worker thread for a running application"""
    app = MANAGED_APPS[app_id]
    stop_event = app["stop_event"]
    code = app.get("code", "")
    interval = float(app.get("interval_sec", 0.5))
    is_loop = (app.get("type") == "loop") or ("LOOP:" in code.upper())

    add_log(f"[App Started] '{app['name']}' (Type: {app.get('type')})", app_id)

    # Separate initialization steps from loop body
    lines = [l.strip() for l in code.split('\n') if l.strip() and not l.strip().startswith('#')]
    init_lines = []
    loop_lines = []
    in_loop_section = False

    for line in lines:
        if line.upper() == "LOOP:":
            in_loop_section = True
            is_loop = True
            continue
        if in_loop_section:
            loop_lines.append(line)
        else:
            init_lines.append(line)

    try:
        # Run initialization/sequential statements
        for line in init_lines:
            if stop_event.is_set():
                break
            execute_single_rule(line, app_id)
            time.sleep(0.1)

        # Run loop section if specified
        if is_loop and (loop_lines or not init_lines):
            active_loop_code = loop_lines if loop_lines else init_lines
            while not stop_event.is_set():
                for line in active_loop_code:
                    if stop_event.is_set():
                        break
                    execute_single_rule(line, app_id)
                time.sleep(interval)

        # If it reached here without being stopped by user, it completed naturally
        if not stop_event.is_set():
            app["status"] = "completed"
            app["end_time"] = datetime.datetime.now().strftime("%H:%M:%S")
            add_log(f"[App Completed] '{app['name']}' finished execution.", app_id)
        else:
            app["status"] = "stopped"
            app["end_time"] = datetime.datetime.now().strftime("%H:%M:%S")
            add_log(f"[App Stopped] '{app['name']}' stopped by user.", app_id)

    except Exception as e:
        app["status"] = "error"
        app["end_time"] = datetime.datetime.now().strftime("%H:%M:%S")
        add_log(f"[App Error] '{app['name']}': {e}", app_id)
    finally:
        # Perform cleanup: turn off LEDs to leave hardware in safe state
        call_service("RPi_1", "Turn_Off_LEDs", "()", app_id)

# -------------------------------------------------------------
# App File Manager (.iot storage)
# -------------------------------------------------------------
def sanitize_app_filename(filename):
    """Enforces .iot extension and sanitizes filename"""
    filename = os.path.basename(filename).strip()
    # Strip any directory pathing
    filename = re.sub(r'[^a-zA-Z0-9._-]', '_', filename)
    if not filename.endswith('.iot'):
        filename += '.iot'
    return filename

def scan_saved_apps():
    """Scans Atlas working directory for .iot application files"""
    saved = []
    if not os.path.exists(WORKING_DIR):
        return saved
    for fname in sorted(os.listdir(WORKING_DIR)):
        if fname.endswith('.iot'):
            fpath = os.path.join(WORKING_DIR, fname)
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    data["filename"] = fname
                    saved.append(data)
            except Exception:
                saved.append({
                    "filename": fname,
                    "name": fname,
                    "title": fname,
                    "description": "Standard Atlas IoT App",
                    "code": "",
                    "type": "sequential"
                })
    return saved

def save_app_file(data):
    """Saves app JSON to disk in WORKING_DIR with .iot extension"""
    raw_name = data.get("name") or data.get("title") or "new_app"
    filename = sanitize_app_filename(raw_name)
    fpath = os.path.join(WORKING_DIR, filename)

    now = datetime.datetime.now().isoformat()
    app_payload = {
        "name": filename,
        "title": data.get("title", filename),
        "description": data.get("description", ""),
        "type": data.get("type", "sequential"),
        "interval_sec": float(data.get("interval_sec", 0.5)),
        "code": data.get("code", ""),
        "created_at": data.get("created_at", now),
        "updated_at": now
    }
    with open(fpath, 'w', encoding='utf-8') as f:
        json.dump(app_payload, f, indent=2)
    add_log(f"[App Manager] Saved '{filename}' to Atlas working directory.")
    return app_payload

def delete_app_file(filename):
    """Deletes app file from disk and stops it if running"""
    filename = sanitize_app_filename(filename)
    fpath = os.path.join(WORKING_DIR, filename)
    
    # Stop if currently running
    if filename in MANAGED_APPS:
        stop_managed_app(filename)
        del MANAGED_APPS[filename]

    if os.path.exists(fpath):
        os.remove(fpath)
        add_log(f"[App Manager] Deleted '{filename}'.")
        return True
    return False

def activate_managed_app(app_data):
    """Starts the execution lifecycle for an app"""
    name = app_data.get("filename") or sanitize_app_filename(app_data.get("name", "app.iot"))
    
    # If already running, stop previous instance
    if name in MANAGED_APPS and MANAGED_APPS[name]["status"] == "active":
        stop_managed_app(name)
        time.sleep(0.3)

    stop_event = threading.Event()
    now_str = datetime.datetime.now().strftime("%H:%M:%S")
    
    app_entry = {
        "id": name,
        "name": name,
        "title": app_data.get("title", name),
        "description": app_data.get("description", ""),
        "type": app_data.get("type", "sequential"),
        "interval_sec": app_data.get("interval_sec", 0.5),
        "code": app_data.get("code", ""),
        "status": "active",
        "start_time": now_str,
        "end_time": None,
        "stop_event": stop_event,
        "logs": []
    }
    
    worker = threading.Thread(target=app_worker_thread, args=(name,), daemon=True)
    app_entry["thread"] = worker
    MANAGED_APPS[name] = app_entry
    worker.start()
    return app_entry

def stop_managed_app(app_id):
    """Stops an active application gracefully"""
    if app_id in MANAGED_APPS:
        entry = MANAGED_APPS[app_id]
        if entry["status"] == "active":
            entry["stop_event"].set()
            entry["status"] = "stopped"
            entry["end_time"] = datetime.datetime.now().strftime("%H:%M:%S")
            add_log(f"[App Manager] Requested STOP for '{entry['name']}'", app_id)
            return True
    return False

# -------------------------------------------------------------
# HTTP Request Handler & REST API
# -------------------------------------------------------------
class IDEHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def send_json(self, data, status_code=200):
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode('utf-8'))

    def do_GET(self):
        if self.path == '/api/info':
            # Space metadata and host address
            host_ip = "127.0.0.1"
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.connect(("8.8.8.8", 80))
                host_ip = s.getsockname()[0]
                s.close()
            except Exception:
                pass
            info = {
                "space_id": DEFAULT_SPACE_ID,
                "ide_address": f"http://{host_ip}:{PORT}",
                "host_ip": host_ip,
                "port": PORT,
                "working_dir": WORKING_DIR,
                "discovery_status": DISCOVERY_STATE["status"],
                "last_tweet": DISCOVERY_STATE["last_tweet_time"]
            }
            self.send_json(info)

        elif self.path == '/api/things':
            things_list = list(DISCOVERY_STATE["things"].values())
            self.send_json({"things": things_list})

        elif self.path == '/api/services':
            # Sorted alphabetically as requested by Requirement 2
            svcs = list(DISCOVERY_STATE["services"].values())
            svcs.sort(key=lambda s: s.get("name", "").lower())
            self.send_json({"services": svcs})

        elif self.path == '/api/relationships':
            rels = list(DISCOVERY_STATE["relationships"].values())
            self.send_json({"relationships": rels})

        elif self.path == '/api/apps':
            apps = scan_saved_apps()
            self.send_json({"apps": apps, "working_dir": WORKING_DIR})

        elif self.path == '/api/status':
            # Bottom status panel data: all active/stopped/completed apps + recent logs
            apps_summary = []
            for k, v in MANAGED_APPS.items():
                apps_summary.append({
                    "id": v["id"],
                    "name": v["name"],
                    "title": v.get("title", v["name"]),
                    "status": v["status"],
                    "start_time": v["start_time"],
                    "end_time": v.get("end_time"),
                    "type": v.get("type", "sequential")
                })
            self.send_json({
                "apps": apps_summary,
                "system_logs": SYSTEM_LOGS[-50:],
                "led_state": SIMULATED_STATE["leds"]
            })

        else:
            # Fallback to serving static dashboard files (index.html, style.css, app.js)
            super().do_GET()

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(length).decode('utf-8')) if length else {}

        if self.path == '/api/apps/save':
            saved = save_app_file(body)
            self.send_json({"status": "saved", "app": saved})

        elif self.path == '/api/apps/delete':
            fname = body.get("filename")
            ok = delete_app_file(fname)
            self.send_json({"status": "ok" if ok else "error"})

        elif self.path == '/api/apps/activate':
            entry = activate_managed_app(body)
            self.send_json({"status": "activated", "app": {
                "name": entry["name"],
                "status": entry["status"],
                "start_time": entry["start_time"]
            }})

        elif self.path == '/api/apps/stop':
            app_id = body.get("name") or body.get("id")
            ok = stop_managed_app(app_id)
            self.send_json({"status": "stopped" if ok else "error"})

        elif self.path == '/api/execute':
            # Quick run of code snippet in editor
            code = body.get("code", "")
            res = execute_single_rule(code)
            self.send_json({"status": "ok", "result": res})

        elif self.path == '/api/turn_off':
            call_service("RPi_1", "Turn_Off_LEDs", "()")
            self.send_json({"status": "ok"})

        elif self.path == '/api/reset_space':
            seed_default_space()
            self.send_json({"status": "reset"})

        else:
            self.send_json({"error": "Unknown endpoint"}, 404)

def main():
    print("=" * 65)
    print(" Atlas IoT Application IDE - Group Project (FDFgroup)")
    print(f" Serving on http://localhost:{PORT}")
    print(f" Atlas Working Directory: {WORKING_DIR}")
    print("=" * 65)

    # Start Multicast Listener daemon
    t_listener = threading.Thread(target=multicast_listener, daemon=True)
    t_listener.start()

    server = HTTPServer(('0.0.0.0', PORT), IDEHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping IDE server...")
        # Graceful cleanup of any running apps
        for app_id in list(MANAGED_APPS.keys()):
            stop_managed_app(app_id)
        call_service("RPi_1", "Turn_Off_LEDs", "()")
        server.server_close()

if __name__ == '__main__':
    main()
