# Lab 5 & Group Project – Atlas IoT Application IDE Development & Demonstration
**FDFgroup** – Filippo Del Duca, Filippo Gallinella, Daniele Maccagnan  
**Course:** B8019 – Programming the Internet of Things (A.Y. 2026-2027)  
**Professor:** Sumi Helal  

---

## 1. Executive Summary & Evolution from Lab 4

In **Lab 4**, we developed:
1. *Part One:* Microservices exposed through HTTP REST on port 8080 with a minimal single-line mini-IDE.
2. *Part Two:* Hardware microservices integrated into the **Atlas 3.0 Platform** using the declarative `Atlas_IoTDDL.xml` and tested via a standalone script (`demo_app.py`) calling microservices over TCP port 6668.

In this **Group Project (Lab 5)**, we evolve the codebase into a modern, realistic, and full-featured **Atlas IoT Application IDE** for the **Virtual Smart Space (VSS)**:
- **Zero-configuration background discovery**: Listens to Atlas JSON multicast tweets on `232.1.1.1:1235` to discover Things, Services, and Relationships.
- **Asynchronous FastAPI + WebSockets backend**: Real-time push of discovered metadata, process states, and live execution traces to connected IDE clients.
- **Tabler UI Layout**: Ergonomic, responsive multi-tab layout with an initial scanning overlay modal and a sticky bottom Status Panel.
- **Vis.js Interactive Graph Engine**: Real-time graph visualization of service relationships with distinct edges for Order-based (`RUN A THEN B`) and Condition-based (`IF A cond B`) workflows.
- **Rete.js Node-Based Visual Programming Editor**: Drag-and-drop visual composition canvas for building and fine-tuning IoT applications without syntax errors.
- **IoT App Manager**: Full lifecycle control (`Active`, `Stopped`, `Completed`), automatic `.iot` extension enforcement, and persistent file management in the `./apps` working directory.

```text
lab5/
├── main.py                    # FastAPI Application & WebSocket Stream (/ws/status)
├── atlas.py                   # Atlas Engine: Multicast UDP Listener & TCP Socket Client (port 6668)
├── apps_manager.py            # App Manager: Storage, Validation, Execution Lifecycle & Logs
├── virtual_thing.py           # Standalone Simulator of Atlas RPi Thing (TCP 6668 + Multicast)
├── Atlas_IoTDDL.xml           # Atlas DDL specification with Order & Condition relationships
├── test_ide.py                # Automated end-to-end test suite (14/14 tests passing)
├── apps/                      # Atlas Working Directory (.iot applications)
│   ├── proximity_warning.iot  # Recreated Lab 4 Part II Demo Application via Atlas
│   ├── diagnostic_test.iot    # Sequential self-test application (Type 1/2)
│   └── threshold_alarm.iot    # Condition-based proximity alarm (Type 3)
├── static/
│   ├── index.html             # Tabler Dashboard with 4 Tabs & Docked Status Panel
│   ├── style.css              # Custom styles for Vis.js canvas, Rete nodes, and status panel
│   ├── app.js                 # Frontend Controller (WebSocket, Tabler tabs, Vis.js & Rete.js)
│   └── vendor/                # Standalone vendor libraries for 100% offline reliability
│       ├── tabler.min.css / tabler.min.js
│       ├── vis-network.min.js
│       ├── rete.min.js / connection-plugin.min.js
│       └── vue.min.js / vue-render-plugin.min.js
└── README.md                  # Complete documentation and design report
```

---

## 2. Requirement Fulfillment

