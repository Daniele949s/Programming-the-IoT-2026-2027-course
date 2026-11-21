#!/usr/bin/env python3

import ast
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
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

PORT = 5001
ATLAS_PORT = 6668

for arg in sys.argv[1:]:
    if arg.isdigit():
        PORT = int(arg)

# Heartbeat & TTL adattivi per Thing (sovrascrivibili via env per test)
HEARTBEAT_INTERVAL = float(os.environ.get("ATLAS_HEARTBEAT_INTERVAL", 3.0))
ENV_THING_OFFLINE_SEC = float(os.environ["ATLAS_THING_OFFLINE_SEC"]) if "ATLAS_THING_OFFLINE_SEC" in os.environ else None
ENV_THING_TTL = float(os.environ["ATLAS_THING_TTL"]) if "ATLAS_THING_TTL" in os.environ else None
ENV_SERVICE_TTL = float(os.environ["ATLAS_SERVICE_TTL"]) if "ATLAS_SERVICE_TTL" in os.environ else None
DEFAULT_THING_OFFLINE_SEC = 25.0
DEFAULT_THING_TTL = 45.0
DEFAULT_SERVICE_TTL = 50.0

# Directory di lavoro fissa Atlas (Requirement 4)
APPS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'apps')
os.makedirs(APPS_DIR, exist_ok=True)

# Strutture dati dinamiche: popolate ESCLUSIVAMENTE dai Tweet di Atlas
DISCOVERED_THINGS = {}
REGISTERED_SERVICES = []
DISCOVERED_RELATIONSHIPS = []

# Stato per singolo device fisico (Thing.Entity), NON per singolo metodo
DEVICE_STATUS = {}

# App Lifecycle & Editor Run State
ACTIVE_APPS = {}
EDITOR_RUN = {"thread": None, "stop_event": None, "status": "idle", "logs": []}

STATE_LOCK = threading.RLock()
EXEC_LOCK = threading.Lock()


class _AppStopped(Exception):
    """Segnale interno per interrompere istantaneamente l'esecuzione allo STOP."""


class _SafeTime:
    """Wrapper per time con sleep interrompibile allo STOP."""
    def __init__(self, stop_event):
        self._stop_event = stop_event

    def sleep(self, seconds):
        if self._stop_event and self._stop_event.wait(max(0.0, float(seconds))):
            raise _AppStopped()

    def __getattr__(self, name):
        return getattr(time, name)


class _LoopStopTransformer(ast.NodeTransformer):
    """Inietta il controllo is_stopped() in tutti i cicli While/For generati da Blockly."""
    def _stop_check(self):
        return ast.Call(func=ast.Name(id='is_stopped', ctx=ast.Load()), args=[], keywords=[])

    def visit_While(self, node):
        self.generic_visit(node)
        node.test = ast.BoolOp(
            op=ast.And(),
            values=[ast.UnaryOp(op=ast.Not(), operand=self._stop_check()), node.test]
        )
        node.body.insert(0, ast.If(test=self._stop_check(), body=[ast.Break()], orelse=[]))
        return node

    def visit_For(self, node):
        self.generic_visit(node)
        node.body.insert(0, ast.If(test=self._stop_check(), body=[ast.Break()], orelse=[]))
        return node


def compile_interruptible(code):
    tree = ast.parse(code, filename="<iot_app>", mode="exec")
    tree = _LoopStopTransformer().visit(tree)
    ast.fix_missing_locations(tree)
    return compile(tree, "<iot_app>", "exec")


def get_all_local_ips():
    """Restituisce tutti gli indirizzi IPv4 locali non-loopback (Windows + Linux/WSL)."""
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith('127.'):
                ips.add(ip)
    except Exception:
        pass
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
    """Recupera l'IP locale della macchina Edge sulla rete LAN/Smart Space."""
    with STATE_LOCK:
        thing_targets = [
            (t["ip"], int(t.get("port") or ATLAS_PORT))
            for t in DISCOVERED_THINGS.values()
            if t.get("ip") and not t["ip"].startswith("127.")
        ]
    targets = thing_targets + [("8.8.8.8", 80), ("192.168.1.1", 80)]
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
# PARSING METADATI DDL & STATO DEVICE ("Device & Status")
# -------------------------------------------------------------
_TYPE_ALIASES = {
    "int": "int", "integer": "int",
    "float": "float", "double": "float",
    "bool": "bool", "boolean": "bool",
    "string": "string", "str": "string", "char": "string",
    "void": "void",
}


def sanitize_py_ident(raw):
    cleaned = re.sub(r'[^A-Za-z0-9_]', '_', str(raw or ''))
    if not cleaned or cleaned[0].isdigit():
        cleaned = '_' + cleaned
    return cleaned


def _parse_keywords(raw_kw):
    """Estrae metadati strutturati key=value da <Keywords> senza alcuna euristica."""
    text = ",".join(str(x) for x in raw_kw) if isinstance(raw_kw, list) else str(raw_kw or "")
    meta = {"unit": "", "channel": "", "role": "", "label": "", "options": []}
    for k, v in re.findall(r'([A-Za-z0-9_-]+)\s*=\s*([^,;\s]+)', text):
        kl = k.lower()
        if kl == "options":
            opts = []
            for item in v.split("|"):
                item = item.strip()
                if not item:
                    continue
                if ":" in item:
                    lbl, val = item.split(":", 1)
                    opts.append({"label": lbl.strip(), "value": val.strip()})
                else:
                    opts.append({"label": item, "value": item})
            meta["options"] = opts
        elif kl in meta:
            meta[kl] = v.strip()
    return meta


