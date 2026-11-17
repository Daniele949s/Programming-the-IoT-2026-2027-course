#!/usr/bin/env python3

import os
import sys
import json
import time
import socket
import webbrowser
from threading import Timer
from http.server import HTTPServer, SimpleHTTPRequestHandler

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5001
RPI_IP = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
ATLAS_PORT = 6668

# Mappatura dei servizi e delle entità come definite in Atlas_IoTDDL.xml
SERVICE_ENTITIES = {
    "Read_Distance": "Sensor",
    "Boot_Diagnostics": "TrafficLightPanel",
    "Set_Red_LED": "TrafficLightPanel",
    "Set_Yellow_LED": "TrafficLightPanel",
    "Set_Green_LED": "TrafficLightPanel",
    "Turn_Off_LEDs": "TrafficLightPanel",
    "Set_LEDs": "TrafficLightPanel"
}

# Servizi offerti dall'Atlas Thing (pre-popolati dalla DDL)
REGISTERED_SERVICES = [
    {"name": "Read_Distance", "thing": "RPi_1", "entity": "Sensor", "type": "Sensor", "inputs": 0, "return": "int"},
    {"name": "Boot_Diagnostics", "thing": "RPi_1", "entity": "TrafficLightPanel", "type": "Actuator", "inputs": 0, "return": "void"},
    {"name": "Set_Red_LED", "thing": "RPi_1", "entity": "TrafficLightPanel", "type": "Actuator", "inputs": 1, "return": "void"},
    {"name": "Set_Yellow_LED", "thing": "RPi_1", "entity": "TrafficLightPanel", "type": "Actuator", "inputs": 1, "return": "void"},
    {"name": "Set_Green_LED", "thing": "RPi_1", "entity": "TrafficLightPanel", "type": "Actuator", "inputs": 1, "return": "void"},
    {"name": "Turn_Off_LEDs", "thing": "RPi_1", "entity": "TrafficLightPanel", "type": "Actuator", "inputs": 0, "return": "void"},
    {"name": "Set_LEDs", "thing": "RPi_1", "entity": "TrafficLightPanel", "type": "Actuator", "inputs": 3, "return": "void"}
]

LED_STATE = {"red": 0, "yellow": 0, "green": 0}
LAST_SENSOR_VALUE = None

class RPiProxy:
    """Oggetto esposto al codice Python per interagire con i servizi Atlas"""
    def __init__(self, logs):
        self.logs = logs

    def Read_Distance(self):
        res = exec_call("RPi_1.Read_Distance()")
        val = float(res.get("value", -1))
        global LAST_SENSOR_VALUE
        LAST_SENSOR_VALUE = val
        self.logs.append(f"Atlas: Read_Distance() -> {val} cm")
        return val

    def Boot_Diagnostics(self):
        self.logs.append("Atlas: Boot_Diagnostics()")
        return exec_call("RPi_1.Boot_Diagnostics()")

    def Set_Red_LED(self, state=1):
        self.logs.append(f"Atlas: Set_Red_LED({state})")
        return exec_call(f"RPi_1.Set_Red_LED({state})")

    def Set_Yellow_LED(self, state=1):
        self.logs.append(f"Atlas: Set_Yellow_LED({state})")
        return exec_call(f"RPi_1.Set_Yellow_LED({state})")

    def Set_Green_LED(self, state=1):
        self.logs.append(f"Atlas: Set_Green_LED({state})")
        return exec_call(f"RPi_1.Set_Green_LED({state})")

    def Turn_Off_LEDs(self):
        self.logs.append("Atlas: Turn_Off_LEDs()")
        return exec_call("RPi_1.Turn_Off_LEDs()")

    def Set_LEDs(self, red=0, yellow=0, green=0):
        self.logs.append(f"Atlas: Set_LEDs({red}, {yellow}, {green})")
        return exec_call(f"RPi_1.Set_LEDs({red}, {yellow}, {green})")

