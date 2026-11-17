#!/usr/bin/env python3

import os
import sys
import json
import time
import socket
import struct
import threading
import webbrowser
from threading import Timer
from http.server import HTTPServer, SimpleHTTPRequestHandler

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5001
RPI_IP = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
ATLAS_PORT = 6668

# Strutture dati dinamiche: partono COMPLETAMENTE VUOTE e vengono popolate dai Tweet di Atlas
DISCOVERED_THINGS = {}
REGISTERED_SERVICES = []
DISCOVERED_RELATIONSHIPS = []

LED_STATE = {"red": 0, "yellow": 0, "green": 0}
LAST_SENSOR_VALUE = None

def get_local_ip():
    """Recupera l'IP locale della macchina Edge"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"

def update_led_state(service_name, inputs):
    """Aggiorna lo stato dei LED per il rendering visivo sulla dashboard"""
    name_lower = service_name.lower()
    if "turn_off" in name_lower or "turnoff" in name_lower:
        LED_STATE["red"] = LED_STATE["yellow"] = LED_STATE["green"] = 0
    elif "red" in name_lower and inputs:
        LED_STATE["red"] = int(inputs[0])
    elif "yellow" in name_lower and inputs:
        LED_STATE["yellow"] = int(inputs[0])
    elif "green" in name_lower and inputs:
        LED_STATE["green"] = int(inputs[0])
    elif "set_leds" in name_lower and len(inputs) >= 3:
        LED_STATE["red"], LED_STATE["yellow"], LED_STATE["green"] = int(inputs[0]), int(inputs[1]), int(inputs[2])

def call_atlas(service_name, inputs=None, thing_id="RPi_1"):
    """Invia un tweet di Service Call via socket TCP ad Atlas Middleware (porta 6668)"""
    if inputs is None:
        inputs = []
    elif not isinstance(inputs, list):
        inputs = [inputs]

    # Trova dinamicamente l'Entity ID associata al servizio dai servizi scoperti
    entity_id = "DefaultEntity"
    for s in REGISTERED_SERVICES:
        if s.get("name") == service_name and s.get("thing", thing_id) == thing_id:
            entity_id = s.get("entity", "DefaultEntity")
            break

    args_repr = ",".join(str(x) for x in inputs)
    api_str = f"{service_name}({args_repr})" if inputs else f"{service_name}()"

    tweet = {
        "Tweet Type": "Service call",
        "Thing ID": thing_id,
        "Entity ID": entity_id,
        "Service Name": service_name,
        "API": api_str,
        "Inputs": inputs
    }

    update_led_state(service_name, inputs)

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(3.0)
            target_ip = DISCOVERED_THINGS.get(thing_id, {}).get("ip", RPI_IP)
            s.connect((target_ip, ATLAS_PORT))
            payload = json.dumps(tweet) + "\n"
            s.sendall(payload.encode('utf-8'))
            raw_data = s.recv(4096).decode('utf-8').strip()

            if not raw_data:
                return {"status": "ok"}

            try:
                data = json.loads(raw_data)
                if isinstance(data, dict):
                    for k in ["value", "Value", "Result", "result", "Response", "response"]:
                        if k in data:
                            return {"status": "ok", "value": data[k]}
                    return data
                return {"status": "ok", "value": data}
            except Exception:
                try:
                    return {"status": "ok", "value": float(raw_data)}
                except ValueError:
                    return {"status": "ok", "response": raw_data}
    except Exception as e:
        print(f"[Atlas Error] Chiamata a {thing_id}.{service_name} fallita: {e}")
        return {"error": str(e)}

# -------------------------------------------------------------
# 2. PROXY COMPLETAMENTE DINAMICO: Nessun metodo hardcoded!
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
            
            # Se Atlas ritorna un valore numerico (es. per Read_Distance o sensori futuri)
            val = None
            if isinstance(res, dict) and "value" in res:
                val = res["value"]
            elif not isinstance(res, dict):
                val = res
            
            if val is not None:
                global LAST_SENSOR_VALUE
                try:
                    LAST_SENSOR_VALUE = float(val)
                except (ValueError, TypeError):
                    pass
                self._logs.append(f"  -> Result: {val}")
                return val
            return res
        return dynamic_service_caller

# -------------------------------------------------------------
# 3. ESECUZIONE DIRETTA DEL CODICE PYTHON GENERATO DA BLOCKLY
# (Nessun parsing manuale di stringhe / IF / DO)
# -------------------------------------------------------------
def execute_app_code(code):
    """Esegue direttamente il codice Python generato da Blockly in un ambiente sandbox dinamico"""
    logs = []
    global LAST_SENSOR_VALUE

    # Crea un proxy dinamico per ogni Thing scoperto nello smart space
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
        exec(code, env)
    except Exception as e:
        logs.append(f"[Execution Error]: {e}")

    return {
        "sensor_value": LAST_SENSOR_VALUE,
        "led_states": LED_STATE,
        "logs": logs
    }

# -------------------------------------------------------------
# 1. DISCOVERY DINAMICA TRAMITE TWEET ATLAS (UDP Multicast)
# -------------------------------------------------------------
def process_tweet(tweet, source_ip=None):
    """Elabora un tweet JSON ricevuto nello smart space"""
    tweet_type = tweet.get("Tweet Type") or tweet.get("tweet_type") or tweet.get("Type") or ""
    thing_id = tweet.get("Thing ID") or tweet.get("Thing_ATID") or tweet.get("thing_id") or "RPi_1"

    if source_ip and thing_id not in DISCOVERED_THINGS:
        global RPI_IP
        RPI_IP = source_ip

    if any(k in tweet_type for k in ["Identity", "Thing"]):
        DISCOVERED_THINGS[thing_id] = {
            "thing_id": thing_id,
            "name": tweet.get("Name") or tweet.get("Thing_Name", thing_id),
            "ip": source_ip or tweet.get("IP", RPI_IP),
            "space": tweet.get("Space ID", "VSS")
        }
        print(f"[Discovery] Thing rilevato: {thing_id} ({DISCOVERED_THINGS[thing_id]['ip']})")

    elif "Service" in tweet_type:
        svc_name = tweet.get("Name") or tweet.get("Service Name")
        if svc_name:
            existing = [s for s in REGISTERED_SERVICES if s["name"] == svc_name and s["thing"] == thing_id]
            if not existing:
                is_sensor = any(w in svc_name.lower() for w in ["read", "get", "dist", "temp", "sensor"])
                REGISTERED_SERVICES.append({
                    "name": svc_name,
                    "thing": thing_id,
                    "entity": tweet.get("Entity ID", "DefaultEntity"),
                    "type": "Sensor" if is_sensor else "Actuator",
                    "inputs": tweet.get("Inputs", 0 if is_sensor else 1),
                    "return": tweet.get("Output", "float" if is_sensor else "void")
                })
                print(f"[Discovery] Nuovo Servizio rilevato: {thing_id}.{svc_name}")

    elif "Relationship" in tweet_type:
        if tweet not in DISCOVERED_RELATIONSHIPS:
            DISCOVERED_RELATIONSHIPS.append(tweet)
            print(f"[Discovery] Nuova Relazione rilevata: {tweet}")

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
            mreq = struct.pack("4sl", socket.inet_aton(MULTICAST_GROUP), socket.INADDR_ANY)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
            print(f"[Tweet Listener] In ascolto sui tweet Atlas ({MULTICAST_GROUP}:{MULTICAST_PORT})...")

            while True:
                data, addr = sock.recvfrom(4096)
                try:
                    tweet = json.loads(data.decode('utf-8'))
                    process_tweet(tweet, addr[0])
                except Exception:
                    pass
        except Exception as e:
            print(f"[Tweet Listener Info] Multicast locale non abilitato ({e}). In ascolto via /api/register.")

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
        if self.path == '/api/services':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'services': REGISTERED_SERVICES}).encode())

        elif self.path == '/api/things':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'things': list(DISCOVERED_THINGS.values())}).encode())

        elif self.path == '/api/relationships':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'relationships': DISCOVERED_RELATIONSHIPS}).encode())

        elif self.path == '/api/meta':
            meta = {
                "edge_ip": get_local_ip(),
                "port": PORT,
                "rpi_ip": RPI_IP,
                "atlas_port": ATLAS_PORT,
                "space": "VSS",
                "things_count": len(DISCOVERED_THINGS),
                "services_count": len(REGISTERED_SERVICES)
            }
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(meta).encode())

        elif self.path in ['/api/turn_off', '/api/services/Turn_Off_LEDs']:
            call_atlas("Turn_Off_LEDs")
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "led_states": LED_STATE}).encode())

        else:
            super().do_GET()

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(length).decode()) if length else {}

        if self.path == '/api/register':
            # Endpoint flessibile: accetta tweet singolo, lista di servizi o payload di registrazione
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
            # Esegue il codice Python generato da Blockly
            res = execute_app_code(body.get('code', ''))
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(res).encode())

        elif self.path == '/api/simulate_discovery':
            # Endpoint comodo per testare la discovery senza RPi fisico acceso
            sample_tweets = [
                {"Tweet Type": "Identity", "Thing ID": "RPi_1", "Name": "SmartDistanceSensor", "Space ID": "VSS"},
                {"Tweet Type": "Service", "Thing ID": "RPi_1", "Entity ID": "Sensor", "Name": "Read_Distance", "Type": "Sensor", "Output": "float", "Inputs": 0},
                {"Tweet Type": "Service", "Thing ID": "RPi_1", "Entity ID": "TrafficLightPanel", "Name": "Boot_Diagnostics", "Type": "Actuator", "Output": "void", "Inputs": 0},
                {"Tweet Type": "Service", "Thing ID": "RPi_1", "Entity ID": "TrafficLightPanel", "Name": "Set_Red_LED", "Type": "Actuator", "Output": "void", "Inputs": 1},
                {"Tweet Type": "Service", "Thing ID": "RPi_1", "Entity ID": "TrafficLightPanel", "Name": "Set_Yellow_LED", "Type": "Actuator", "Output": "void", "Inputs": 1},
                {"Tweet Type": "Service", "Thing ID": "RPi_1", "Entity ID": "TrafficLightPanel", "Name": "Set_Green_LED", "Type": "Actuator", "Output": "void", "Inputs": 1},
                {"Tweet Type": "Service", "Thing ID": "RPi_1", "Entity ID": "TrafficLightPanel", "Name": "Turn_Off_LEDs", "Type": "Actuator", "Output": "void", "Inputs": 0}
            ]
            for tw in sample_tweets:
                process_tweet(tw, "127.0.0.1")
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "simulated", "services": REGISTERED_SERVICES}).encode())

def open_dashboard():
    """Apre automaticamente il browser alla dashboard web"""
    url = f"http://localhost:{PORT}"
    print(f"[Browser] Apertura automatica della dashboard su {url}...")
    webbrowser.open_new(url)

if __name__ == '__main__':
    # Avvia l'ascoltatore di tweet multicast
    start_multicast_listener()

    server = HTTPServer(('0.0.0.0', PORT), EdgeHandler)
    print("=" * 60)
    print(f"Edge Server avviato su http://localhost:{PORT}")
    print(f"IP locale nodo Edge: {get_local_ip()}")
    print("In attesa di Tweet di discovery da RPi nello Smart Space VSS...")
    print("=" * 60)

    # Apertura automatica della dashboard dopo 1 secondo dall'avvio
    Timer(1.0, open_dashboard).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEdge server interrotto.")
