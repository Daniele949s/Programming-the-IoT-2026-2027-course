#!/usr/bin/env python3

import os
import re
import sys
import json
import time
import socket
import subprocess
import threading
import webbrowser
from urllib.parse import urlparse, parse_qs
from threading import Timer
from http.server import HTTPServer, SimpleHTTPRequestHandler

PORT = 5001
RPI_IP = "127.0.0.1"

# Supporta sia `python3 server.py 5001 <RPI_IP>` sia `python3 server.py <RPI_IP> 5001`
for arg in sys.argv[1:]:
    if arg.isdigit():
        PORT = int(arg)
    elif "." in arg or arg not in ["localhost", "127.0.0.1"]:
        RPI_IP = arg
ATLAS_PORT = 6668

# Directory di lavoro fissa Atlas (Requirement 4)
APPS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'apps')
os.makedirs(APPS_DIR, exist_ok=True)

# Strutture dati dinamiche: popolate ESCLUSIVAMENTE dai Tweet di Atlas
DISCOVERED_THINGS = {}
REGISTERED_SERVICES = []
DISCOVERED_RELATIONSHIPS = []

# Telemetria generica dinamica: sensori e attuatori (non cablata su un device specifico)
DEVICE_TELEMETRY = {
    "sensors": {},    # key: "RPi_1.Read_Distance" -> {thing, entity, service, value, updated_at}
    "actuators": {}   # key: "RPi_1.Set_Red_LED" -> {thing, entity, service, state, updated_at}
}

# Status Panel Lifecycle Manager (si azzera ad ogni riavvio dell'IDE come da PDF)
ACTIVE_APPS = {}
EXEC_LOCK = threading.Lock()

def get_all_local_ips():
    """Restituisce tutti gli indirizzi IPv4 locali non-loopback (es. Wi-Fi en0, Ethernet)"""
    ips = set()
    try:
        out = subprocess.check_output(['ifconfig'], text=True, stderr=subprocess.DEVNULL)
        for match in re.finditer(r'inet (\d+\.\d+\.\d+\.\d+)', out):
            ip = match.group(1)
            if not ip.startswith('127.'):
                ips.add(ip)
    except Exception:
        pass
    return sorted(ips)

def get_local_ip():
    """Recupera l'IP locale della macchina Edge sulla rete verso il Raspberry/LAN"""
    targets = [(RPI_IP, ATLAS_PORT)] if RPI_IP not in ["127.0.0.1", "localhost"] else []
    targets.append(("8.8.8.8", 80))
    for host, port in targets:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((host, port))
                ip = s.getsockname()[0]
                if ip and not ip.startswith("127."):
                    return ip
        except Exception:
            continue
    all_ips = get_all_local_ips()
    return all_ips[0] if all_ips else "127.0.0.1"

