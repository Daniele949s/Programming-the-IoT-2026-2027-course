"""
apps_manager.py - Atlas IoT Application Manager & Lifecycle Engine
Handles:
- Storage & CRUD for .iot applications in the Atlas working directory
- Application validation & serialization/deserialization
- Execution engine for Sequential, Order-based, Condition-based, and Loop applications
- Real-time status tracking & observer hooks for WebSocket broadcasting
"""

import os
import re
import json
import time
import datetime
import threading
import atlas

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WORKING_DIR = os.path.join(BASE_DIR, 'apps')
os.makedirs(WORKING_DIR, exist_ok=True)

# Active managed processes: {app_name: {...}}
MANAGED_APPS = {}
SYSTEM_LOGS = []
_manager_lock = threading.RLock()
_status_listeners = []

def register_status_listener(cb):
    """Registers a listener fn(event_type, data) called on app status change or log"""
    _status_listeners.append(cb)

def notify_status(event_type, data):
    for cb in _status_listeners:
        try:
            cb(event_type, data)
        except Exception:
            pass

def add_log(msg, app_id=None):
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    formatted = f"[{ts}] {msg}"
    with _manager_lock:
        SYSTEM_LOGS.append(formatted)
        if len(SYSTEM_LOGS) > 300:
            SYSTEM_LOGS.pop(0)
        if app_id and app_id in MANAGED_APPS:
            MANAGED_APPS[app_id]["logs"].append(formatted)
            if len(MANAGED_APPS[app_id]["logs"]) > 200:
                MANAGED_APPS[app_id]["logs"].pop(0)
    print(formatted)
    notify_status("log", {"message": formatted, "app_id": app_id})

def sanitize_filename(raw_name):
    """Enforces .iot extension and sanitizes filename against path traversal"""
    fname = os.path.basename(str(raw_name)).strip()
    fname = re.sub(r'[^a-zA-Z0-9._-]', '_', fname)
    if not fname:
        fname = "app"
    if not fname.endswith('.iot'):
        fname += '.iot'
    return fname

def list_apps():
    """Scans working directory and returns list of .iot applications"""
    apps = []
    if not os.path.exists(WORKING_DIR):
        return apps
    for fname in sorted(os.listdir(WORKING_DIR)):
        if fname.endswith('.iot'):
            fpath = os.path.join(WORKING_DIR, fname)
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    data["filename"] = fname
                    apps.append(data)
            except Exception:
                apps.append({
                    "filename": fname,
                    "name": fname,
                    "title": fname,
                    "type": "sequential",
                    "code": ""
                })
    return apps

def get_app(name):
    """Loads a specific .iot file"""
    fname = sanitize_filename(name)
    fpath = os.path.join(WORKING_DIR, fname)
    if not os.path.exists(fpath):
        return None
    with open(fpath, 'r', encoding='utf-8') as f:
        data = json.load(f)
        data["filename"] = fname
        return data

def save_app(payload):
    """Saves app payload into .iot file in working directory"""
    raw_name = payload.get("filename") or payload.get("name") or payload.get("title") or "app.iot"
    fname = sanitize_filename(raw_name)
    fpath = os.path.join(WORKING_DIR, fname)

    now = datetime.datetime.now().isoformat()
    doc = {
        "name": fname,
        "filename": fname,
        "title": payload.get("title", fname),
        "description": payload.get("description", ""),
        "type": payload.get("type", "sequential"),
        "interval_sec": float(payload.get("interval_sec", 0.5)),
        "code": payload.get("code", ""),
        "graph": payload.get("graph", {}),
        "created_at": payload.get("created_at", now),
        "updated_at": now
    }
    with open(fpath, 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=2)
    add_log(f"[App Manager] Saved application '{fname}' to working directory.")
    notify_status("apps_changed", {"action": "save", "filename": fname})
    return doc

def delete_app(name):
    """Deletes app file and stops active instance if running"""
    fname = sanitize_filename(name)
    fpath = os.path.join(WORKING_DIR, fname)
    
    stop_app(fname)
    with _manager_lock:
        if fname in MANAGED_APPS:
            del MANAGED_APPS[fname]

    if os.path.exists(fpath):
        os.remove(fpath)
        add_log(f"[App Manager] Deleted application '{fname}'.")
        notify_status("apps_changed", {"action": "delete", "filename": fname})
        return True
    return False