def get_local_ip():
    """Recupera l'IP locale della macchina Edge"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"

def call_atlas(service_name, inputs=None, entity_id=None, thing_id="RPi_1"):
    """Invia un tweet di Service Call via socket TCP ad Atlas Middleware (porta 6668)"""
    if inputs is None:
        inputs = []
    elif not isinstance(inputs, list):
        inputs = [inputs]

    if entity_id is None:
        entity_id = SERVICE_ENTITIES.get(service_name, "TrafficLightPanel")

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

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(3.0)
            s.connect((RPI_IP, ATLAS_PORT))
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
        print(f"[Atlas Error] Chiamata a {service_name} su {RPI_IP}:{ATLAS_PORT} fallita: {e}")
        return {"error": str(e)}

def exec_call(call_str):
    """Esegue una singola chiamata a un servizio Atlas"""
    call_str = call_str.strip()
    if '(' not in call_str:
        return {}

    name = call_str.split('(')[0].split('.')[-1].strip()
    args_str = call_str.split('(')[1].rstrip(')').strip()

    vals = []
    if args_str:
        try:
            vals = [int(x.strip()) for x in args_str.split(',') if x.strip()]
        except ValueError:
            vals = [args_str.strip()]

    # Gestione specifica dei servizi dei LED e sensori
    if 'Set_LEDs' in name or 'SetLEDs' in name:
        if len(vals) >= 3:
            LED_STATE["red"], LED_STATE["yellow"], LED_STATE["green"] = vals[0], vals[1], vals[2]
            call_atlas('Set_Red_LED', [vals[0]])
            call_atlas('Set_Yellow_LED', [vals[1]])
            return call_atlas('Set_Green_LED', [vals[2]])
    elif 'Set_Red_LED' in name or 'Red' in name:
        val = vals[0] if vals else 1
        LED_STATE["red"] = val
        return call_atlas('Set_Red_LED', [val])
    elif 'Set_Yellow_LED' in name or 'Yellow' in name:
        val = vals[0] if vals else 1
        LED_STATE["yellow"] = val
        return call_atlas('Set_Yellow_LED', [val])
    elif 'Set_Green_LED' in name or 'Green' in name:
        val = vals[0] if vals else 1
        LED_STATE["green"] = val
        return call_atlas('Set_Green_LED', [val])
    elif 'Turn_Off' in name or 'TurnOff' in name:
        LED_STATE["red"] = LED_STATE["yellow"] = LED_STATE["green"] = 0
        return call_atlas('Turn_Off_LEDs', [])
    elif 'Boot_Diagnostics' in name:
        return call_atlas('Boot_Diagnostics', [])
    elif 'Read_Distance' in name or 'Distance' in name:
        return call_atlas('Read_Distance', [])

    return call_atlas(name, vals)

def run_ide_rule(code):
    """Interpreta ed esegue sia le regole DSL che il codice Python generato da Blockly"""
    global LAST_SENSOR_VALUE
    logs = []
    dist_val = None
    code_str = code.strip()

    # Se è codice Python generato da Blockly (es. contiene if, while, for, RPi_1., o newline)
    if '\n' in code_str or code_str.startswith('if ') or code_str.startswith('while ') or code_str.startswith('for ') or (not code_str.startswith('IF ') and not code_str.startswith('RUN ') and not code_str.startswith('CALL ')):
        logs.append("[Executing Python Block Code]")
        proxy = RPiProxy(logs)
        safe_builtins = {
            "range": range, "len": len, "float": float, "int": int, "str": str,
            "bool": bool, "min": min, "max": max, "abs": abs,
            "print": lambda *a: logs.append(" ".join(str(x) for x in a))
        }
        exec_scope = {
            "RPi_1": proxy,
            "time": time,
            "__builtins__": safe_builtins
        }
        try:
            exec(code_str, exec_scope)
            dist_val = LAST_SENSOR_VALUE
        except Exception as e:
            logs.append(f"[Python Execution Error]: {e}")
        return {
            "sensor_value": dist_val,
            "led_states": LED_STATE,
            "logs": logs
        }

    logs.append(f"Rule: {code_str}")

    # IF <cond> DO <act1> [ELSE DO <act2>]
    if "IF" in code_str:
        cond_part, do_part = code_str.replace("IF", "", 1).split("DO", 1)
        else_action = None
        if "ELSE" in do_part:
            do_action, else_action = do_part.split("ELSE", 1)
            else_action = else_action.replace("DO", "", 1).strip()
        else:
            do_action = do_part.strip()

        for op in ['<=', '>=', '!=', '==', '<', '>']:
            if op in cond_part:
                sensor_call, thresh_str = cond_part.split(op, 1)
                res = exec_call(sensor_call)
                dist_val = float(res.get("value", -1))
                thresh = float(thresh_str.strip())
                logs.append(f"Measured distance via Atlas: {dist_val} cm")

                is_met = (dist_val >= 0) and eval(f"{dist_val} {op} {thresh}")
                if is_met:
                    logs.append(f"Condition ({op} {thresh}) is TRUE -> Executing DO: {do_action.strip()}")
                    exec_call(do_action)
                elif else_action:
                    logs.append(f"Condition is FALSE -> Executing ELSE DO: {else_action.strip()}")
                    exec_call(else_action)
                else:
                    logs.append("Condition is FALSE -> No ELSE branch.")
                break

    # RUN <act1> THEN <act2>
    elif "THEN" in code_str:
        act1, act2 = code_str.replace("RUN", "", 1).split("THEN", 1)
        logs.append(f"Order Step 1: {act1.strip()}")
        res1 = exec_call(act1)
        if 'value' in res1: dist_val = res1['value']

        logs.append(f"Order Step 2: {act2.strip()}")
        res2 = exec_call(act2)
        if 'value' in res2: dist_val = res2['value']

    # Chiamata diretta
    else:
        clean = code_str.replace("CALL", "", 1).strip()
        logs.append(f"Direct call: {clean}")
        res = exec_call(clean)
        if 'value' in res: dist_val = res['value']

    return {
        "sensor_value": dist_val,
        "led_states": LED_STATE,
        "logs": logs
    }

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

        elif self.path == '/api/meta':
            meta = {
                "edge_ip": get_local_ip(),
                "port": PORT,
                "rpi_ip": RPI_IP,
                "atlas_port": ATLAS_PORT,
                "space": "VSS"
            }
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(meta).encode())

        elif self.path in ['/api/turn_off', '/api/services/Turn_Off_LEDs']:
            exec_call("RPi_1.Turn_Off_LEDs()")
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "led_states": LED_STATE}).encode())

        else:
            super().do_GET()

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(length).decode()) if length else {}

        if self.path == '/api/config':
            global RPI_IP, ATLAS_PORT
            if 'rpi_ip' in body: RPI_IP = body['rpi_ip']
            if 'atlas_port' in body: ATLAS_PORT = int(body['atlas_port'])
            print(f"[Edge Config] RPi IP impostato su {RPI_IP}:{ATLAS_PORT}")
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"status":"updated"}')

        elif self.path == '/api/register':
            global REGISTERED_SERVICES
            REGISTERED_SERVICES = body.get('services', REGISTERED_SERVICES)
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"status":"registered"}')

        elif self.path == '/api/execute':
            res = run_ide_rule(body.get('code', ''))
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(res).encode())

        elif self.path in ['/api/turn_off', '/api/services/Turn_Off_LEDs']:
            exec_call("RPi_1.Turn_Off_LEDs()")
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "led_states": LED_STATE}).encode())

def open_dashboard():
    """Apre automaticamente il browser alla dashboard web"""
    url = f"http://localhost:{PORT}"
    print(f"[Browser] Apertura automatica della dashboard su {url}...")
    webbrowser.open_new(url)

if __name__ == '__main__':
    server = HTTPServer(('0.0.0.0', PORT), EdgeHandler)
    print("=" * 60)
    print(f"Edge Server avviato su http://localhost:{PORT}")
    print(f"IP locale nodo Edge: {get_local_ip()}")
    print(f"Target Atlas RPi:     {RPI_IP}:{ATLAS_PORT}")
    print("=" * 60)

    # Apertura automatica della dashboard dopo 1 secondo dall'avvio
    Timer(1.0, open_dashboard).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEdge server interrotto.")
