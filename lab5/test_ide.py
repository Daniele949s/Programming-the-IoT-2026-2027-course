#!/usr/bin/env python3
"""
test_ide.py - Automated End-to-End Test Suite for Atlas IoT IDE 2.0 (FastAPI)
Tests:
- RESTful App Manager endpoints (GET, POST, DELETE, activate, stop)
- Telemetry endpoints (info, things, services, relationships, status)
- Real-time WebSocket connection on /ws/status
- Multicast tweet discovery and TCP microservice invocation
"""

import os
import sys
import time
import json
import urllib.request
import subprocess
import asyncio
import websockets

TEST_PORT = 5056
BASE_URL = f"http://127.0.0.1:{TEST_PORT}"
WS_URL = f"ws://127.0.0.1:{TEST_PORT}/ws/status"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

def http_get(url):
    with urllib.request.urlopen(url, timeout=3) as r:
        return json.loads(r.read().decode())

def http_post(url, data):
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.loads(r.read().decode())

def http_delete(url):
    req = urllib.request.Request(url, method="DELETE")
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.loads(r.read().decode())

async def test_websocket_stream():
    """Connects to /ws/status and receives initial telemetry frame"""
    async with websockets.connect(WS_URL) as ws:
        msg = await asyncio.wait_for(ws.recv(), timeout=4.0)
        data = json.loads(msg)
        assert data.get("event") == "init_state", f"Unexpected event: {data}"
        assert "discovery" in data.get("data", {}), "Missing discovery in WS init"
        print("  --> WebSocket connection verified! Received init_state frame.")

