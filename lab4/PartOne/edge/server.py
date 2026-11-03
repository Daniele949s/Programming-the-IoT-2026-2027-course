#!/usr/bin/env python3
"""
Virtual Smart Space (VSS) - Edge Layer Server & Mini-IDE Orchestrator
Course: Programming IoT - Professor Sumi Helal
Lab 4: Building Microservices for your Smart Space (Part One)

Physical Layer Setup:
- 3 Discrete LEDs: Red (GPIO 21), Yellow (GPIO 20), Green (GPIO 16)
- Ultrasonic Distance Sensor: HC-SR04 (Trig GPIO 5, Echo GPIO 6)

Features:
- Step 3: Receives and stores Service Vectors reported by RPi platforms
- Step 4 & 5: Mini-IDE execution engine for Order-based and Condition-based relationships
- Step 6: Collects results from IoT Things and serves real-time telemetry to the Web Dashboard
"""

import os
import sys
import json
import re
import time
import socket
from http.server import HTTPServer, SimpleHTTPRequestHandler
import urllib.request
import urllib.error

# In-memory service registry & system state
SERVICE_REGISTRY = {}
REGISTERED_DEVICES = {}
EXECUTION_HISTORY = []
CURRENT_LED_STATE = {"red": 0, "yellow": 0, "green": 0}

DEFAULT_PORT = 5001  # Port 5001 avoids macOS AirPlay conflict on port 5000
PORT = DEFAULT_PORT
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')