# -------------------------------------------------------------
# CHIAMATA AD ATLAS CON CONTROLLI DI VALIDAZIONE RIGOROSI
# -------------------------------------------------------------
def call_atlas(service_name, inputs=None, thing_id="RPi_1"):
    """Invia un tweet di Service Call via socket TCP ad Atlas Middleware (porta 6668)"""
    if inputs is None:
        inputs = []
    elif not isinstance(inputs, list):
        inputs = [inputs]

    # 1. Verifica se il servizio è registrato tra quelli scoperti
    found_service = None
    for s in REGISTERED_SERVICES:
        if s.get("name") == service_name and s.get("thing", thing_id) == thing_id:
            found_service = s
            break

    # Se ci sono servizi registrati ma quello richiesto NON è tra essi, gestisci l'errore (ELSE)
    if not found_service and len(REGISTERED_SERVICES) > 0:
        error_msg = f"Servizio '{service_name}' non disponibile o non registrato per il Thing '{thing_id}'"
        print(f"[Atlas Warning] {error_msg}")
        return {"error": error_msg, "status": "unavailable"}

    entity_id = found_service.get("entity", "DefaultEntity") if found_service else "DefaultEntity"
    service_type = found_service.get("type", "Actuator") if found_service else "Actuator"

    space_id = DISCOVERED_THINGS.get(thing_id, {}).get("space", "VSS")
    args_repr = ",".join(str(x) for x in inputs)
    service_inputs_str = f"({args_repr})"
    api_str = f"{service_name}({args_repr})" if inputs else f"{service_name}()"

    tweet = {
        "Tweet Type": "Service call",
        "Thing ID": thing_id,
        "Space ID": space_id,
        "Entity ID": entity_id,
        "Service Name": service_name,
        "Service Inputs": service_inputs_str,
        "API": api_str
    }

    # Se è un attuatore (o chiamata con parametri), aggiorna la telemetria dinamica
    telemetry_key = f"{thing_id}.{service_name}"
    state_display = inputs[0] if len(inputs) == 1 else (inputs if inputs else "Triggered")
    if service_type == "Actuator" or len(inputs) > 0:
        DEVICE_TELEMETRY["actuators"][telemetry_key] = {
            "thing": thing_id,
            "entity": entity_id,
            "service": service_name,
            "state": state_display,
            "updated_at": time.strftime("%H:%M:%S")
        }

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(3.0)
            target_ip = DISCOVERED_THINGS.get(thing_id, {}).get("ip", RPI_IP)
            target_port = int(DISCOVERED_THINGS.get(thing_id, {}).get("port", ATLAS_PORT))
            s.connect((target_ip, target_port))
            payload = json.dumps(tweet) + "\n"
            s.sendall(payload.encode('utf-8'))
            raw_data = s.recv(4096).decode('utf-8', errors='ignore').strip('\x00 \r\n\t')
            print(f"[Atlas Call] {thing_id}.{service_name}{service_inputs_str} -> {raw_data}")

            if not raw_data:
                return {"status": "ok"}

            parsed_val = None
            try:
                s_idx = raw_data.find('{')
                e_idx = raw_data.rfind('}')
                json_part = raw_data[s_idx:e_idx + 1] if (s_idx != -1 and e_idx >= s_idx) else raw_data
                data = json.loads(json_part)
                if isinstance(data, dict):
                    for k in ["Service Result", "value", "Value", "Result", "result", "Response", "response"]:
                        if k in data:
                            parsed_val = data[k]
                            break
                    if isinstance(parsed_val, str):
                        val_clean = parsed_val.strip()
                        if val_clean in ["", "NULL", "null", "No Result", "None", "void"]:
                            parsed_val = None
                        else:
                            try:
                                parsed_val = float(val_clean)
                            except ValueError:
                                parsed_val = val_clean
                else:
                    parsed_val = data
            except Exception:
                try:
                    parsed_val = float(raw_data)
                except ValueError:
                    parsed_val = raw_data if raw_data else None

            # Se il servizio è un sensore e ritorna un valore, aggiorna la telemetria dinamica
            if parsed_val is not None and service_type == "Sensor":
                DEVICE_TELEMETRY["sensors"][telemetry_key] = {
                    "thing": thing_id,
                    "entity": entity_id,
                    "service": service_name,
                    "value": parsed_val,
                    "updated_at": time.strftime("%H:%M:%S")
                }
                return {"status": "ok", "value": parsed_val}

            if parsed_val is not None:
                return {"status": "ok", "value": parsed_val}
            return {"status": "ok"}

    except Exception as e:
        err_str = f"Chiamata a {thing_id}.{service_name} fallita: {e}"
        print(f"[Atlas Error] {err_str}")
        return {"error": err_str}

# -------------------------------------------------------------
# PROXY DINAMICO
# -------------------------------------------------------------
class RPiProxy:
    """Intercetta a runtime qualsiasi metodo chiamato dal codice generato da Blockly"""
    def __init__(self, thing_id, logs):
        self._thing_id = thing_id
        self._logs = logs

    def __getattr__(self, service_name):
        def dynamic_service_caller(*args):
            args_str = ", ".join(str(a) for a in args)
            self._logs.append(f"Atlas Call: {self._thing_id}.{service_name}({args_str})")
            
            res = call_atlas(service_name, list(args), thing_id=self._thing_id)
            
            if isinstance(res, dict) and "error" in res:
                self._logs.append(f"  -> Error: {res['error']}")
                return None

            val = res.get("value") if isinstance(res, dict) else res
            if val is not None:
                self._logs.append(f"  -> Result: {val}")
                return val
            return res
        return dynamic_service_caller