# -------------------------------------------------------------
# Application Execution Lifecycle Engine
# -------------------------------------------------------------
def parse_call(call_str):
    """Parses 'RPi_1.Read_Distance()' into (thing_id, service_name, args_str)"""
    call_str = call_str.strip().replace("CALL ", "").strip()
    if '(' not in call_str:
        return None, None, "()"
    pfx, rest = call_str.split('(', 1)
    args = rest.rstrip(')').strip()
    inputs = f"({args})" if args else "()"
    if '.' in pfx:
        thing_id, s_name = pfx.split('.', 1)
    else:
        thing_id = "RPi_1"
        s_name = pfx
    return thing_id.strip(), s_name.strip(), inputs

def execute_rule(rule, app_id=None):
    """Executes a single IDE rule statement"""
    r = rule.strip()
    if not r or r.startswith('#'):
        return {"status": "skipped"}

    add_log(f"[{app_id or 'EXEC'}] {r}", app_id)

    # Condition-based: IF <sensor> <op> <thresh> DO <act1> [ELSE DO <act2>]
    if r.upper().startswith("IF ") and " DO " in r:
        body = r[3:].strip()
        cond_part, do_part = body.split(" DO ", 1)
        else_action = None
        if " ELSE DO " in do_part:
            do_action, else_action = do_part.split(" ELSE DO ", 1)
        elif " ELSE " in do_part:
            do_action, else_action = do_part.split(" ELSE ", 1)
            else_action = else_action.replace("DO ", "", 1).strip()
        else:
            do_action = do_part

        matched_op = None
        for op in ['<=', '>=', '!=', '==', '<', '>']:
            if op in cond_part:
                matched_op = op
                break

        if not matched_op:
            return {"status": "error", "error": "No comparison operator"}

        sensor_call, thresh_str = cond_part.split(matched_op, 1)
        t_id, s_name, s_args = parse_call(sensor_call)
        val = atlas.call_service(t_id, s_name, s_args, lambda m: add_log(m, app_id))

        cond_met = False
        try:
            val_f = float(val)
            thresh_f = float(thresh_str.strip())
            cond_met = eval(f"{val_f} {matched_op} {thresh_f}")
            add_log(f"-> Condition ({val_f} {matched_op} {thresh_f}) is {cond_met}", app_id)
        except Exception as e:
            add_log(f"Condition evaluation error: {e}", app_id)

        if cond_met:
            t_id2, s_name2, s_args2 = parse_call(do_action)
            atlas.call_service(t_id2, s_name2, s_args2, lambda m: add_log(m, app_id))
        elif else_action:
            t_id3, s_name3, s_args3 = parse_call(else_action)
            atlas.call_service(t_id3, s_name3, s_args3, lambda m: add_log(m, app_id))
        return {"status": "ok", "met": cond_met}

    # Order-based: RUN <act1> THEN <act2>
    elif " THEN " in r.upper():
        clean = re.sub(r'^RUN\s+', '', r, flags=re.IGNORECASE)
        steps = re.split(r'\s+THEN\s+', clean, flags=re.IGNORECASE)
        for s in steps:
            t_id, s_name, s_args = parse_call(s)
            atlas.call_service(t_id, s_name, s_args, lambda m: add_log(m, app_id))
        return {"status": "ok"}

    # Direct call
    else:
        t_id, s_name, s_args = parse_call(r)
        res = atlas.call_service(t_id, s_name, s_args, lambda m: add_log(m, app_id))
        return {"status": "ok", "result": res}