def get_local_ip():
    """Returns local LAN IP address of the Edge laptop."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'

class ReusableHTTPServer(HTTPServer):
    allow_reuse_address = True

class EdgeRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def _set_headers(self, status=200, content_type='application/json'):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_OPTIONS(self):
        self._set_headers(200)
        self.wfile.write(b'{}')

    def do_GET(self):
        if self.path == '/api/services':
            self._handle_get_services()
        elif self.path == '/api/devices':
            self._handle_get_devices()
        elif self.path == '/api/history':
            self._handle_get_history()
        elif self.path == '/api/edge-info':
            self._handle_get_edge_info()
        else:
            super().do_GET()

    def do_POST(self):
        content_length = int(self.headers.get('Content-Length', 0))
        body_bytes = self.rfile.read(content_length) if content_length > 0 else b'{}'

        try:
            body = json.loads(body_bytes.decode('utf-8'))
        except json.JSONDecodeError:
            body = {}

        if self.path == '/api/register':
            self._handle_register(body)
        elif self.path == '/api/execute':
            self._handle_execute(body)
        elif self.path == '/api/clear-registry':
            SERVICE_REGISTRY.clear()
            REGISTERED_DEVICES.clear()
            self._set_headers(200)
            self.wfile.write(json.dumps({'status': 'cleared'}).encode('utf-8'))
        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({'error': 'Not Found', 'path': self.path}).encode('utf-8'))

    # -------------------------------------------------------------------------
    # STEP 3: SERVICE VECTOR REGISTRATION & DISCOVERY
    # -------------------------------------------------------------------------
    def _handle_register(self, body):
        rpi_id = body.get('rpi_id', 'RPi_1')
        client_ip = self.client_address[0]
        rpi_ip = body.get('ip', client_ip)
        rpi_port = body.get('port', 8080)
        services = body.get('services', [])

        REGISTERED_DEVICES[rpi_id] = {
            'rpi_id': rpi_id,
            'ip': rpi_ip,
            'port': rpi_port,
            'last_seen': time.strftime('%Y-%m-%d %H:%M:%S'),
            'service_count': len(services)
        }

        SERVICE_REGISTRY[rpi_id] = services

        print(f"\n[EDGE STEP 3] Registered RPi Thing: {rpi_id} ({rpi_ip}:{rpi_port})")
        for s in services:
            vector_repr = f"({s.get('rpi_id')}, {s.get('name')}, {s.get('num_inputs')}, {s.get('inputs')})"
            print(f"  -> Vector: {vector_repr}")

        self._set_headers(200)
        response_data = {
            'status': 'registered',
            'rpi_id': rpi_id,
            'registered_services': len(services)
        }
        self.wfile.write(json.dumps(response_data).encode('utf-8'))

    def _handle_get_services(self):
        all_services = []
        for rpi_id, s_list in SERVICE_REGISTRY.items():
            for s in s_list:
                device = REGISTERED_DEVICES.get(rpi_id, {})
                entry = dict(s)
                entry['ip'] = device.get('ip', '127.0.0.1')
                entry['port'] = device.get('port', 8080)
                entry['vector_tuple'] = f"({entry['rpi_id']}, {entry['name']}, {entry['num_inputs']}, {entry['inputs']})"
                all_services.append(entry)

        self._set_headers(200)
        self.wfile.write(json.dumps({'services': all_services}).encode('utf-8'))

    def _handle_get_devices(self):
        self._set_headers(200)
        self.wfile.write(json.dumps({'devices': list(REGISTERED_DEVICES.values())}).encode('utf-8'))

    def _handle_get_history(self):
        self._set_headers(200)
        self.wfile.write(json.dumps({'history': EXECUTION_HISTORY[-20:]}).encode('utf-8'))

    def _handle_get_edge_info(self):
        self._set_headers(200)
        info = {
            'edge_ip': get_local_ip(),
            'edge_port': PORT,
            'registered_devices': len(REGISTERED_DEVICES),
            'registered_services': sum(len(s) for s in SERVICE_REGISTRY.values())
        }
        self.wfile.write(json.dumps(info).encode('utf-8'))

    # -------------------------------------------------------------------------
    # STEP 4, 5, 6: MINI-IDE RULE PARSER & ORCHESTRATOR
    # -------------------------------------------------------------------------
    def _invoke_service(self, rpi_id, service_name, params=None):
        device = REGISTERED_DEVICES.get(rpi_id)
        if not device:
            device = {'ip': '127.0.0.1', 'port': 8080}

        ip = device['ip']
        port = device['port']
        url = f"http://{ip}:{port}/api/services/{service_name}"

        start_time = time.time()
        try:
            if params is not None and len(params) > 0:
                data = json.dumps(params).encode('utf-8')
                req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'}, method='POST')
            else:
                req = urllib.request.Request(url, method='GET')

            with urllib.request.urlopen(req, timeout=3.0) as resp:
                status = resp.status
                body = resp.read().decode('utf-8')
                elapsed_ms = int((time.time() - start_time) * 1000)
                try:
                    parsed_body = json.loads(body)
                except Exception:
                    parsed_body = {'raw': body}
                return {
                    'success': True,
                    'status': status,
                    'url': url,
                    'elapsed_ms': elapsed_ms,
                    'response': parsed_body
                }
        except Exception as e:
            elapsed_ms = int((time.time() - start_time) * 1000)
            return {
                'success': False,
                'status': 500,
                'url': url,
                'elapsed_ms': elapsed_ms,
                'error': str(e)
            }

    def _handle_execute(self, body):
        code = body.get('code', '').strip()
        if not code:
            self._set_headers(400)
            self.wfile.write(json.dumps({'error': 'Empty code'}).encode('utf-8'))
            return

        logs = []
        result_summary = {
            'code': code,
            'timestamp': time.strftime('%H:%M:%S'),
            'relationship_type': 'Unknown',
            'sensor_value': None,
            'led_states': dict(CURRENT_LED_STATE),
            'actions_taken': [],
            'success': True
        }

        def parse_call(call_str):
            m = re.match(r'([A-Za-z0-9_]+)\.([A-Za-z0-9_]+)\((.*?)\)', call_str.strip())
            if not m:
                return None
            rpi_id, service_name, args_str = m.group(1), m.group(2), m.group(3)
            params = {}
            if args_str.strip():
                parts = [p.strip() for p in args_str.split(',')]
                if service_name in ('Set_LEDs', 'Set_LED_Color') and len(parts) == 3:
                    params = {'red': int(parts[0]), 'yellow': int(parts[1]), 'green': int(parts[2])}
                elif service_name in ('Set_Red_LED', 'Set_Yellow_LED', 'Set_Green_LED') and len(parts) >= 1:
                    params = {'state': int(parts[0])}
                else:
                    for i, p in enumerate(parts):
                        try:
                            params[f'arg{i}'] = int(p)
                        except ValueError:
                            params[f'arg{i}'] = p
            return rpi_id, service_name, params

        def update_led_state_from_call(service_name, params):
            if service_name in ('Set_LEDs', 'Set_LED_Color'):
                CURRENT_LED_STATE['red'] = params.get('red', 0)
                CURRENT_LED_STATE['yellow'] = params.get('yellow', 0)
                CURRENT_LED_STATE['green'] = params.get('green', 0)
            elif service_name == 'Set_Red_LED':
                CURRENT_LED_STATE['red'] = params.get('state', 1)
            elif service_name == 'Set_Yellow_LED':
                CURRENT_LED_STATE['yellow'] = params.get('state', 1)
            elif service_name == 'Set_Green_LED':
                CURRENT_LED_STATE['green'] = params.get('state', 1)
            elif service_name in ('Turn_Off_LEDs', 'Turn_Off_LED'):
                CURRENT_LED_STATE['red'] = 0
                CURRENT_LED_STATE['yellow'] = 0
                CURRENT_LED_STATE['green'] = 0
            result_summary['led_states'] = dict(CURRENT_LED_STATE)

        # CASE 1: ORDER-BASED RELATIONSHIP (RUN ... THEN ...)
        order_match = re.match(r'RUN\s+(.+?)\s+THEN\s+(.+)', code, re.IGNORECASE)
        if order_match:
            result_summary['relationship_type'] = 'Order-based (Sequential)'
            call_a_str = order_match.group(1).strip()
            call_b_str = order_match.group(2).strip()

            logs.append(f"[Step 5 Orchestrator] Order-based: '{call_a_str}' -> '{call_b_str}'")

            parsed_a = parse_call(call_a_str)
            if not parsed_a:
                self._error_response(f"Invalid Service A syntax: {call_a_str}")
                return

            res_a = self._invoke_service(parsed_a[0], parsed_a[1], parsed_a[2])
            logs.append(f"  [API Call 1] Dispatched {parsed_a[1]} to {res_a['url']} ({res_a['elapsed_ms']} ms)")
            if not res_a['success']:
                logs.append(f"  [ERROR] Service A failed: {res_a.get('error')}")
                result_summary['success'] = False
            else:
                resp_a = res_a['response']
                logs.append(f"  [Service A Result] {json.dumps(resp_a)}")
                if 'value' in resp_a:
                    result_summary['sensor_value'] = resp_a['value']
                update_led_state_from_call(parsed_a[1], parsed_a[2])
                result_summary['actions_taken'].append(f"Executed {parsed_a[1]}")

                parsed_b = parse_call(call_b_str)
                if not parsed_b:
                    self._error_response(f"Invalid Service B syntax: {call_b_str}")
                    return

                res_b = self._invoke_service(parsed_b[0], parsed_b[1], parsed_b[2])
                logs.append(f"  [API Call 2] Dispatched {parsed_b[1]} to {res_b['url']} ({res_b['elapsed_ms']} ms)")
                if res_b['success']:
                    resp_b = res_b['response']
                    logs.append(f"  [Service B Result] {json.dumps(resp_b)}")
                    if 'value' in resp_b:
                        result_summary['sensor_value'] = resp_b['value']
                    update_led_state_from_call(parsed_b[1], parsed_b[2])
                    result_summary['actions_taken'].append(f"Executed {parsed_b[1]}")
                else:
                    logs.append(f"  [ERROR] Service B failed: {res_b.get('error')}")
                    result_summary['success'] = False

        # CASE 2: CONDITION-BASED RELATIONSHIP (IF ... DO ... [ELSE DO ...])
        elif code.upper().startswith('IF'):
            result_summary['relationship_type'] = 'Condition-based'
            cond_pattern = re.compile(
                r'IF\s+([A-Za-z0-9_]+\.[A-Za-z0-9_]+\(.*?\))\s*(<=|>=|==|!=|<|>)\s*([0-9.]+)\s+DO\s+([A-Za-z0-9_]+\.[A-Za-z0-9_]+\(.*?\))(?:\s+ELSE\s+DO\s+([A-Za-z0-9_]+\.[A-Za-z0-9_]+\(.*?\)))?',
                re.IGNORECASE
            )
            m = cond_pattern.match(code)
            if not m:
                self._error_response("Invalid Condition syntax. Example: IF RPi_1.Read_Distance() < 10 DO RPi_1.Set_LEDs(1,0,0) ELSE DO RPi_1.Set_LEDs(0,0,1)")
                return

            cond_call_str = m.group(1).strip()
            operator_str  = m.group(2).strip()
            threshold_val = float(m.group(3))
            do_call_str   = m.group(4).strip()
            else_call_str = m.group(5).strip() if m.group(5) else None

            logs.append(f"[Step 5 Orchestrator] Condition-based: IF ({cond_call_str} {operator_str} {threshold_val})")

            parsed_cond = parse_call(cond_call_str)
            res_cond = self._invoke_service(parsed_cond[0], parsed_cond[1], parsed_cond[2])
            logs.append(f"  [API Call 1] Dispatched {parsed_cond[1]} to {res_cond['url']} ({res_cond['elapsed_ms']} ms)")

            if not res_cond['success']:
                logs.append(f"  [ERROR] Sensor reading failed: {res_cond.get('error')}")
                result_summary['success'] = False
            else:
                resp = res_cond['response']
                sensor_val = float(resp.get('value', -1.0))
                result_summary['sensor_value'] = sensor_val
                logs.append(f"  [Sensor Reading] {parsed_cond[1]} returned {sensor_val} cm")

                condition_met = False
                if sensor_val >= 0:
                    if operator_str == '<': condition_met = (sensor_val < threshold_val)
                    elif operator_str == '<=': condition_met = (sensor_val <= threshold_val)
                    elif operator_str == '>': condition_met = (sensor_val > threshold_val)
                    elif operator_str == '>=': condition_met = (sensor_val >= threshold_val)
                    elif operator_str == '==': condition_met = (abs(sensor_val - threshold_val) < 0.1)
                    elif operator_str == '!=': condition_met = (abs(sensor_val - threshold_val) >= 0.1)

                logs.append(f"  [Condition Evaluation] ({sensor_val} {operator_str} {threshold_val}) -> {condition_met}")

                target_call_str = None
                if condition_met:
                    target_call_str = do_call_str
                    logs.append(f"  [Branch Selected] Executing DO action: {do_call_str}")
                elif else_call_str:
                    target_call_str = else_call_str
                    logs.append(f"  [Branch Selected] Executing ELSE DO action: {else_call_str}")
                else:
                    logs.append("  [Branch Selected] Condition false and no ELSE defined: No action.")

                if target_call_str:
                    parsed_target = parse_call(target_call_str)
                    res_target = self._invoke_service(parsed_target[0], parsed_target[1], parsed_target[2])
                    logs.append(f"  [API Call 2] Dispatched {parsed_target[1]} ({res_target['elapsed_ms']} ms)")
                    if res_target['success']:
                        update_led_state_from_call(parsed_target[1], parsed_target[2])
                        result_summary['actions_taken'].append(f"Executed {parsed_target[1]}")
                    else:
                        logs.append(f"  [ERROR] Actuator service failed: {res_target.get('error')}")
                        result_summary['success'] = False

        # CASE 3: DIRECT SERVICE CALL (CALL ...)
        else:
            clean_code = re.sub(r'^CALL\s+', '', code, flags=re.IGNORECASE)
            parsed = parse_call(clean_code)
            if not parsed:
                self._error_response("Syntax not recognized. Use 'RUN A THEN B', 'IF A < val DO B', or 'CALL Service()'")
                return

            result_summary['relationship_type'] = 'Direct Service Call'
            res = self._invoke_service(parsed[0], parsed[1], parsed[2])
            logs.append(f"  [Direct API Call] Dispatched {parsed[1]} to {res['url']} ({res['elapsed_ms']} ms)")
            if res['success']:
                resp = res['response']
                if 'value' in resp:
                    result_summary['sensor_value'] = resp['value']
                update_led_state_from_call(parsed[1], parsed[2])
                result_summary['actions_taken'].append(f"Executed {parsed[1]}")
            else:
                logs.append(f"  [ERROR] Call failed: {res.get('error')}")
                result_summary['success'] = False

        result_summary['logs'] = logs
        EXECUTION_HISTORY.append(result_summary)

        self._set_headers(200)
        self.wfile.write(json.dumps(result_summary).encode('utf-8'))

    def _error_response(self, msg):
        self._set_headers(400)
        self.wfile.write(json.dumps({'error': msg}).encode('utf-8'))


def main():
    global PORT
    os.makedirs(STATIC_DIR, exist_ok=True)

    # Allow custom port from CLI argument: python3 server.py 5001
    candidate_ports = []
    if len(sys.argv) > 1:
        try:
            candidate_ports.append(int(sys.argv[1]))
        except ValueError:
            pass
    candidate_ports.extend([5001, 8000, 8081, 5000])

    httpd = None
    selected_port = None
    for p in candidate_ports:
        try:
            server_address = ('0.0.0.0', p)
            httpd = ReusableHTTPServer(server_address, EdgeRequestHandler)
            selected_port = p
            break
        except OSError as e:
            if e.errno == 48: # Address already in use
                continue
            raise

    if not httpd:
        print("[ERROR] Could not bind to any candidate port (5001, 8000, 8081, 5000).")
        sys.exit(1)

    PORT = selected_port
    local_ip = get_local_ip()
    print("=" * 65)
    print("  Virtual Smart Space (VSS) - Edge Layer Server Running")
    print("=" * 65)
    print(f"  Local IP Address (for RPi to connect): {local_ip}")
    print(f"  Edge Server Port:                      {PORT}")
    print(f"  Web Dashboard & Mini-IDE URL:          http://localhost:{PORT}")
    print("=" * 65)
    print("Waiting for RPi platform(s) to connect and report service vectors...\n")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] Edge Server shutting down gracefully.")
        httpd.server_close()

if __name__ == '__main__':
    main()