# -------------------------------------------------------------
# ESECUZIONE CODICE PYTHON
# -------------------------------------------------------------
def execute_app_code(code):
    """Esegue il codice Python generato da Blockly in un ambiente sandbox dinamico"""
    logs = []

    things_scope = {tid: RPiProxy(tid, logs) for tid in DISCOVERED_THINGS}
    if "RPi_1" not in things_scope:
        things_scope["RPi_1"] = RPiProxy("RPi_1", logs)

    env = {
        **things_scope,
        "time": time,
        "__builtins__": {
            "range": range, "len": len, "float": float, "int": int, "str": str,
            "bool": bool, "min": min, "max": max, "abs": abs,
            "print": lambda *a: logs.append(" ".join(str(x) for x in a))
        }
    }

    try:
        with EXEC_LOCK:
            exec(code, env)
    except Exception as e:
        logs.append(f"[Execution Error]: {e}")

    return {
        "telemetry": DEVICE_TELEMETRY,
        "logs": logs
    }

# -------------------------------------------------------------
# APP MANAGER (Requirement 4: SAVE, UPLOAD, ACTIVATE, STOP, DELETE)
# -------------------------------------------------------------
def sanitize_iot_filename(filename):
    """Garantisce l'estensione .iot come specificato nei Requisiti 2 e 4 del PDF"""
    filename = filename.strip()
    if not filename.endswith('.iot'):
        filename = filename + '.iot'
    safe_chars = "".join(c for c in filename if c.isalnum() or c in "._-")
    return safe_chars or "app.iot"

def get_saved_apps():
    """Scansiona l'Atlas working directory all'avvio e ad ogni richiesta"""
    apps = []
    if os.path.exists(APPS_DIR):
        for fname in os.listdir(APPS_DIR):
            if fname.endswith('.iot'):
                fpath = os.path.join(APPS_DIR, fname)
                try:
                    with open(fpath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        apps.append({
                            "filename": fname,
                            "name": data.get("name", fname[:-4]),
                            "updated_at": data.get("updated_at", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(fpath))))
                        })
                except Exception:
                    apps.append({
                        "filename": fname,
                        "name": fname[:-4],
                        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(fpath)))
                    })
    return sorted(apps, key=lambda x: x["name"].lower())

def save_app_file(data):
    """SAVE APP: salva un'app .iot nella cartella di lavoro Atlas"""
    raw_name = data.get("filename") or data.get("name") or "new_app"
    filename = sanitize_iot_filename(raw_name)
    app_name = data.get("name") or filename[:-4]

    payload = {
        "name": app_name,
        "filename": filename,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "blockly_state": data.get("blockly_state", {}),
        "code": data.get("code", "")
    }

    fpath = os.path.join(APPS_DIR, filename)
    with open(fpath, 'w', encoding='utf-8') as f:
        json.dump(payload, f, indent=2)

    print(f"[App Manager] App salvata in: {fpath}")
    return {"status": "saved", "filename": filename, "name": app_name, "updated_at": payload["updated_at"]}