def _app_runner(app_id):
    """Lifecycle worker thread"""
    with _manager_lock:
        app = MANAGED_APPS.get(app_id)
    if not app:
        return

    stop_event = app["stop_event"]
    code = app.get("code", "")
    interval = float(app.get("interval_sec", 0.5))
    is_loop = (app.get("type") == "loop") or ("LOOP:" in code.upper())

    add_log(f"[App Lifecycle] Started '{app['name']}' (State: ACTIVE)", app_id)
    notify_status("app_state_changed", {"name": app_id, "status": "active"})

    lines = [l.strip() for l in code.split('\n') if l.strip() and not l.strip().startswith('#')]
    init_lines = []
    loop_lines = []
    in_loop = False

    for line in lines:
        if line.upper() == "LOOP:":
            in_loop = True
            is_loop = True
            continue
        if in_loop:
            loop_lines.append(line)
        else:
            init_lines.append(line)

    try:
        # Run init/sequential rules
        for line in init_lines:
            if stop_event.is_set():
                break
            execute_rule(line, app_id)
            time.sleep(0.1)

        # Run loop if configured
        if is_loop and (loop_lines or not init_lines):
            active_loop = loop_lines if loop_lines else init_lines
            while not stop_event.is_set():
                for line in active_loop:
                    if stop_event.is_set():
                        break
                    execute_rule(line, app_id)
                time.sleep(interval)

        # Determine natural completion vs stopped
        with _manager_lock:
            if not stop_event.is_set():
                app["status"] = "completed"
                app["end_time"] = datetime.datetime.now().strftime("%H:%M:%S")
                add_log(f"[App Lifecycle] '{app['name']}' COMPLETED naturally.", app_id)
            else:
                app["status"] = "stopped"
                app["end_time"] = datetime.datetime.now().strftime("%H:%M:%S")
                add_log(f"[App Lifecycle] '{app['name']}' STOPPED by user.", app_id)

    except Exception as e:
        with _manager_lock:
            app["status"] = "error"
            app["end_time"] = datetime.datetime.now().strftime("%H:%M:%S")
        add_log(f"[App Error] '{app['name']}': {e}", app_id)
    finally:
        # Safe cleanup: turn off LEDs
        atlas.call_service("RPi_1", "Turn_Off_LEDs", "()", lambda m: add_log(m, app_id))
        notify_status("app_state_changed", {"name": app_id, "status": app.get("status", "stopped")})

def activate_app(name, payload=None):
    """Starts app execution lifecycle"""
    fname = sanitize_filename(name)
    
    # Load from disk if payload not provided
    if not payload:
        payload = get_app(fname)
    if not payload:
        return {"status": "error", "error": f"App '{fname}' not found"}

    # If already active, stop previous run
    stop_app(fname)
    time.sleep(0.2)

    stop_event = threading.Event()
    now_str = datetime.datetime.now().strftime("%H:%M:%S")

    entry = {
        "id": fname,
        "name": fname,
        "title": payload.get("title", fname),
        "type": payload.get("type", "sequential"),
        "interval_sec": payload.get("interval_sec", 0.5),
        "code": payload.get("code", ""),
        "graph": payload.get("graph", {}),
        "status": "active",
        "start_time": now_str,
        "end_time": None,
        "stop_event": stop_event,
        "logs": []
    }

    worker = threading.Thread(target=_app_runner, args=(fname,), daemon=True)
    entry["thread"] = worker

    with _manager_lock:
        MANAGED_APPS[fname] = entry

    worker.start()
    return {"status": "activated", "app": {
        "name": fname,
        "status": "active",
        "start_time": now_str
    }}

def stop_app(name):
    """Gracefully halts active app"""
    fname = sanitize_filename(name)
    with _manager_lock:
        if fname in MANAGED_APPS:
            entry = MANAGED_APPS[fname]
            if entry["status"] == "active":
                entry["stop_event"].set()
                entry["status"] = "stopped"
                entry["end_time"] = datetime.datetime.now().strftime("%H:%M:%S")
                add_log(f"[App Lifecycle] Stop requested for '{fname}'.", fname)
                notify_status("app_state_changed", {"name": fname, "status": "stopped"})
                return True
    return False

def get_status_snapshot():
    """Returns status panel summary and active apps"""
    with _manager_lock:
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
        return {
            "apps": apps_summary,
            "system_logs": SYSTEM_LOGS[-50:],
            "led_state": atlas.SIMULATED_STATE["leds"]
        }
