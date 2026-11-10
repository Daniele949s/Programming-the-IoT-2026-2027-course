#!/usr/bin/env python3
"""
main.py - Atlas IoT Application IDE FastAPI & WebSocket Server
Programming the Internet of Things (Prof. Sumi Helal)
FDFgroup: Filippo Del Duca, Filippo Gallinella, Daniele Maccagnan

Features:
- Asynchronous FastAPI RESTful API for App Manager and Smart Space telemetry
- WebSocket endpoint (/ws/status) for real-time push of discovered metadata, process state, and live logs
- Static file serving for Tabler, Vis.js, and Rete.js frontend
"""

import os
import sys
import json
import socket
import asyncio
from contextlib import asynccontextmanager
from typing import Set, Dict, Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import atlas
import apps_manager

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, 'static')
PORT = 5001

# Active WebSocket connections
active_connections: Set[WebSocket] = set()
loop: asyncio.AbstractEventLoop = None

def broadcast_ws(event_type: str, data: Any):
    """Thread-safe WebSocket broadcaster from background threads"""
    global loop
    if loop and active_connections:
        message = json.dumps({"event": event_type, "data": data})
        for ws in list(active_connections):
            try:
                asyncio.run_coroutine_threadsafe(ws.send_text(message), loop)
            except Exception:
                pass

# Register observer callbacks from atlas and apps_manager
atlas.register_discovery_listener(broadcast_ws)
apps_manager.register_status_listener(broadcast_ws)

@asynccontextmanager
async def lifespan(app: FastAPI):
    global loop
    loop = asyncio.get_running_loop()
    
    # Start multicast listener
    stop_event = atlas.start_discovery_listener()
    apps_manager.add_log(f"FastAPI Server initialized on port {PORT}. Listening for Atlas tweets...")
    
    yield
    
    # Cleanup on shutdown
    stop_event.set()
    apps_manager.add_log("FastAPI Server shutting down. Turning off LEDs...")
    atlas.call_service("RPi_1", "Turn_Off_LEDs", "()")

app = FastAPI(
    title="Atlas IoT Application IDE",
    description="IDE for the Atlas 3.0 Platform - Fall 2026",
    version="2.0.0",
    lifespan=lifespan
)

# -------------------------------------------------------------
# RESTful API Endpoints
# -------------------------------------------------------------

@app.get("/api/info")
async def get_info():
    """Space metadata and IDE host information"""
    host_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        host_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass

    snap = atlas.get_discovery_snapshot()
    return {
        "space_id": atlas.DEFAULT_SPACE_ID,
        "ide_address": f"http://{host_ip}:{PORT}",
        "host_ip": host_ip,
        "port": PORT,
        "working_dir": apps_manager.WORKING_DIR,
        "discovery_status": snap["status"],
        "last_tweet": snap["last_tweet"],
        "first_tweet_received": snap["first_tweet_received"]
    }

@app.get("/api/things")
async def get_things():
    """Returns discovered IoT Things"""
    return {"things": atlas.get_discovery_snapshot()["things"]}

@app.get("/api/services")
async def get_services():
    """Returns services sorted alphabetically"""
    return {"services": atlas.get_discovery_snapshot()["services"]}

@app.get("/api/relationships")
async def get_relationships():
    """Returns discovered relationships for graph visualization"""
    return {"relationships": atlas.get_discovery_snapshot()["relationships"]}

# App Manager RESTful Routes
@app.get("/api/apps")
async def get_apps():
    """Lists .iot applications stored in working directory"""
    return {
        "apps": apps_manager.list_apps(),
        "working_dir": apps_manager.WORKING_DIR
    }

@app.get("/api/apps/{name}")
async def get_app_by_name(name: str):
    """Loads a specific app (UPLOAD functionality)"""
    app_doc = apps_manager.get_app(name)
    if not app_doc:
        raise HTTPException(status_code=404, detail=f"App '{name}' not found")
    return app_doc

@app.post("/api/apps")
async def post_save_app(request: Request):
    """Saves or updates an application (SAVE functionality, enforcing .iot)"""
    payload = await request.json()
    saved = apps_manager.save_app(payload)
    return {"status": "saved", "app": saved}

@app.delete("/api/apps/{name}")
async def delete_app_by_name(name: str):
    """Deletes an app from disk and stops it if active (DELETE functionality)"""
    ok = apps_manager.delete_app(name)
    if not ok:
        raise HTTPException(status_code=404, detail=f"App '{name}' not found or cannot be deleted")
    return {"status": "ok", "deleted": name}

@app.post("/api/apps/{name}/activate")
async def activate_app_route(name: str, request: Request):
    """Activates an application lifecycle"""
    try:
        body = await request.json()
    except Exception:
        body = {}
    res = apps_manager.activate_app(name, body if body else None)
    return res

@app.post("/api/apps/{name}/stop")
async def stop_app_route(name: str):
    """Halts an active application"""
    ok = apps_manager.stop_app(name)
    return {"status": "stopped" if ok else "not_active", "name": name}

@app.post("/api/execute")
async def execute_snippet(request: Request):
    """Executes a single rule snippet for quick testing"""
    body = await request.json()
    code = body.get("code", "")
    res = apps_manager.execute_rule(code)
    return {"status": "ok", "result": res}

@app.post("/api/turn_off")
async def emergency_turn_off():
    """Emergency actuator shutdown"""
    atlas.call_service("RPi_1", "Turn_Off_LEDs", "()")
    return {"status": "ok"}

@app.get("/api/status")
async def get_status():
    """Returns current Status Panel telemetry"""
    return apps_manager.get_status_snapshot()

# -------------------------------------------------------------
# WebSocket Real-Time Push Stream
# -------------------------------------------------------------
@app.websocket("/ws/status")
async def websocket_status_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.add(websocket)
    
    # Push initial full snapshot immediately upon connection
    init_payload = {
        "event": "init_state",
        "data": {
            "discovery": atlas.get_discovery_snapshot(),
            "status": apps_manager.get_status_snapshot(),
            "working_dir": apps_manager.WORKING_DIR
        }
    }
    await websocket.send_text(json.dumps(init_payload))
    
    try:
        while True:
            # Keep-alive and receive client messages if any
            client_msg = await websocket.receive_text()
            # If client sends a ping or command
            if client_msg == "ping":
                await websocket.send_text(json.dumps({"event": "pong"}))
    except WebSocketDisconnect:
        active_connections.discard(websocket)
    except Exception:
        active_connections.discard(websocket)

# -------------------------------------------------------------
# Static Files & Dashboard Mounting
# -------------------------------------------------------------
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
async def root():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))

if __name__ == "__main__":
    import uvicorn
    p = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    uvicorn.run("main:app", host="0.0.0.0", port=p, reload=False)