def activate_app(filename):
    """ACTIVATE: avvia l'app in background e aggiorna lo Status Panel"""
    filename = sanitize_iot_filename(filename)
    fpath = os.path.join(APPS_DIR, filename)
    if not os.path.exists(fpath):
        return {"error": f"File {filename} non trovato"}

    with open(fpath, 'r', encoding='utf-8') as f:
        app_data = json.load(f)

    code = app_data.get("code", "")
    app_name = app_data.get("name", filename[:-4])

    if filename in ACTIVE_APPS and ACTIVE_APPS[filename]["status"] == "active":
        stop_app(filename)

    stop_event = threading.Event()
    start_time_str = time.strftime("%H:%M:%S")

    entry = {
        "id": filename,
        "filename": filename,
        "name": app_name,
        "start_time": start_time_str,
        "status": "active",
        "stop_event": stop_event
    }
    ACTIVE_APPS[filename] = entry

    def run_thread():
        logs = []
        things = {tid: RPiProxy(tid, logs) for tid in DISCOVERED_THINGS}
        if "RPi_1" not in things:
            things["RPi_1"] = RPiProxy("RPi_1", logs)

        def is_stopped():
            return stop_event.is_set()

        def safe_sleep(seconds):
            step = 0.1
            elapsed = 0
            while elapsed < seconds and not stop_event.is_set():
                time.sleep(step)
                elapsed += step

        env = {
            **things,
            "time": time,
            "sleep": safe_sleep,
            "is_stopped": is_stopped,
            "__builtins__": {
                "range": range, "len": len, "float": float, "int": int, "str": str,
                "bool": bool, "min": min, "max": max, "abs": abs,
                "print": lambda *a: logs.append(" ".join(str(x) for x in a))
            }
        }

        try:
            exec(code, env)
            if not stop_event.is_set():
                entry["status"] = "completed"
                print(f"[App Lifecycle] {app_name} terminata spontaneamente -> Completed")
        except Exception as e:
            print(f"[App Execution Error] {app_name}: {e}")
            if not stop_event.is_set():
                entry["status"] = "stopped"

    th = threading.Thread(target=run_thread, daemon=True)
    entry["thread"] = th
    th.start()
    print(f"[App Lifecycle] {app_name} attivata alle {start_time_str} -> active")
    return {"status": "activated", "app": {"id": filename, "name": app_name, "start_time": start_time_str, "status": "active"}}

def cleanup_discovered_actuators():
    """Pulizia dinamica degli attuatori attivi alla fermata dell'esecuzione/app"""
    with EXEC_LOCK:
        bulk_reset_called = False
        for s in REGISTERED_SERVICES:
            s_name = s.get("name", "").lower()
            if s.get("type") == "Actuator" and s.get("inputs", 0) == 0 and any(k in s_name for k in ["turn_off", "turnoff", "reset", "stop_all", "off"]):
                call_atlas(s["name"], [], thing_id=s.get("thing", "RPi_1"))
                bulk_reset_called = True

        for key, info in list(DEVICE_TELEMETRY.get("actuators", {}).items()):
            state = info.get("state")
            if state not in [0, "0", "Ready", "OFF (0)"]:
                svc_name = info.get("service")
                thing_id = info.get("thing", "RPi_1")
                svc_meta = next((s for s in REGISTERED_SERVICES if s.get("name") == svc_name and s.get("thing") == thing_id), None)
                if not bulk_reset_called and svc_meta and svc_meta.get("inputs") == 1:
                    call_atlas(svc_name, [0], thing_id=thing_id)
                else:
                    info["state"] = "OFF (0)" if bulk_reset_called else "Ready"
                    info["updated_at"] = time.strftime("%H:%M:%S")

def stop_app(filename):
    """STOP: arresta l'app e pulisce i servizi attivi"""
    if filename in ACTIVE_APPS:
        entry = ACTIVE_APPS[filename]
        if entry["status"] == "active":
            entry["stop_event"].set()
            entry["status"] = "stopped"
            if "thread" in entry and entry["thread"].is_alive():
                entry["thread"].join(timeout=2.0)

            cleanup_discovered_actuators()

            print(f"[App Lifecycle] {entry['name']} arrestata -> stopped")
            return {"status": "stopped", "telemetry": DEVICE_TELEMETRY}
        elif entry["status"] == "completed":
            return {"error": "L'app è già terminata spontaneamente (Completed)"}
    return {"status": "inactive"}

def delete_app(filename):
    """DELETE: rimuove l'app dall'IDE e dallo storage locale"""
    stop_app(filename)
    if filename in ACTIVE_APPS:
        del ACTIVE_APPS[filename]
    fpath = os.path.join(APPS_DIR, filename)
    if os.path.exists(fpath):
        os.remove(fpath)
        print(f"[App Manager] Eliminato file {filename} dalla working directory")
        return {"status": "deleted"}
    return {"error": "File non trovato"}