def run_tests():
    print("=" * 65)
    print(" Running Atlas IoT IDE 2.0 (FastAPI + WebSocket) Test Suite")
    print("=" * 65)

    py_bin = sys.executable

    # 1. Start Virtual Thing
    print("\n[TEST 1] Starting Virtual Atlas Thing (TCP 6668 & Multicast 232.1.1.1:1235)...")
    vthing_proc = subprocess.Popen([py_bin, "virtual_thing.py"], cwd=SCRIPT_DIR)
    time.sleep(1.5)

    # 2. Start FastAPI Server
    print(f"\n[TEST 2] Starting FastAPI Server on port {TEST_PORT}...")
    server_proc = subprocess.Popen([py_bin, "main.py", str(TEST_PORT)], cwd=SCRIPT_DIR)
    time.sleep(2.5)

    try:
        # Test /api/info
        print("\n[TEST 3] Testing GET /api/info endpoint...")
        info = http_get(f"{BASE_URL}/api/info")
        assert info["space_id"] == "VSS", "Space ID mismatch"
        print("  --> /api/info OK:", info)

        # Test /api/things
        print("\n[TEST 4] Testing GET /api/things endpoint...")
        things = http_get(f"{BASE_URL}/api/things")
        assert len(things.get("things", [])) > 0, "No things returned"
        print(f"  --> /api/things OK: Found {len(things['things'])} things")

        # Test /api/services
        print("\n[TEST 5] Testing GET /api/services (alphabetical order)...")
        svcs = http_get(f"{BASE_URL}/api/services").get("services", [])
        assert len(svcs) >= 5, "Insufficient services"
        names = [s["name"] for s in svcs]
        assert names == sorted(names, key=lambda x: x.lower()), "Services not in alphabetical order!"
        print(f"  --> /api/services OK: Found {len(svcs)} services: {names}")

        # Test /api/relationships
        print("\n[TEST 6] Testing GET /api/relationships...")
        rels = http_get(f"{BASE_URL}/api/relationships").get("relationships", [])
        assert len(rels) >= 2, "Insufficient relationships"
        print(f"  --> /api/relationships OK: Found {len(rels)} relationships")

        # Test App Manager: POST /api/apps (SAVE)
        print("\n[TEST 7] Testing POST /api/apps (SAVE with auto .iot extension)...")
        test_payload = {
            "name": "e2e_fastapi_app",
            "title": "E2E FastAPI Test App",
            "type": "sequential",
            "code": "RUN RPi_1.Turn_Off_LEDs() THEN RPi_1.Set_Green_LED(1)"
        }
        save_res = http_post(f"{BASE_URL}/api/apps", test_payload)
        saved_name = save_res["app"]["name"]
        assert saved_name == "e2e_fastapi_app.iot", f"Extension not enforced: {saved_name}"
        print(f"  --> POST /api/apps OK: Saved as '{saved_name}'")

        # Test App Manager: GET /api/apps (LIST)
        print("\n[TEST 8] Testing GET /api/apps...")
        apps_list = http_get(f"{BASE_URL}/api/apps").get("apps", [])
        fnames = [a["filename"] for a in apps_list]
        assert "e2e_fastapi_app.iot" in fnames, "Saved app not found in list"
        print(f"  --> GET /api/apps OK: {fnames}")

        # Test App Manager: GET /api/apps/{name} (UPLOAD)
        print("\n[TEST 9] Testing GET /api/apps/{name} (UPLOAD)...")
        uploaded = http_get(f"{BASE_URL}/api/apps/e2e_fastapi_app.iot")
        assert uploaded["name"] == "e2e_fastapi_app.iot", "Upload mismatch"
        print(f"  --> GET /api/apps/e2e_fastapi_app.iot OK: Loaded '{uploaded['name']}'")

        # Test App Activation: POST /api/apps/{name}/activate
        print("\n[TEST 10] Testing POST /api/apps/{name}/activate...")
        act_res = http_post(f"{BASE_URL}/api/apps/e2e_fastapi_app.iot/activate", {})
        assert act_res["status"] == "activated", "Activation failed"
        print("  --> Activation OK:", act_res)

        time.sleep(1.0)

        # Test Status: GET /api/status
        print("\n[TEST 11] Testing GET /api/status...")
        status = http_get(f"{BASE_URL}/api/status")
        apps_status = status.get("apps", [])
        print("  --> Status Panel apps:", [(a["name"], a["status"]) for a in apps_status])
        target_app = next((a for a in apps_status if a["name"] == "e2e_fastapi_app.iot"), None)
        assert target_app is not None and target_app["status"] in ["completed", "active"], "Unexpected status"

        # Test App Stop: POST /api/apps/{name}/stop
        print("\n[TEST 12] Testing POST /api/apps/{name}/stop...")
        stop_res = http_post(f"{BASE_URL}/api/apps/e2e_fastapi_app.iot/stop", {})
        print("  --> Stop OK:", stop_res)

        # Test App Deletion: DELETE /api/apps/{name}
        print("\n[TEST 13] Testing DELETE /api/apps/{name}...")
        del_res = http_delete(f"{BASE_URL}/api/apps/e2e_fastapi_app.iot")
        assert del_res["status"] == "ok"
        print("  --> DELETE OK:", del_res)

        # Verify deletion
        apps_after = http_get(f"{BASE_URL}/api/apps").get("apps", [])
        assert "e2e_fastapi_app.iot" not in [a["filename"] for a in apps_after], "App still in list after DELETE"
        print("  --> Verified deletion from working directory.")

        # Test WebSocket Endpoint /ws/status
        print("\n[TEST 14] Testing WebSocket /ws/status streaming...")
        asyncio.run(test_websocket_stream())

        print("\n" + "=" * 65)
        print(" ALL 14 TESTS PASSED SUCCESSFULLY ON FASTAPI + WEBSOCKETS! ")
        print("=" * 65)

    finally:
        print("\nCleaning up test processes...")
        try:
            server_proc.terminate()
            vthing_proc.terminate()
            server_proc.wait(timeout=2)
            vthing_proc.wait(timeout=2)
        except Exception:
            server_proc.kill()
            vthing_proc.kill()
        print("Test processes terminated.")

if __name__ == "__main__":
    run_tests()