def _is_truthy(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val > 0
    s = str(val).strip().lower()
    if s in ("", "0", "false", "off", "no", "none", "null"):
        return False
    try:
        return float(s) > 0
    except ValueError:
        return True


def _is_binary_channel(val, cmeta):
    if cmeta.get("unit"):
        return False
    opts = cmeta.get("options") or []
    if opts:
        return all(str(o.get("value")) in ("0", "1", "true", "false", "True", "False") for o in opts)
    if cmeta.get("ptype") == "bool":
        return True
    return isinstance(val, bool)


def _format_actuator_state(dev):
    channels = dev.get("channels", {})
    cmeta = dev.get("channel_meta", {})
    if not channels:
        return
    all_bin = all(_is_binary_channel(v, cmeta.get(k, {})) for k, v in channels.items())
    if all_bin:
        active = [k.replace("_", " ").title() for k, v in channels.items() if _is_truthy(v)]
        if len(channels) == 1 and next(iter(channels)).lower() in ("state", "value"):
            dev["label"] = "State"
            dev["value"] = "ON" if active else "OFF"
        else:
            dev["label"] = "Channels" if len(channels) > 1 else next(iter(channels)).replace("_", " ").title()
            dev["value"] = " + ".join(active) if active else "OFF"
    else:
        parts = []
        for k, v in channels.items():
            unit = cmeta.get(k, {}).get("unit", "")
            v_str = f"{v} {unit}".strip() if (v not in ("", None)) else "--"
            parts.append((k.replace("_", " ").title(), v_str))
        if len(parts) == 1:
            dev["label"] = parts[0][0]
            dev["value"] = parts[0][1]
        else:
            dev["label"] = "Channels"
            dev["value"] = ", ".join(f"{k}: {v}" for k, v in parts)


def _resolve_entity_name(thing_id, entity_id):
    thing = DISCOVERED_THINGS.get(thing_id, {})
    for ent in thing.get("entities", []):
        if ent.get("id") == entity_id and ent.get("name"):
            return ent["name"]
    return entity_id


def _ensure_device_entry(thing_id, entity_id, svc_meta=None):
    key = f"{thing_id}.{entity_id}"
    friendly_name = _resolve_entity_name(thing_id, entity_id)
    is_sensor = bool(svc_meta and svc_meta.get("type") == "Sensor")
    lbl = (svc_meta.get("output_label") or svc_meta.get("name")) if (svc_meta and is_sensor) else "State"
    unit = svc_meta.get("unit", "") if (svc_meta and is_sensor) else ""

    existing = DEVICE_STATUS.get(key)
    if not existing:
        existing = {
            "key": key,
            "thing": thing_id,
            "entity": entity_id,
            "name": friendly_name,
            "kind": "sensor" if is_sensor else "actuator",
            "label": lbl or "Value",
            "unit": unit,
            "value": "--" if is_sensor else "Ready",
            "readings": {},
            "channels": {},
            "channel_meta": {},
            "online": True,
            "updated_at": "Discovered"
        }
        DEVICE_STATUS[key] = existing
    else:
        existing["name"] = friendly_name
        existing["online"] = True
        if not is_sensor:
            existing["kind"] = "actuator"
        elif existing.get("kind") == "sensor" and svc_meta:
            if svc_meta.get("output_label") and not existing.get("readings"):
                existing["label"] = svc_meta["output_label"]
            if unit and not existing.get("readings"):
                existing["unit"] = unit

    # Pre-registra canali binari dichiarati nei metadati DDL (channel=... / bool / options=0|1)
    if svc_meta and not is_sensor:
        opts = svc_meta.get("options") or []
        ptypes = svc_meta.get("param_types") or []
        params = svc_meta.get("params") or []
        ch = svc_meta.get("channel") or (
            params[0] if len(params) == 1 and (opts or (ptypes and ptypes[0] == "bool")) else ""
        )
        sunit = svc_meta.get("unit") or ""
        if ch:
            cmeta = existing["channel_meta"].setdefault(ch, {})
            if opts:
                cmeta["options"] = opts
            if sunit:
                cmeta["unit"] = sunit
            if ptypes:
                cmeta["ptype"] = ptypes[0]
            if _is_binary_channel(0, cmeta):
                existing["channels"].setdefault(ch, 0)
                _format_actuator_state(existing)
    return existing


def _update_device_after_call(thing_id, entity_id, service_name, svc_meta, inputs, parsed_val):
    if not svc_meta:
        return
    is_sensor = svc_meta.get("type") == "Sensor"

    with STATE_LOCK:
        dev = _ensure_device_entry(thing_id, entity_id, svc_meta=svc_meta)
        dev["updated_at"] = time.strftime("%H:%M:%S")
        dev["online"] = True

        if is_sensor:
            lbl = svc_meta.get("output_label") or service_name
            unit = svc_meta.get("unit", "")
            if parsed_val is not None:
                dev.setdefault("readings", {})[lbl] = {"value": parsed_val, "unit": unit}
                dev["label"] = lbl
                dev["unit"] = unit
                dev["value"] = parsed_val
            return

        if svc_meta.get("role") == "reset":
            cmeta = dev.get("channel_meta", {})
            for ch in list(dev.get("channels", {}).keys()):
                if _is_binary_channel(dev["channels"][ch], cmeta.get(ch, {})):
                    dev["channels"][ch] = 0
                else:
                    dev["channels"].pop(ch, None)
            if dev.get("channels"):
                _format_actuator_state(dev)
            else:
                dev["label"] = "State"
                dev["value"] = "OFF"
            return

        if inputs:
            params = svc_meta.get("params") or []
            ptypes = svc_meta.get("param_types") or []
            ch_override = svc_meta.get("channel") or ""
            opts = svc_meta.get("options") or []
            sunit = svc_meta.get("unit") or ""
            channels = dev.setdefault("channels", {})
            cmeta_map = dev.setdefault("channel_meta", {})

            if len(inputs) == 1:
                ch_name = ch_override or (params[0] if params else service_name)
                ptype = ptypes[0] if ptypes else ""
                cm = cmeta_map.setdefault(ch_name, {})
                if sunit:
                    cm["unit"] = sunit
                if opts:
                    cm["options"] = opts
                if ptype:
                    cm["ptype"] = ptype
                channels[ch_name] = inputs[0]
            else:
                for idx, val in enumerate(inputs):
                    ch_name = params[idx] if idx < len(params) else f"p{idx + 1}"
                    ptype = ptypes[idx] if idx < len(ptypes) else ""
                    cm = cmeta_map.setdefault(ch_name, {})
                    if sunit and "unit" not in cm:
                        cm["unit"] = sunit
                    if ptype:
                        cm["ptype"] = ptype
                    channels[ch_name] = val

            _format_actuator_state(dev)
        else:
            dev["label"] = "Last Action"
            dev["value"] = service_name


def get_telemetry_snapshot():
    with STATE_LOCK:
        devices = sorted(DEVICE_STATUS.values(), key=lambda d: (d.get("thing", ""), d.get("name", "").lower()))
        return {
            "devices": [
                dict(
                    d,
                    channels=dict(d.get("channels", {})),
                    channel_meta={k: dict(v) for k, v in d.get("channel_meta", {}).items()},
                    readings={k: dict(v) for k, v in d.get("readings", {}).items()},
                )
                for d in devices
            ]
        }


# -------------------------------------------------------------
# CHIAMATA AD ATLAS CON VALIDAZIONE E GESTIONE ERRORI
# -------------------------------------------------------------
def call_atlas(service_name, inputs=None, thing_id=None):
    """Invia un tweet di Service Call via socket TCP ad Atlas Middleware."""
    if not thing_id:
        return {"error": "Thing ID mancante", "status": "unavailable"}

    if inputs is None:
        inputs = []
    elif not isinstance(inputs, list):
        inputs = [inputs]

    with STATE_LOCK:
        thing_info = dict(DISCOVERED_THINGS.get(thing_id, {}))
        found_service = next(
            (dict(s) for s in REGISTERED_SERVICES if s.get("name") == service_name and s.get("thing") == thing_id),
            None
        )

    if not thing_info or thing_info.get("status") == "offline":
        error_msg = f"Thing '{thing_id}' non attivo o non scoperto nello Smart Space"
        print(f"[Atlas Warning] {error_msg}")
        return {"error": error_msg, "status": "unavailable"}

    if not found_service:
        error_msg = f"Servizio '{service_name}' non disponibile o non registrato per '{thing_id}'"
        print(f"[Atlas Warning] {error_msg}")
        return {"error": error_msg, "status": "unavailable"}

    target_ip = thing_info.get("ip")
    if not target_ip or target_ip == "0.0.0.0":
        return {"error": f"Indirizzo IP non valido per '{thing_id}'", "status": "unavailable"}

    entity_id = found_service.get("entity", "DefaultEntity")
    space_id = thing_info.get("space", "")
    target_port = int(thing_info.get("port") or ATLAS_PORT)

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

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(3.0)
            s.connect((target_ip, target_port))
            payload = json.dumps(tweet) + "\n"
            s.sendall(payload.encode('utf-8'))
            raw_data = s.recv(4096).decode('utf-8', errors='ignore').strip('\x00 \r\n\t')
            print(f"[Atlas Call] {thing_id}.{service_name}{service_inputs_str} -> {raw_data}")

            with STATE_LOCK:
                if thing_id in DISCOVERED_THINGS:
                    DISCOVERED_THINGS[thing_id]["status"] = "online"
                    DISCOVERED_THINGS[thing_id]["last_seen"] = time.time()

            parsed_val = None
            if raw_data:
                try:
                    s_idx = raw_data.find('{')
                    e_idx = raw_data.rfind('}')
                    json_part = raw_data[s_idx:e_idx + 1] if (s_idx != -1 and e_idx >= s_idx) else raw_data
                    data = json.loads(json_part)
                    if isinstance(data, dict):
                        if str(data.get("Status", "")).lower() == "unsuccessful":
                            err_desc = data.get("Status Description", "Unsuccessful Service Call")
                            return {"error": f"{thing_id}.{service_name}: {err_desc}"}

                        for k in ["Service Result", "value", "Value", "Result", "result", "Response", "response"]:
                            if k in data:
                                parsed_val = data[k]
                                break
                        if isinstance(parsed_val, str):
                            val_clean = parsed_val.strip()
                            if val_clean in ["", "NULL", "null", "No Result", "No Output", "None", "void"]:
                                parsed_val = None
                            else:
                                try:
                                    fval = float(val_clean)
                                    parsed_val = int(fval) if fval.is_integer() and "." not in val_clean else fval
                                except ValueError:
                                    parsed_val = val_clean
                    else:
                        parsed_val = data
                except Exception:
                    try:
                        parsed_val = float(raw_data)
                    except ValueError:
                        parsed_val = raw_data

            _update_device_after_call(thing_id, entity_id, service_name, found_service, inputs, parsed_val)

            if parsed_val is not None:
                return {"status": "ok", "value": parsed_val}
            return {"status": "ok"}

    except Exception as e:
        with STATE_LOCK:
            if thing_id in DISCOVERED_THINGS:
                DISCOVERED_THINGS[thing_id]["status"] = "offline"
            for dev in DEVICE_STATUS.values():
                if dev.get("thing") == thing_id:
                    dev["online"] = False
        err_str = f"Chiamata a {thing_id}.{service_name} fallita: {e}"
        print(f"[Atlas Error] {err_str}")
        return {"error": err_str}


# -------------------------------------------------------------
# PROXY DINAMICO & SANDBOX CONDIVISA
# -------------------------------------------------------------
def _append_log(logs, msg):
    logs.append(msg)
    if len(logs) > 200:
        del logs[:len(logs) - 200]


class ThingProxy:
    """Intercetta a runtime qualsiasi metodo chiamato dal codice generato da Blockly."""
    def __init__(self, thing_id, logs, stop_event=None):
        self._thing_id = thing_id
        self._logs = logs
        self._stop_event = stop_event

    def __getattr__(self, service_name):
        def dynamic_service_caller(*args):
            if self._stop_event and self._stop_event.is_set():
                raise _AppStopped()

            args_str = ", ".join(str(a) for a in args)
            _append_log(self._logs, f"Atlas Call: {self._thing_id}.{service_name}({args_str})")

            res = call_atlas(service_name, list(args), thing_id=self._thing_id)

            if self._stop_event and self._stop_event.is_set():
                raise _AppStopped()

            if isinstance(res, dict) and "error" in res:
                _append_log(self._logs, f"  -> Error: {res['error']}")
                if self._stop_event and self._stop_event.wait(0.25):
                    raise _AppStopped()
                return None

            val = res.get("value") if isinstance(res, dict) else res
            if val is not None:
                _append_log(self._logs, f"  -> Result: {val}")
                return val
            return res
        return dynamic_service_caller


def _run_sandboxed_code(code, stop_event, logs):
    """Compila ed esegue in sandbox interrompibile il codice Python generato da Blockly."""
    safe_time = _SafeTime(stop_event)

    def _get_things():
        with STATE_LOCK:
            tids = [tid for tid, info in DISCOVERED_THINGS.items() if info.get("status") != "offline"]
        proxies = {}
        for tid in tids:
            proxy = ThingProxy(tid, logs, stop_event)
            proxies[tid] = proxy
            proxies[sanitize_py_ident(tid)] = proxy
        return proxies

    env = {
        **_get_things(),
        "time": safe_time,
        "sleep": safe_time.sleep,
        "is_stopped": stop_event.is_set,
        "__builtins__": {
            "range": range, "len": len, "float": float, "int": int, "str": str,
            "bool": bool, "min": min, "max": max, "abs": abs, "round": round,
            "print": lambda *a: _append_log(logs, " ".join(str(x) for x in a))
        }
    }

    compiled = compile_interruptible(code)
    try:
        exec(compiled, env)
    except NameError as e:
        missing = getattr(e, "name", None) or str(e)
        raise RuntimeError(f"Thing o simbolo '{missing}' non attivo o non scoperto nello Smart Space")


def cleanup_discovered_actuators():
    """Esegue solo i servizi marcati role=reset in DDL su Entity attive; poi pulisce lo stato logico UI."""
    with EXEC_LOCK:
        with STATE_LOCK:
            services_snap = [dict(s) for s in REGISTERED_SERVICES]
            active_devs = [
                dict(d, channels=dict(d.get("channels", {})))
                for d in DEVICE_STATUS.values()
                if d.get("kind") == "actuator" or d.get("channels")
            ]

        for dev in active_devs:
            tid = dev["thing"]
            eid = dev["entity"]
            reset_svcs = [
                s for s in services_snap
                if s.get("thing") == tid and s.get("entity") == eid and s.get("role") == "reset"
            ]
            for svc in reset_svcs:
                args = [0] * svc.get("inputs", 0) if svc.get("inputs", 0) > 0 else []
                call_atlas(svc["name"], args, thing_id=tid)

            with STATE_LOCK:
                stored = DEVICE_STATUS.get(dev["key"])
                if stored:
                    cmeta = stored.get("channel_meta", {})
                    for ch in list(stored.get("channels", {}).keys()):
                        if _is_binary_channel(stored["channels"][ch], cmeta.get(ch, {})):
                            stored["channels"][ch] = 0
                        else:
                            stored["channels"].pop(ch, None)
                    if stored.get("channels"):
                        _format_actuator_state(stored)
                    else:
                        stored["label"] = "State"
                        stored["value"] = "Ready"
                    stored["updated_at"] = time.strftime("%H:%M:%S")


# -------------------------------------------------------------
# ESECUZIONE LIVE DALL'EDITOR (Run / Stop)
# -------------------------------------------------------------
def stop_editor_execution(cleanup=True):
    th = EDITOR_RUN.get("thread")
    ev = EDITOR_RUN.get("stop_event")
    was_active = EDITOR_RUN["status"] == "running"
    if ev:
        ev.set()
    if th and th.is_alive():
        th.join(timeout=3.5)
    if was_active:
        if cleanup:
            cleanup_discovered_actuators()
        EDITOR_RUN["status"] = "stopped"
        _append_log(EDITOR_RUN["logs"], "[Stopped] Execution stopped and actuators reset.")
    return {
        "status": EDITOR_RUN["status"],
        "telemetry": get_telemetry_snapshot(),
        "logs": list(EDITOR_RUN["logs"])
    }


def execute_app_code(code):
    """Esegue il codice Python generato da Blockly in background interrompibile."""
    stop_editor_execution()

    stop_event = threading.Event()
    logs = []
    EDITOR_RUN["stop_event"] = stop_event
    EDITOR_RUN["logs"] = logs
    EDITOR_RUN["status"] = "running"

    def _worker():
        try:
            _run_sandboxed_code(code, stop_event, logs)
            if not stop_event.is_set():
                EDITOR_RUN["status"] = "completed"
        except _AppStopped:
            EDITOR_RUN["status"] = "stopped"
        except Exception as e:
            _append_log(logs, f"[Execution Error]: {e}")
            EDITOR_RUN["status"] = "error"

    th = threading.Thread(target=_worker, daemon=True)
    EDITOR_RUN["thread"] = th
    th.start()
    th.join(timeout=0.35)

    return {
        "status": EDITOR_RUN["status"],
        "telemetry": get_telemetry_snapshot(),
        "logs": list(logs)
    }


# -------------------------------------------------------------
# APP MANAGER (Requirement 4: SAVE, UPLOAD, ACTIVATE, STOP, DELETE)
# -------------------------------------------------------------
def sanitize_iot_filename(filename):
    """Garantisce l'estensione .iot come specificato nei Requisiti 2 e 4 del PDF."""
    filename = filename.strip()
    if not filename.endswith('.iot'):
        filename = filename + '.iot'
    safe_chars = "".join(c for c in filename if c.isalnum() or c in "._-")
    return safe_chars or "app.iot"


def get_saved_apps():
    """Scansiona l'Atlas working directory all'avvio e ad ogni richiesta."""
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
    """SAVE APP: salva un'app .iot nella cartella di lavoro Atlas."""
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
    """ACTIVATE: avvia l'app in background e aggiorna lo Status Panel."""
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
    logs = []

    entry = {
        "id": filename,
        "filename": filename,
        "name": app_name,
        "start_time": start_time_str,
        "status": "active",
        "stop_event": stop_event,
        "logs": logs
    }
    ACTIVE_APPS[filename] = entry

    def run_thread():
        try:
            _run_sandboxed_code(code, stop_event, logs)
            if not stop_event.is_set():
                entry["status"] = "completed"
                print(f"[App Lifecycle] {app_name} terminata spontaneamente -> Completed")
        except _AppStopped:
            entry["status"] = "stopped"
        except Exception as e:
            print(f"[App Execution Error] {app_name}: {e}")
            _append_log(logs, f"[App Execution Error]: {e}")
            if not stop_event.is_set():
                entry["status"] = "stopped"

    th = threading.Thread(target=run_thread, daemon=True)
    entry["thread"] = th
    th.start()
    print(f"[App Lifecycle] {app_name} attivata alle {start_time_str} -> active")
    return {"status": "activated", "app": {"id": filename, "name": app_name, "start_time": start_time_str, "status": "active"}}


def stop_app(filename):
    """STOP: arresta l'app in modo deterministico e pulisce i servizi attivi."""
    filename = sanitize_iot_filename(filename) if filename else ""
    entry = ACTIVE_APPS.get(filename)
    if not entry:
        return {"status": "inactive"}

    if entry["status"] == "active":
        entry["stop_event"].set()
        entry["status"] = "stopped"
        th = entry.get("thread")
        if th and th.is_alive():
            th.join(timeout=3.5)

        cleanup_discovered_actuators()
        print(f"[App Lifecycle] {entry['name']} arrestata -> stopped")
        return {"status": "stopped", "telemetry": get_telemetry_snapshot()}
    elif entry["status"] == "completed":
        return {"error": "L'app è già terminata spontaneamente (Completed)"}
    return {"status": entry["status"], "telemetry": get_telemetry_snapshot()}


def delete_app(filename):
    """DELETE: rimuove l'app dall'IDE e dallo storage locale."""
    filename = sanitize_iot_filename(filename) if filename else ""
    stop_app(filename)
    ACTIVE_APPS.pop(filename, None)
    fpath = os.path.join(APPS_DIR, filename)
    if os.path.exists(fpath):
        os.remove(fpath)
        print(f"[App Manager] Eliminato file {filename} dalla working directory")
        return {"status": "deleted"}
    return {"error": "File non trovato"}


def get_app_statuses():
    """Restituisce lo stato delle app per lo Status Panel."""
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
# DISCOVERY & HEARTBEAT MONITORING (UDP Multicast + Sync Live)
# -------------------------------------------------------------
def _parse_typed_pairs(segment):
    cleaned = [p.strip().strip('*').strip('"').strip("'") for p in re.split(r'[|,]', segment)]
    tokens = [p for p in cleaned if p and p.upper() != "NULL"]
    pairs = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        tl = tok.lower()
        if tl in _TYPE_ALIASES:
            pairs.append((None, _TYPE_ALIASES[tl]))
            i += 1
        elif i + 1 < len(tokens) and tokens[i + 1].lower() in _TYPE_ALIASES:
            pairs.append((tok, _TYPE_ALIASES[tokens[i + 1].lower()]))
            i += 2
        else:
            pairs.append((tok, ""))
            i += 1
    return pairs


def _parse_service_signature(tweet, kw_meta):
    """Estrae firma e classificazione strettamente dal tweet Service Atlas (zero euristiche sui nomi)."""
    api_str = str(tweet.get("API") or "")
    in_pairs, out_pairs = [], []

    if ":[" in api_str and "]:" in api_str:
        before_out, after_colon = api_str.split("]:", 1)
        in_seg = before_out.split(":[", 1)[1].strip()
        out_seg = after_colon.strip()
        if (out_seg.startswith("(") and out_seg.endswith(")")) or (out_seg.startswith("[") and out_seg.endswith("]")):
            out_seg = out_seg[1:-1].strip()
        in_pairs = _parse_typed_pairs(in_seg)
        out_pairs = _parse_typed_pairs(out_seg)

    params = [p[0] or f"p{idx + 1}" for idx, p in enumerate(in_pairs)]
    param_types = [p[1] or "string" for p in in_pairs]

    if in_pairs or ":[" in api_str:
        num_inputs = len(in_pairs)
    else:
        raw_in = tweet.get("Inputs")
        if isinstance(raw_in, list):
            params = [str(p) for p in raw_in]
            num_inputs = len(params)
        elif isinstance(raw_in, int):
            num_inputs = raw_in
        else:
            num_inputs = 0

    if not params and isinstance(tweet.get("Params"), list):
        params = [str(p) for p in tweet["Params"]]
    if not param_types and isinstance(tweet.get("ParamTypes"), list):
        param_types = [_TYPE_ALIASES.get(str(t).lower(), str(t).lower()) for t in tweet["ParamTypes"]]
    while len(param_types) < num_inputs:
        param_types.append("int")

    raw_out = tweet.get("Output") or tweet.get("Output Type") or tweet.get("OutputType") or (out_pairs[0][1] if out_pairs else "void")
    out_type = _TYPE_ALIASES.get(str(raw_out).strip().lower(), str(raw_out).strip().lower() or "void")

    raw_svc_type = str(tweet.get("Type") or "").strip().lower()
    is_sensor = (raw_svc_type in ("report", "sensor")) or (out_type not in ("", "void", "null"))

    output_label = (
        kw_meta.get("label")
        or tweet.get("Output Description")
        or tweet.get("OutputDescription")
        or (out_pairs[0][0] if out_pairs and out_pairs[0][0] else "")
        or ("Value" if is_sensor else "")
    )
    return is_sensor, num_inputs, params, param_types, out_type, output_label


def _prune_orphan_devices(thing_id=None):
    active_keys = {f"{s['thing']}.{s['entity']}" for s in REGISTERED_SERVICES}
    for key in list(DEVICE_STATUS.keys()):
        if thing_id and DEVICE_STATUS[key].get("thing") != thing_id:
            continue
        if key not in active_keys:
            del DEVICE_STATUS[key]


def _remove_thing_locked(thing_id):
    DISCOVERED_THINGS.pop(thing_id, None)
    REGISTERED_SERVICES[:] = [s for s in REGISTERED_SERVICES if s.get("thing") != thing_id]
    DISCOVERED_RELATIONSHIPS[:] = [
        r for r in DISCOVERED_RELATIONSHIPS
        if r.get("thing") != thing_id and r.get("fs_thing") != thing_id and r.get("ss_thing") != thing_id
    ]
    for key in [k for k, d in DEVICE_STATUS.items() if d.get("thing") == thing_id]:
        del DEVICE_STATUS[key]


def _upsert_service_locked(thing_id, svc_name, svc_entity, svc_type, num_inputs, params, param_types, out_type, output_label, kw_meta, app_cat, desc, atlas_type, now):
    existing = next((s for s in REGISTERED_SERVICES if s["name"] == svc_name and s["thing"] == thing_id), None)
    fields = {
        "name": svc_name,
        "thing": thing_id,
        "entity": svc_entity,
        "type": svc_type,
        "atlas_type": atlas_type,
        "inputs": num_inputs,
        "params": params,
        "param_types": param_types,
        "return": out_type,
        "output_label": output_label,
        "unit": kw_meta.get("unit", ""),
        "channel": kw_meta.get("channel", ""),
        "role": kw_meta.get("role", ""),
        "options": kw_meta.get("options", []),
        "app_category": app_cat,
        "description": desc,
        "last_seen": now,
        "missed_cycles": 0
    }
    if existing:
        existing.update(fields)
        target = existing
    else:
        REGISTERED_SERVICES.append(fields)
        target = fields
        print(f"[Discovery] Servizio registrato: {thing_id}.{svc_name} [{svc_type}] (Inputs: {num_inputs})")

    _ensure_device_entry(thing_id, svc_entity, svc_meta=target)


def process_tweet(tweet, source_ip=None):
    """Elabora un tweet JSON ricevuto nello smart space e gestisce aggiunte/modifiche/heartbeat."""
    tweet_type = tweet.get("Tweet Type") or tweet.get("tweet_type") or tweet.get("Type") or ""
    thing_id = tweet.get("Thing ID") or tweet.get("Thing_ATID") or tweet.get("thing_id")
    if not thing_id:
        return
    now = time.time()

    with STATE_LOCK:
        if any(k in tweet_type for k in ["Bye", "Unregister", "Offline"]):
            _remove_thing_locked(thing_id)
            print(f"[Heartbeat] Thing {thing_id} disconnesso -> rimosso")
            return

        raw_ip = str(tweet.get("IP") or "").strip()
        tweet_ip = raw_ip if (raw_ip and raw_ip not in ("0.0.0.0", "null", "NULL")) else source_ip
        space_id = tweet.get("Space ID") or tweet.get("space_id") or ""

        if thing_id not in DISCOVERED_THINGS:
            DISCOVERED_THINGS[thing_id] = {
                "thing_id": thing_id,
                "name": thing_id,
                "ip": tweet_ip or "",
                "port": ATLAS_PORT,
                "space": space_id,
                "entities": [],
                "status": "online",
                "last_seen": now,
                "cycle_start": now,
                "cycle_services": set(),
                "cycle_relationships": set(),
                "observed_cycle_sec": None,
                "cycles_seen": 0
            }
        else:
            tentry = DISCOVERED_THINGS[thing_id]
            tentry["status"] = "online"
            tentry["last_seen"] = now
            if tweet_ip:
                tentry["ip"] = tweet_ip
            if space_id:
                tentry["space"] = space_id

        tentry = DISCOVERED_THINGS[thing_id]

        if "Heartbeat" in tweet_type:
            if isinstance(tweet.get("services"), list):
                declared_names = set()
                for s in tweet["services"]:
                    sname = s.get("name") or s.get("Service Name")
                    if not sname:
                        continue
                    declared_names.add(sname)
                    kw_meta = _parse_keywords(s.get("keywords", ""))
                    sret = s.get("return", "void")
                    raw_t = str(s.get("atlas_type") or s.get("type") or "").strip().lower()
                    is_sensor = (raw_t in ("report", "sensor")) or (str(sret).lower() not in ("", "void", "null"))
                    stype = "Sensor" if is_sensor else "Actuator"
                    sentity = s.get("entity", "DefaultEntity")
                    sinputs = int(s.get("inputs", s.get("num_inputs", 0)))
                    sparams = s.get("params", [])
                    sptypes = s.get("param_types", ["int"] * len(sparams))
                    slabel = kw_meta.get("label") or s.get("output_label") or ("Value" if is_sensor else "")
                    _upsert_service_locked(
                        thing_id, sname, sentity, stype, sinputs, sparams, sptypes, sret, slabel,
                        kw_meta, s.get("app_category", ""), s.get("description", ""), s.get("atlas_type", ""), now
                    )
                REGISTERED_SERVICES[:] = [
                    s for s in REGISTERED_SERVICES
                    if s["thing"] != thing_id or s["name"] in declared_names
                ]
                _prune_orphan_devices(thing_id)
            return

        if any(k in tweet_type for k in ["Identity", "Thing"]):
            if "Entity" in tweet_type:
                entity_id = tweet.get("ID") or tweet.get("Entity ID") or ""
                entity_name = tweet.get("Name") or entity_id
                if entity_id:
                    existing_ent = next((e for e in tentry["entities"] if e.get("id") == entity_id), None)
                    if existing_ent:
                        existing_ent["name"] = entity_name
                    else:
                        tentry["entities"].append({
                            "id": entity_id,
                            "name": entity_name,
                            "type": tweet.get("Type", "Built-In")
                        })
                    dev_key = f"{thing_id}.{entity_id}"
                    if dev_key in DEVICE_STATUS:
                        DEVICE_STATUS[dev_key]["name"] = entity_name
            elif "Language" in tweet_type:
                if tweet.get("Port"):
                    try:
                        tentry["port"] = int(tweet.get("Port"))
                    except ValueError:
                        pass
            else:
                # Identity_Thing segna l'inizio di un nuovo ciclo di annuncio Atlas
                if tweet.get("Thing_Name") or tweet.get("Name"):
                    tentry["name"] = tweet.get("Thing_Name") or tweet.get("Name")

                gap = now - tentry.get("cycle_start", now)
                if gap > 1.5:
                    prev_cycle = tentry.get("observed_cycle_sec")
                    tentry["observed_cycle_sec"] = gap if prev_cycle is None else (0.7 * prev_cycle + 0.3 * gap)
                    tentry["cycles_seen"] = tentry.get("cycles_seen", 0) + 1
                    seen_in_cycle = tentry.get("cycle_services", set())
                    if tentry["cycles_seen"] >= 1:
                        to_remove = []
                        for s in REGISTERED_SERVICES:
                            if s["thing"] == thing_id:
                                if s["name"] in seen_in_cycle:
                                    s["missed_cycles"] = 0
                                else:
                                    s["missed_cycles"] = s.get("missed_cycles", 0) + 1
                                    if s["missed_cycles"] >= 2:
                                        to_remove.append(s)
                        for s in to_remove:
                            REGISTERED_SERVICES.remove(s)
                            print(f"[Heartbeat] Servizio {thing_id}.{s['name']} assente per 2 cicli -> rimosso")
                        if to_remove:
                            _prune_orphan_devices(thing_id)
                        seen_rels = tentry.get("cycle_relationships", set())
                        rels_to_remove = []
                        for r in DISCOVERED_RELATIONSHIPS:
                            if r.get("thing") == thing_id:
                                if r.get("name") in seen_rels:
                                    r["missed_cycles"] = 0
                                else:
                                    r["missed_cycles"] = r.get("missed_cycles", 0) + 1
                                    if r["missed_cycles"] >= 2:
                                        rels_to_remove.append(r)
                        for r in rels_to_remove:
                            DISCOVERED_RELATIONSHIPS.remove(r)
                            print(f"[Heartbeat] Relazione {thing_id}.{r['name']} assente per 2 cicli -> rimossa")
                    tentry["cycle_start"] = now
                    tentry["cycle_services"] = set()
                    tentry["cycle_relationships"] = set()

        elif "Service" in tweet_type:
            svc_name = tweet.get("Name") or tweet.get("Service Name")
            if svc_name:
                svc_entity = tweet.get("Entity ID", "DefaultEntity")
                kw_meta = _parse_keywords(tweet.get("Keywords", ""))
                is_sensor, num_inputs, params, param_types, out_type, output_label = _parse_service_signature(tweet, kw_meta)
                svc_type = "Sensor" if is_sensor else "Actuator"

                tentry.setdefault("cycle_services", set()).add(svc_name)
                _upsert_service_locked(
                    thing_id, svc_name, svc_entity, svc_type, num_inputs, params, param_types,
                    out_type, output_label, kw_meta,
                    tweet.get("AppCategory", ""), tweet.get("Description", ""), tweet.get("Type", ""), now
                )

        elif "Relationship" in tweet_type:
            fs_name = str(tweet.get("FS name") or tweet.get("First Service") or tweet.get("Input1") or "").strip()
            ss_name = str(tweet.get("SS name") or tweet.get("Second Service") or tweet.get("Input2") or "").strip()
            rel_name = str(tweet.get("Name") or tweet.get("Relationship ID") or (f"{fs_name}_to_{ss_name}" if fs_name and ss_name else "")).strip()
            if rel_name and fs_name and ss_name:
                fs_thing = str(tweet.get("FS tID") or thing_id).strip()
                ss_thing = str(tweet.get("SS tID") or thing_id).strip()
                raw_type = str(tweet.get("Type") or tweet.get("type") or "").strip()
                tl = raw_type.lower()
                kind = "condition" if ("cond" in tl or tl == "if") else "order"
                tentry.setdefault("cycle_relationships", set()).add(rel_name)
                rel_fields = {
                    "name": rel_name,
                    "thing": thing_id,
                    "space": space_id,
                    "type": raw_type or kind,
                    "kind": kind,
                    "category": str(tweet.get("Category") or "").strip(),
                    "owner": str(tweet.get("Owner") or "").strip(),
                    "description": str(tweet.get("Description") or "").strip(),
                    "fs_name": fs_name,
                    "ss_name": ss_name,
                    "fs_thing": fs_thing,
                    "ss_thing": ss_thing,
                    "last_seen": now,
                    "missed_cycles": 0
                }
                existing_rel = next((r for r in DISCOVERED_RELATIONSHIPS if r.get("thing") == thing_id and r.get("name") == rel_name), None)
                if existing_rel:
                    existing_rel.update(rel_fields)
                else:
                    DISCOVERED_RELATIONSHIPS.append(rel_fields)
                    print(f"[Discovery] Nuova Relazione rilevata: {thing_id}.{rel_name} [{kind}] ({fs_thing}.{fs_name} -> {ss_thing}.{ss_name})")


def _get_thing_ttls(info):
    cycle = info.get("observed_cycle_sec")
    offline_sec = ENV_THING_OFFLINE_SEC if ENV_THING_OFFLINE_SEC is not None else (
        max(4.0, min(180.0, cycle * 1.6)) if cycle else DEFAULT_THING_OFFLINE_SEC
    )
    remove_sec = ENV_THING_TTL if ENV_THING_TTL is not None else (
        max(offline_sec + 4.0, min(360.0, cycle * 2.8)) if cycle else max(offline_sec + 15.0, DEFAULT_THING_TTL)
    )
    service_ttl = ENV_SERVICE_TTL if ENV_SERVICE_TTL is not None else (
        max(remove_sec + 2.0, min(400.0, cycle * 3.0)) if cycle else DEFAULT_SERVICE_TTL
    )
    return offline_sec, remove_sec, service_ttl


def start_heartbeat_monitor():
    """Controlla periodicamente la vitalità adattiva di Thing e Servizi rimuovendo quelli scaduti."""
    def monitor():
        while True:
            time.sleep(HEARTBEAT_INTERVAL)
            now = time.time()
            with STATE_LOCK:
                for tid, info in list(DISCOVERED_THINGS.items()):
                    offline_sec, remove_sec, _ = _get_thing_ttls(info)
                    age = now - info.get("last_seen", now)
                    if age > remove_sec:
                        _remove_thing_locked(tid)
                        print(f"[Heartbeat] Thing {tid} scaduto ({age:.1f}s > {remove_sec:.1f}s) -> eliminato")
                    elif age > offline_sec and info.get("status") != "offline":
                        info["status"] = "offline"
                        for dev in DEVICE_STATUS.values():
                            if dev.get("thing") == tid:
                                dev["online"] = False

                before = len(REGISTERED_SERVICES)
                expired = [
                    s for s in REGISTERED_SERVICES
                    if (now - s.get("last_seen", now)) > _get_thing_ttls(DISCOVERED_THINGS.get(s.get("thing", ""), {}))[2]
                ]
                if expired:
                    REGISTERED_SERVICES[:] = [s for s in REGISTERED_SERVICES if s not in expired]
                    for s in expired:
                        print(f"[Heartbeat] Servizio {s['thing']}.{s['name']} scaduto -> eliminato")
                    if len(REGISTERED_SERVICES) != before:
                        _prune_orphan_devices()

                expired_rels = [
                    r for r in DISCOVERED_RELATIONSHIPS
                    if (now - r.get("last_seen", now)) > _get_thing_ttls(DISCOVERED_THINGS.get(r.get("thing", ""), {}))[2]
                ]
                if expired_rels:
                    DISCOVERED_RELATIONSHIPS[:] = [r for r in DISCOVERED_RELATIONSHIPS if r not in expired_rels]
                    for r in expired_rels:
                        print(f"[Heartbeat] Relazione {r['thing']}.{r['name']} scaduta -> eliminata")

    t = threading.Thread(target=monitor, daemon=True)
    t.start()


def parse_atlas_json(raw):
    """Parsa il JSON di un tweet Atlas gestendo eventuali virgolette non escaped nei campi API."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        fixed = re.sub(r':\[([^\]]*)\]:', lambda m: ':[' + m.group(1).replace('"', '') + ']:', raw)
        fixed = re.sub(r':\(([^)]*)\)', lambda m: ':(' + m.group(1).replace('"', '') + ')', fixed)
        return json.loads(fixed)


def start_multicast_listener():
    """Thread in background che ascolta i tweet multicast di Atlas (232.1.1.1:1235)."""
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
                try:
                    s_idx = raw_str.find('{')
                    e_idx = raw_str.rfind('}')
                    if s_idx != -1 and e_idx != -1 and e_idx >= s_idx:
                        clean_json = raw_str[s_idx:e_idx + 1]
                        tweet = parse_atlas_json(clean_json)
                        process_tweet(tweet, addr[0])
                except Exception as e:
                    print(f"[Tweet Listener Warning] Errore parsing JSON da {addr[0]}: {e}")
        except Exception as e:
            print(f"[Tweet Listener Error] Multicast non attivo ({e}).")

    t = threading.Thread(target=listen, daemon=True)
    t.start()


def get_things_snapshot():
    now = time.time()
    with STATE_LOCK:
        things = []
        for t in DISCOVERED_THINGS.values():
            age = max(0, int(now - t.get("last_seen", now)))
            cycle = t.get("observed_cycle_sec")
            things.append({
                "thing_id": t["thing_id"],
                "name": t["name"],
                "ip": t["ip"],
                "port": t["port"],
                "space": t["space"],
                "entities": list(t.get("entities", [])),
                "status": t.get("status", "online"),
                "last_seen_ago": f"{age}s ago",
                "observed_cycle": round(cycle, 1) if cycle else None
            })
        return things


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
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def _send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        parsed_url = urlparse(self.path)
        path = parsed_url.path
        query = parse_qs(parsed_url.query)

        if path == '/api/services':
            with STATE_LOCK:
                sorted_svcs = sorted(
                    [
                        {
                            "name": s["name"],
                            "thing": s["thing"],
                            "entity": s["entity"],
                            "type": s["type"],
                            "atlas_type": s.get("atlas_type", ""),
                            "inputs": s["inputs"],
                            "params": list(s.get("params", [])),
                            "param_types": list(s.get("param_types", [])),
                            "return": s["return"],
                            "output_label": s.get("output_label", ""),
                            "unit": s.get("unit", ""),
                            "channel": s.get("channel", ""),
                            "role": s.get("role", ""),
                            "options": list(s.get("options", [])),
                            "app_category": s.get("app_category", ""),
                            "description": s.get("description", "")
                        }
                        for s in REGISTERED_SERVICES
                    ],
                    key=lambda s: (s.get('thing', ''), s.get('name', '').lower())
                )
            self._send_json({'services': sorted_svcs})

        elif path == '/api/things':
            self._send_json({'things': get_things_snapshot()})

        elif path == '/api/relationships':
            with STATE_LOCK:
                svc_index = {(s["thing"], s["name"]) for s in REGISTERED_SERVICES}
                rels = []
                for r in sorted(DISCOVERED_RELATIONSHIPS, key=lambda x: (x.get("thing", ""), x.get("name", "").lower())):
                    fs_on = r["fs_thing"] in DISCOVERED_THINGS and DISCOVERED_THINGS[r["fs_thing"]].get("status") != "offline"
                    ss_on = r["ss_thing"] in DISCOVERED_THINGS and DISCOVERED_THINGS[r["ss_thing"]].get("status") != "offline"
                    fs_avail = fs_on and ((r["fs_thing"], r["fs_name"]) in svc_index)
                    ss_avail = ss_on and ((r["ss_thing"], r["ss_name"]) in svc_index)
                    rels.append({
                        "name": r["name"],
                        "thing": r["thing"],
                        "space": r.get("space", ""),
                        "type": r.get("type", ""),
                        "kind": r.get("kind", "order"),
                        "category": r.get("category", ""),
                        "owner": r.get("owner", ""),
                        "description": r.get("description", ""),
                        "fs_name": r["fs_name"],
                        "ss_name": r["ss_name"],
                        "fs_thing": r["fs_thing"],
                        "ss_thing": r["ss_thing"],
                        "fs_available": fs_avail,
                        "ss_available": ss_avail,
                        "ready": fs_avail and ss_avail
                    })
            self._send_json({'relationships': rels})

        elif path == '/api/telemetry':
            self._send_json(get_telemetry_snapshot())

        elif path == '/api/meta':
            with STATE_LOCK:
                spaces = sorted({t.get("space") for t in DISCOVERED_THINGS.values() if t.get("space")})
                targets = [
                    f"{t['thing_id']} ({t['ip']}:{t['port']})"
                    for t in DISCOVERED_THINGS.values() if t.get("ip")
                ]
                meta = {
                    "edge_ip": get_local_ip(),
                    "port": PORT,
                    "space": ", ".join(spaces) if spaces else "Scanning...",
                    "spaces": spaces,
                    "targets": targets,
                    "working_dir": APPS_DIR,
                    "things_count": len(DISCOVERED_THINGS),
                    "services_count": len(REGISTERED_SERVICES)
                }
            self._send_json(meta)

        elif path == '/api/apps':
            self._send_json({'apps': get_saved_apps(), 'working_dir': APPS_DIR})

        elif path == '/api/apps/load':
            filename = sanitize_iot_filename(query.get('file', [''])[0])
            fpath = os.path.join(APPS_DIR, filename)
            if os.path.exists(fpath):
                with open(fpath, 'r', encoding='utf-8') as f:
                    app_data = json.load(f)
                self._send_json(app_data)
            else:
                self._send_json({'error': 'App file not found'}, status=404)

        elif path == '/api/apps/status':
            self._send_json({'running_apps': get_app_statuses()})

        elif path == '/api/execute/status':
            self._send_json({
                "status": EDITOR_RUN["status"],
                "telemetry": get_telemetry_snapshot(),
                "logs": list(EDITOR_RUN["logs"])
            })

        else:
            super().do_GET()

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(length).decode()) if length else {}

        if self.path == '/api/register':
            now = time.time()
            with STATE_LOCK:
                def _register_item(s):
                    tid = s.get("thing")
                    sname = s.get("name")
                    if not tid or not sname:
                        return
                    kw_meta = _parse_keywords(s.get("keywords", ""))
                    sret = s.get("return", "void")
                    raw_t = str(s.get("atlas_type") or s.get("type") or "").strip().lower()
                    is_sensor = (raw_t in ("report", "sensor")) or (str(sret).lower() not in ("", "void", "null"))
                    stype = "Sensor" if is_sensor else "Actuator"
                    sparams = s.get("params", [])
                    sptypes = s.get("param_types", ["int"] * len(sparams))
                    _upsert_service_locked(
                        tid, sname, s.get("entity", "DefaultEntity"), stype,
                        int(s.get("inputs", len(sparams))), sparams, sptypes, sret,
                        kw_meta.get("label") or s.get("output_label", ""), kw_meta,
                        s.get("app_category", ""), s.get("description", ""), s.get("atlas_type", ""), now
                    )

                if isinstance(body, list):
                    for item in body:
                        _register_item(item)
                elif isinstance(body, dict):
                    if "services" in body:
                        for item in body["services"]:
                            _register_item(item)
                    else:
                        process_tweet(body, self.client_address[0])
            self._send_json({"status": "registered"})

        elif self.path == '/api/execute':
            self._send_json(execute_app_code(body.get('code', '')))

        elif self.path == '/api/execute/stop':
            self._send_json(stop_editor_execution())

        elif self.path in ['/api/apps/save', '/api/apps/upload']:
            self._send_json(save_app_file(body))

        elif self.path == '/api/apps/activate':
            self._send_json(activate_app(body.get('filename', '')))

        elif self.path == '/api/apps/stop':
            self._send_json(stop_app(body.get('filename', '')))

        elif self.path == '/api/apps/delete':
            self._send_json(delete_app(body.get('filename', '')))

        else:
            self._send_json({"error": "Endpoint not found"}, status=404)


def open_dashboard():
    """Apre automaticamente il browser alla dashboard web."""
    url = f"http://localhost:{PORT}"
    print(f"[Browser] Apertura automatica della dashboard su {url}...")
    webbrowser.open_new(url)


if __name__ == '__main__':
    start_multicast_listener()
    start_heartbeat_monitor()

    server = ThreadingHTTPServer(('0.0.0.0', PORT), EdgeHandler)
    print("=" * 60)
    print(f"Atlas IoT Edge Server avviato su http://localhost:{PORT}")
    print(f"IP locale nodo Edge: {get_local_ip()}")
    print(f"Atlas Working Dir:   {APPS_DIR}")
    print("=" * 60)

    initial_apps = get_saved_apps()
    print(f"[App Manager] Trovate {len(initial_apps)} app salvate in working directory.")

    if os.environ.get("ATLAS_NO_BROWSER") != "1":
        Timer(1.0, open_dashboard).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEdge server interrotto.")
