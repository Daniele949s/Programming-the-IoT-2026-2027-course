#!/usr/bin/env python3

import os
import sys
import json
import urllib.request
from http.server import HTTPServer, SimpleHTTPRequestHandler

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5001
RPI_IP = "127.0.0.1"
REGISTERED_SERVICES = []
LED_STATE = {"red": 0, "yellow": 0, "green": 0}

def call_rpi(service_name, params=None, method=None):
    """Sends an HTTP call to RPi"""
    url = f"http://{RPI_IP}:8080/api/services/{service_name}"
    if method is None:
        method = 'GET' if service_name == 'Read_Distance' else 'POST'

    data = json.dumps(params).encode() if params is not None else (b'{}' if method == 'POST' else None)
    req = urllib.request.Request(
        url, data=data, 
        headers={'Content-Type': 'application/json'}, 
        method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            content = resp.read().decode()
            return json.loads(content) if content else {"status": "ok"}
    except Exception as e:
        return {"error": str(e)}

def exec_call(call_str):
    """Parses and executes a single service call"""
    call_str = call_str.strip()
    if '(' not in call_str:
        return {}

    name = call_str.split('(')[0].split('.')[-1].strip()
    args_str = call_str.split('(')[1].rstrip(')').strip()

    if not name in (REGISTERED_SERVICES[i]["name"] for i in range(len(REGISTERED_SERVICES))):
        return {}

    params = None
    if args_str:
        vals = [int(x.strip()) for x in args_str.split(',')]
        if 'Set_LEDs' in name or 'SetLEDs' in name:
            name = 'Set_LEDs'
            params = {"red": vals[0], "yellow": vals[1], "green": vals[2]}
            LED_STATE["red"], LED_STATE["yellow"], LED_STATE["green"] = vals[0], vals[1], vals[2]
        elif 'LED' in name:
            params = {"state": vals[0]}
            if 'Red' in name: LED_STATE["red"] = vals[0]
            if 'Yellow' in name: LED_STATE["yellow"] = vals[0]
            if 'Green' in name: LED_STATE["green"] = vals[0]
    elif 'Turn_Off' in name or 'TurnOff' in name:
        name = 'Turn_Off_LEDs'
        LED_STATE["red"] = LED_STATE["yellow"] = LED_STATE["green"] = 0

    return call_rpi(name, params)

def run_ide_rule(code):
    """Parses and executes the code provided bi the IDE"""
    logs = [f"Rule: {code}"]
    dist_val = None

    # IF <sensor> <op> <val> DO <action1> [ELSE DO <action2>]
    if "IF" in code:
        cond_part, do_part = code.replace("IF", "", 1).split("DO", 1)
        else_action = None
        if "ELSE" in do_part:
            do_action, else_action = do_part.split("ELSE", 1)
            else_action = else_action.replace("DO", "", 1).strip()
        else:
            do_action = do_part.strip()

        # Evaluate condition: <, <=, >, >=, ==, !=
        for op in ['<=', '>=', '!=', '==', '<', '>']:
            if op in cond_part:
                sensor_call, thresh_str = cond_part.split(op, 1)
                res = exec_call(sensor_call)
                dist_val = float(res.get("value", -1))
                thresh = float(thresh_str.strip())
                logs.append(f"Measured distance: {dist_val} cm")

                # Evaluate condition
                is_met = (dist_val >= 0) and eval(f"{dist_val} {op} {thresh}")
                if is_met:
                    logs.append(f"Condition ({op} {thresh}) is TRUE -> Executing DO: {do_action.strip()}")
                    exec_call(do_action)
                elif else_action:
                    logs.append(f"Condition is FALSE -> Executing ELSE DO: {else_action.strip()}")
                    exec_call(else_action)
                else:
                    logs.append(f"Condition is FALSE -> No ELSE branch.")
                break

    # RUN <action1> THEN <action2>
    elif "THEN" in code:
        act1, act2 = code.replace("RUN", "", 1).split("THEN", 1)
        logs.append(f"Order Step 1: {act1.strip()}")
        res1 = exec_call(act1)
        if 'value' in res1: dist_val = res1['value']

        logs.append(f"Order Step 2: {act2.strip()}")
        res2 = exec_call(act2)
        if 'value' in res2: dist_val = res2['value']

    # Direct service call
    else:
        clean = code.replace("CALL", "", 1).strip()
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

        if self.path == '/api/register':
            global REGISTERED_SERVICES, RPI_IP
            REGISTERED_SERVICES = body.get('services', [])
            RPI_IP = body.get('ip', self.client_address[0])
            print(f"[Edge] Registered {len(REGISTERED_SERVICES)} services from RPi ({RPI_IP})")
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

if __name__ == '__main__':
    server = HTTPServer(('0.0.0.0', PORT), EdgeHandler)
    print("=" * 60)
    print(f"Edge Server running on http://localhost:{PORT}")
    print("=" * 60)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEdge server stopped.")