### Requirement 1: Discover Available Atlas IoT Things
- A background daemon thread in [`atlas.py`](file:///home/daniele949/Desktop/Scuola/2%20anno%20magistrale/Programming%20the%20IoT/Progetto/lab5/atlas.py) binds to the standard Atlas multicast group `232.1.1.1` on port `1235`.
- It dynamically hears and parses incoming JSON tweets into the in-memory runtime store:
  1. `Identity_Thing`: Extracts Thing ID (`RPi_1`), name, owner (`FDFGROUP`), OS, model, and descriptions.
  2. `Identity_Language`: Extracts network communication protocol (`Sockets`), IP, and unicast server port (`6668`).
  3. `Identity_Entity`: Discovers attached entities (`Sensor` - HC-SR04, `TrafficLightPanel` - 3 LEDs).
  4. `Service`: Discovers services (`Read_Distance`, `Boot_Diagnostics`, `Set_Red_LED`, `Set_Yellow_LED`, `Set_Green_LED`, `Set_LEDs`, `Turn_Off_LEDs`), categorizing each into **Sensor (Report)** or **Actuator (Action)**.
  5. `Relationship`: Discovers inter-service links (`Order_BootThenRead`, `Condition_ProximityAlert`).
- Fallback seeding guarantees the IDE opens with a responsive, ready-to-test smart space even before physical hardware boots up.

### Requirement 2: Display Space Meta Information & Tabs
The top banner displays:
- **Smart Space ID**: `VSS`
- **IDE Host Network Address**: Host IP and port where the IDE is launched (e.g., `http://10.201.28.244:5001`).
- **Discovery Status**: Live indicator showing `● Listening (232.1.1.1:1235)` with real-time pulsing dot.
- **Atlas Working Directory**: Active storage directory (`./apps`).
- **Scanning Overlay Modal**: Fades out automatically as soon as initial tweets are received or dismissed by the user.

The dashboard organizes content across four dedicated navigation tabs:
1. **Things Tab**: Displays device cards for all discovered IoT things with hardware vendor, OS, IP address, and ownership.
2. **Services Tab**: Lists services in **alphabetical order** (`Boot_Diagnostics`, `Read_Distance`, `Set_Green_LED`, `Set_LEDs`, `Set_Red_LED`, `Set_Yellow_LED`, `Turn_Off_LEDs`). Features radio filters for *All*, *Sensors*, and *Actuators*, plus a one-click `+ Add to Canvas` button.
3. **Relationships Tab**: Graphically visualizes both Order-based and Condition-based links using interactive network nodes and directed edges in **Vis.js**.
4. **Apps Tab**: The visual application development workspace integrating the **App Manager** and the **Rete.js Node Editor**.

### Requirement 3: IoT Application Editor (Rete.js Visual Canvas)
The editor allows composing and validating IoT applications:
- **Visual Nodes Supported**:
  - **Service Node**: Dynamically populated dropdown of discovered services with Trigger In, Trigger Out, and Sensor Value Out sockets.
  - **Order-Based Relationship Node**: Imposes sequential completion (`First Service` $\rightarrow$ `Second Service`).
  - **Condition-Based Node**: Compares input sensor values with an operator (`<`, `<=`, `>`, `>=`, `==`, `!=`) and threshold value, offering `THEN (DO)` and `ELSE DO` trigger branches.
  - **Sequence / Group Node**: Groups linear sequential executions into ordered steps.
- **Editor Controls**:
  - **SAVE APP**: Saves the app into a `.iot` file. If the user omits the extension, `.iot` is automatically appended; if another extension is provided (e.g., `test.txt`), it is saved as `test.txt.iot`.
  - **FINALIZE**: Validates graph connectivity, serializes the application structure into compliant JSON with executable rules, and adds it to the Apps tab.
  - **CLEAR**: Resets the canvas.
  - **ACTIVATE**: Deploys and executes the application lifecycle directly from the canvas.
  - **Deserialization**: Opening a saved `.iot` file reconstructs the nodes and visual wire connections on the Rete.js canvas.

### Requirement 4: IoT App Manager & Status Panel
- **Working Directory Scanning**: Automatically scans `./apps/` at startup to list all `.iot` files.
- **RESTful Endpoints**:
  - `GET /api/apps`: Lists all saved `.iot` applications.
  - `GET /api/apps/{name}`: Loads/uploads a specific application (UPLOAD).
  - `POST /api/apps`: Saves/overwrites an application (SAVE).
  - `DELETE /api/apps/{name}`: Removes an application from disk and memory (DELETE).
  - `POST /api/apps/{name}/activate` & `POST /api/apps/{name}/stop`: Manages execution lifecycle.
- **WebSocket Streaming (`/ws/status`)**: Broadcasts discovery events, active app state changes, and live execution logs with sub-millisecond latency.
- **Fixed Bottom Status Panel**:
  - Displays all running/completed applications, their start and finish timestamps, and colored status badges (`Active` green, `Stopped` red/orange, `Completed` blue).
  - Contains a live scrolling **Execution Log Console** printing API requests, measured values, and conditional branch decisions.
  - Includes a global emergency actuator reset button (*Turn Off All LEDs*).

---

## 3. Third-Party Open Source Libraries & Design Justification

In compliance with the project guidelines, open-source libraries were deliberately chosen to improve architectural stability, performance, and user experience without introducing redundant complexity:

### 1. FastAPI (Backend Orchestration & WebSockets)
- **Technical Role**: Serves the RESTful endpoints for the IoT App Manager and orchestrates the asynchronous WebSocket connection (`/ws/status`) for real-time telemetry streaming.
- **Design Justification**: Standard synchronous Python HTTP servers (like `http.server`) are blocking and thread-limited, making them ill-suited for streaming live UDP multicast discovery updates and multi-app execution logs simultaneously. FastAPI, built on top of Starlette and `asyncio`, provides high throughput, non-blocking I/O, automatic Pydantic request validation, and native WebSocket support. This allows pushing Atlas smart space events to the frontend with zero polling latency and minimal CPU overhead.

### 2. Tabler UI (Ergonomic Layout & Responsive Design)
- **Technical Role**: Provides the foundational HTML5/CSS/JS component library and design system for the IDE interface.
- **Design Justification**: Designing a custom UI from scratch often leads to visual inconsistency and fragile CSS layouts. Tabler provides a battle-tested, modular dashboard framework that directly maps to the project requirements:
  - Clean implementation of the exact **4 Tabs** (*Things*, *Services*, *Relationships*, *Apps*).
  - Fixed, non-intrusive **Status Panel** docked at the bottom of the viewport for continuous lifecycle monitoring.
  - Native modal system for the initial **"Scanning Smart Space..."** overlay, preventing user interaction until the network listener is ready.
  - Clear visual semantic badges for application lifecycle states (`Active`, `Stopped`, `Completed`).

### 3. Vis.js / vis-network (Interactive Relationship Graph)
- **Technical Role**: Renders an interactive, force-directed network graph of discovered services and their relationships in the *Relationships* tab.
- **Design Justification**: A purely tabular listing of service relationships fails to convey the topological dependencies of a distributed smart space. `vis-network` transforms declarative IoT-DDL relationships into an intuitive visual graph:
  - Discovered services are represented as distinct nodes, visually differentiated by hardware Thing ID and classification (Sensors in emerald green vs Actuators in royal blue).
  - Directed edges represent dependencies: dashed lines for **Order-based relationships** (`RUN A THEN B`) and solid labeled lines for **Condition-based relationships** (`IF A cond B`).
  - Integrated physics simulation, pan, and zoom controls allow developers to explore complex multi-device relationships at a glance.

### 4. Rete.js (Node-Based Visual Programming Editor)
- **Technical Role**: Powers the drag-and-drop visual programming canvas inside the *Apps* tab, enabling developers to compose, connect, and validate IoT applications.
- **Design Justification**: Text-only rule editors are prone to typographical and syntax errors (e.g., misspelled service names or incorrect parameter formats). Rete.js provides a robust, extensible Node-Based Visual Programming framework:
  - Custom nodes (*Service Node*, *Order Relationship Node*, *Condition Node*, *Sequence Node*) restrict connections to valid socket types (Trigger Flow vs Data Value).
  - Guarantees syntactic correctness by construction: users select services from dynamically discovered dropdowns rather than typing manual string identifiers.
  - Provides seamless serialization to native `.iot` JSON format and two-way deserialization, allowing saved applications to be reloaded onto the canvas with their exact node positions and wire connections preserved.

---

## 4. How to Run & Verify

The project runs on **Python 3** using FastAPI and Uvicorn. All frontend vendor assets are bundled locally in [`static/vendor/`](file:///home/daniele949/Desktop/Scuola/2%20anno%20magistrale/Programming%20the%20IoT/Progetto/lab5/static/vendor) for 100% offline reliability.

### Option A: Local Testing with Virtual Atlas Thing (Any PC)

This allows running and verifying the entire IDE on any laptop without physical Raspberry Pis:

```bash
# Terminal 1: Start the Virtual Atlas Thing (Multicast + TCP port 6668)
cd "/home/daniele949/Desktop/Scuola/2 anno magistrale/Programming the IoT/Progetto/lab5"
python3 virtual_thing.py
```

```bash
# Terminal 2: Start the FastAPI IDE Server
cd "/home/daniele949/Desktop/Scuola/2 anno magistrale/Programming the IoT/Progetto/lab5"
.venv/bin/python main.py
# Alternatively: uvicorn main:app --reload --port 5001
```

Open your browser to: **`http://localhost:5001`**

### Option B: Running with Physical Raspberry Pi (Atlas 3.0 Platform)

1. **Deploy DDL on Raspberry Pi:**
   ```bash
   cp Atlas_IoTDDL.xml ~/Desktop/Software/Atlas-IoT_Thing/ConfigurationFiles/
   ```
2. **Start Atlas Middleware on Raspberry Pi:**
   ```bash
   cd ~/Desktop/Software/Atlas-IoT_Thing
   sudo ./Atlas
   ```
3. **Launch the IDE on the Laptop:**
   ```bash
   cd lab5
   .venv/bin/python main.py
   ```
   Open **`http://localhost:5001`**. The IDE discovers `RPi_1` over Wi-Fi and executes microservices over TCP port 6668.

### Option C: Automated End-to-End Test Suite

Run the automated integration test verifying all 14 functional requirements:

```bash
cd "/home/daniele949/Desktop/Scuola/2 anno magistrale/Programming the IoT/Progetto/lab5"
.venv/bin/python test_ide.py
```

*Output:*
```text
=================================================================
 Running Atlas IoT IDE 2.0 (FastAPI + WebSocket) Test Suite
=================================================================
[TEST 1] Starting Virtual Atlas Thing (TCP 6668 & Multicast 232.1.1.1:1235)... OK
[TEST 2] Starting FastAPI Server on port 5056... OK
[TEST 3] Testing GET /api/info endpoint... OK
[TEST 4] Testing GET /api/things endpoint... OK: Found 1 things
[TEST 5] Testing GET /api/services (alphabetical order)... OK: Found 7 services
[TEST 6] Testing GET /api/relationships... OK: Found 2 relationships
[TEST 7] Testing POST /api/apps (SAVE with auto .iot extension)... OK: Saved as 'e2e_fastapi_app.iot'
[TEST 8] Testing GET /api/apps... OK: Found apps in working directory
[TEST 9] Testing GET /api/apps/{name} (UPLOAD)... OK
[TEST 10] Testing POST /api/apps/{name}/activate... OK: Activated
[TEST 11] Testing GET /api/status... OK: Status 'completed'
[TEST 12] Testing POST /api/apps/{name}/stop... OK
[TEST 13] Testing DELETE /api/apps/{name}... OK: Verified deletion
[TEST 14] Testing WebSocket /ws/status streaming... OK: Verified real-time telemetry frame
=================================================================
 ALL 14 TESTS PASSED SUCCESSFULLY ON FASTAPI + WEBSOCKETS! 
=================================================================
```

---

## 5. Live Demo Walkthrough (Recreating Lab 4 Demo App)

During the oral presentation:
1. Open the **Apps Tab**.
2. Double-click **`proximity_warning.iot`** from the saved apps list. The application's nodes and connections will populate on the Rete.js visual canvas.
3. Click **Activate**.
4. Observe the **Status Panel** at the bottom:
   - `proximity_warning.iot` enters `ACTIVE` status (green badge).
   - The live console displays distance readings continuously sampled via `Read_Distance()`.
   - As distance changes, the appropriate LED service (`Set_LEDs` or `Set_Red_LED`) is actuated.
5. Click **STOP** in the status panel. The app halts cleanly, all LEDs are turned off, and the status changes to `STOPPED` (red badge).

---

## 6. Distribution of Effort

All group members contributed equally to the design, implementation, and verification of the project:

| Group Member | Primary Responsibilities & Contributions | Effort % |
|---|---|---|
| **Filippo Del Duca** | Designed and implemented the Multicast Tweet Discovery Listener (`atlas.py`), JSON tweet parsing for the 5 Atlas tweet types, and FastAPI WebSocket broadcasting. | **33.3%** |
| **Filippo Gallinella** | Developed the Tabler UI multi-tab dashboard (`index.html`, `style.css`, `app.js`), Vis.js interactive relationship graph, and overlay scanning modal. | **33.3%** |
| **Daniele Maccagnan** | Implemented the Rete.js node-based visual application editor, App Manager RESTful API (`apps_manager.py`), Atlas TCP socket client, and the automated test suite (`test_ide.py`). | **33.3%** |

---