def get_app_statuses():
    """Restituisce lo stato delle app per lo Status Panel"""
    return [
        {
            "id": v["id"],
            "filename": v["filename"],
            "name": v["name"],
            "start_time": v["start_time"],
            "status": v["status"]
        }
        for v in ACTIVE_APPS.values()
    ]

# -------------------------------------------------------------
# DISCOVERY TWEET ATLAS (UDP Multicast)
# -------------------------------------------------------------
def process_tweet(tweet, source_ip=None):
    """Elabora un tweet JSON ricevuto nello smart space"""
    tweet_type = tweet.get("Tweet Type") or tweet.get("tweet_type") or tweet.get("Type") or ""
    thing_id = tweet.get("Thing ID") or tweet.get("Thing_ATID") or tweet.get("thing_id") or "RPi_1"

    tweet_ip = tweet.get("IP") or source_ip
    if tweet_ip:
        global RPI_IP
        RPI_IP = tweet_ip

    if thing_id not in DISCOVERED_THINGS:
        DISCOVERED_THINGS[thing_id] = {
            "thing_id": thing_id,
            "name": thing_id,
            "ip": tweet_ip or RPI_IP,
            "port": ATLAS_PORT,
            "space": tweet.get("Space ID", "VSS"),
            "entities": []
        }
    else:
        if tweet_ip:
            DISCOVERED_THINGS[thing_id]["ip"] = tweet_ip
        if tweet.get("Space ID"):
            DISCOVERED_THINGS[thing_id]["space"] = tweet.get("Space ID")

    if any(k in tweet_type for k in ["Identity", "Thing"]):
        if "Entity" in tweet_type:
            entity_id = tweet.get("ID") or tweet.get("Entity ID") or ""
            entity_name = tweet.get("Name") or entity_id
            if entity_id:
                existing_ent = next((e for e in DISCOVERED_THINGS[thing_id]["entities"] if e.get("id") == entity_id), None)
                if not existing_ent:
                    DISCOVERED_THINGS[thing_id]["entities"].append({
                        "id": entity_id,
                        "name": entity_name,
                        "type": tweet.get("Type", "Built-In")
                    })
        elif "Language" in tweet_type:
            if tweet.get("Port"):
                try:
                    DISCOVERED_THINGS[thing_id]["port"] = int(tweet.get("Port"))
                except ValueError:
                    pass
        else:
            # Identity_Thing
            if tweet.get("Thing_Name") or tweet.get("Name"):
                DISCOVERED_THINGS[thing_id]["name"] = tweet.get("Thing_Name") or tweet.get("Name")

        print(f"[Discovery] {tweet_type} aggiornato: {thing_id} ({DISCOVERED_THINGS[thing_id]['ip']})")

    elif "Service" in tweet_type:
        svc_name = tweet.get("Name") or tweet.get("Service Name")
        if svc_name:
            svc_entity = tweet.get("Entity ID", "DefaultEntity")
            is_sensor = (tweet.get("Type") == "Report") or any(w in svc_name.lower() for w in ["read", "get", "dist", "temp", "sensor", "measure"])
            svc_type = "Sensor" if is_sensor else "Actuator"

            api_str = tweet.get("API", "")
            if ":[NULL]:" in api_str or ":[ NULL ]:" in api_str:
                num_inputs = 0
            elif ":[" in api_str and "]:" in api_str:
                input_part = api_str.split(":[")[1].split("]:")[0].strip()
                if not input_part or input_part == "NULL":
                    num_inputs = 0
                else:
                    parts = [p.strip() for p in input_part.split(",") if p.strip() and p.strip() != "NULL"]
                    stars = [p for p in parts if p.startswith("*") and p.endswith("*")]
                    num_inputs = len(stars) if stars else max(1, len(parts) // 2)
            else:
                num_inputs = tweet.get("Inputs", 0 if is_sensor else (1 if "set" in svc_name.lower() else 0))

            out_type = tweet.get("Output", "int" if (is_sensor and "int" in api_str.lower()) else ("float" if is_sensor else "void"))

            existing = next((s for s in REGISTERED_SERVICES if s["name"] == svc_name and s["thing"] == thing_id), None)
            if existing:
                existing["entity"] = svc_entity
                existing["type"] = svc_type
                existing["inputs"] = num_inputs
                existing["return"] = out_type
            else:
                REGISTERED_SERVICES.append({
                    "name": svc_name,
                    "thing": thing_id,
                    "entity": svc_entity,
                    "type": svc_type,
                    "inputs": num_inputs,
                    "return": out_type
                })

            telemetry_key = f"{thing_id}.{svc_name}"
            if is_sensor and telemetry_key not in DEVICE_TELEMETRY["sensors"]:
                DEVICE_TELEMETRY["sensors"][telemetry_key] = {
                    "thing": thing_id,
                    "entity": svc_entity,
                    "service": svc_name,
                    "value": "--",
                    "updated_at": "Discovered"
                }
            elif not is_sensor and telemetry_key not in DEVICE_TELEMETRY["actuators"]:
                DEVICE_TELEMETRY["actuators"][telemetry_key] = {
                    "thing": thing_id,
                    "entity": svc_entity,
                    "service": svc_name,
                    "state": "Ready",
                    "updated_at": "Discovered"
                }

            print(f"[Discovery] Servizio registrato: {thing_id}.{svc_name} [{svc_type}] (Inputs: {num_inputs})")

    elif "Relationship" in tweet_type:
        if tweet not in DISCOVERED_RELATIONSHIPS:
            DISCOVERED_RELATIONSHIPS.append(tweet)
            print(f"[Discovery] Nuova Relazione rilevata: {tweet}")

def parse_atlas_json(raw):
    """Parsa il JSON di un tweet Atlas gestendo eventuali virgolette non escaped nei campi API (es. ["state",int, NULL])"""
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        fixed = re.sub(r':\[([^\]]*)\]:', lambda m: ':[' + m.group(1).replace('"', '') + ']:', raw)
        fixed = re.sub(r':\(([^)]*)\)', lambda m: ':(' + m.group(1).replace('"', '') + ')', fixed)
        return json.loads(fixed)

def start_multicast_listener():
    """Thread in background che ascolta i tweet multicast di Atlas (232.1.1.1:1235)"""
    def listen():
        MULTICAST_GROUP = '232.1.1.1'
        MULTICAST_PORT = 1235
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except AttributeError:
                pass
            sock.bind(('', MULTICAST_PORT))

            # Unisciti al gruppo multicast su tutte le interfacce locali (essenziale su macOS!) + 0.0.0.0
            joined_ifaces = []
            candidate_ips = list(dict.fromkeys(get_all_local_ips() + [get_local_ip(), '0.0.0.0']))
            for iface_ip in candidate_ips:
                if not iface_ip or iface_ip.startswith('127.'):
                    continue
                try:
                    mreq = socket.inet_aton(MULTICAST_GROUP) + socket.inet_aton(iface_ip)
                    sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
                    joined_ifaces.append(iface_ip)
                except Exception:
                    pass

            print(f"[Tweet Listener] In ascolto sui tweet Atlas ({MULTICAST_GROUP}:{MULTICAST_PORT}) su interfacce: {joined_ifaces}")

            while True:
                data, addr = sock.recvfrom(8192)
                raw_str = data.decode('utf-8', errors='ignore').strip('\x00 \r\n\t')
                print(f"[Tweet Listener] Pacchetto UDP ricevuto da {addr[0]}:{addr[1]} ({len(data)} bytes)")
                try:
                    s_idx = raw_str.find('{')
                    e_idx = raw_str.rfind('}')
                    if s_idx != -1 and e_idx != -1 and e_idx >= s_idx:
                        clean_json = raw_str[s_idx:e_idx + 1]
                        tweet = parse_atlas_json(clean_json)
                        process_tweet(tweet, addr[0])
                    else:
                        print(f"[Tweet Listener Warning] Formato non riconosciuto da {addr[0]}: {raw_str[:120]}")
                except Exception as e:
                    print(f"[Tweet Listener Warning] Errore parsing JSON da {addr[0]}: {e} | Raw: {raw_str[:120]}")
        except Exception as e:
            print(f"[Tweet Listener Error] Multicast non attivo ({e}).")

    t = threading.Thread(target=listen, daemon=True)
    t.start()

# -------------------------------------------------------------
# HTTP SERVER & API ENDPOINTS
# -------------------------------------------------------------
class EdgeHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')
        super().__init__(*args, directory=static_dir, **kwargs)

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        parsed_url = urlparse(self.path)
        path = parsed_url.path
        query = parse_qs(parsed_url.query)

        if path == '/api/services':
            sorted_svcs = sorted(REGISTERED_SERVICES, key=lambda s: (s.get('thing', ''), s.get('name', '').lower()))
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'services': sorted_svcs}).encode())

        elif path == '/api/things':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'things': list(DISCOVERED_THINGS.values())}).encode())

        elif path == '/api/relationships':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'relationships': DISCOVERED_RELATIONSHIPS}).encode())

        elif path == '/api/telemetry':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(DEVICE_TELEMETRY).encode())

        elif path == '/api/meta':
            meta = {
                "edge_ip": get_local_ip(),
                "port": PORT,
                "rpi_ip": RPI_IP,
                "atlas_port": ATLAS_PORT,
                "space": "VSS",
                "working_dir": APPS_DIR,
                "things_count": len(DISCOVERED_THINGS),
                "services_count": len(REGISTERED_SERVICES)
            }
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(meta).encode())

        elif path == '/api/apps':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'apps': get_saved_apps(), 'working_dir': APPS_DIR}).encode())

        elif path == '/api/apps/load':
            filename = query.get('file', [''])[0]
            filename = sanitize_iot_filename(filename)
            fpath = os.path.join(APPS_DIR, filename)
            if os.path.exists(fpath):
                with open(fpath, 'r', encoding='utf-8') as f:
                    app_data = json.load(f)
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(app_data).encode())
            else:
                self.send_response(404)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'error': 'App file not found'}).encode())

        elif path == '/api/apps/status':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'running_apps': get_app_statuses()}).encode())

        else:
            super().do_GET()

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(length).decode()) if length else {}

        if self.path == '/api/register':
            if isinstance(body, list):
                for s in body:
                    REGISTERED_SERVICES.append(s)
            elif isinstance(body, dict):
                if "services" in body:
                    for s in body["services"]:
                        REGISTERED_SERVICES.append(s)
                else:
                    process_tweet(body, self.client_address[0])
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"status":"registered"}')

        elif self.path == '/api/execute':
            res = execute_app_code(body.get('code', ''))
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(res).encode())

        elif self.path in ['/api/apps/save', '/api/apps/upload']:
            res = save_app_file(body)
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(res).encode())

        elif self.path == '/api/apps/activate':
            res = activate_app(body.get('filename', ''))
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(res).encode())

        elif self.path == '/api/apps/stop':
            res = stop_app(body.get('filename', ''))
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(res).encode())

        elif self.path == '/api/apps/delete':
            res = delete_app(body.get('filename', ''))
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(res).encode())

        elif self.path == '/api/stop_loop':
            cleanup_discovered_actuators()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "stopped", "telemetry": DEVICE_TELEMETRY}).encode())

def open_dashboard():
    """Apre automaticamente il browser alla dashboard web"""
    url = f"http://localhost:{PORT}"
    print(f"[Browser] Apertura automatica della dashboard su {url}...")
    webbrowser.open_new(url)

if __name__ == '__main__':
    # Avvia il thread di ascolto tweet UDP multicast (232.1.1.1:1235)
    start_multicast_listener()

    server = HTTPServer(('0.0.0.0', PORT), EdgeHandler)
    print("=" * 60)
    print(f"Atlas IoT Edge Server avviato su http://localhost:{PORT}")
    print(f"IP locale nodo Edge:    {get_local_ip()}")
    print(f"IP Raspberry Pi target: {RPI_IP}:{ATLAS_PORT}")
    print(f"Atlas Working Dir:      {APPS_DIR}")
    print("=" * 60)

    # Scansione iniziale all'avvio (Requirement 4)
    initial_apps = get_saved_apps()
    print(f"[App Manager] Trovate {len(initial_apps)} app salvate in working directory.")

    Timer(1.0, open_dashboard).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEdge server interrotto.")
