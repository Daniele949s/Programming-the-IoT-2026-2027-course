# Lab 4 – Building Microservices for your Smart Space
**FDFgroup** - Filippo Del Duca, Filippo Gallinella, Daniele Maccagnan

**YouTube video:** https://www.youtube.com/watch?v=Jl5WG1143VY


---

## 1. Overview & Virtual Smart Space (VSS) Architecture

The **Virtual Smart Space (VSS)** developed and used for this project involves mainly two layers:
2. **Edge Layer (Laptop)**: Local service discovery registry and a web-based dashboard with a Mini-IDE.
3. **Physical Layer (Raspberry Pi — `RPi_1`)**: Sensor and actuator microservices implemented directly in C++ running directly on hardware.

### Edge Layer
- Web Dasboard & Mini-IDE (HTML/CSS/Javasctipt) on http://localhost:5001
- Service Discovery Registry: Vector of tuple that describes microservices offered by the Physical Layer (RPi)
- Rule Translation (Order-based & Condition-based)

Communicate with the Phisycal Layer with HTTP REST

### Physical Layer
- Part One - Microservices via REST API: port 8080 endpoints (Ultrasonic sensor + Traffic Light actuator made by 3 different LEDs)

- Part Two - Atlas Middleware: port 6686 TCP Socket for service call, microservice compilation driven by IoT-DDL definition (XML format)

### Supported Service Relationships
Services are composed using two fundamental relationships:
1. **Order-Based Relationships**: *Service B runs only after Service A runs successfully to completion.*  
   $$\text{RUN } \text{Service}_A \text{ THEN } \text{Service}_B$$
2. **Condition-Based Relationships**: *Service B runs conditionally based on a specific return value from Service A.*  
   $$\text{IF } \text{Condition}(\text{Service}_A) \text{ DO } \text{Service}_B \text{ [ELSE DO } \text{Service}_C\text{]}$$

---

## 2. Repository Structure

The deliverables are organized into two primary components:

```text
lab4/
├── README.md                      
├── PartOne/                       # Part One: Microservices offered to the edge via HTTP REST
│   ├── rpi/                       # Physical Layer (Raspberry Pi)
│   │   ├── main.cpp               # Microservices orchestrator & REST server
│   │   ├── ultrasonic.hpp         # Ultrasonic Sensor driver header
│   │   ├── ultrasonic.cpp         # Ultrasonic Sensor driver implementation
│   │   ├── semaphore.hpp          # Semaphore actuator (3-LED) header
│   │   ├── semaphore.cpp          # Semaphore actuator implementation
│   │   ├── rest.hpp               # REST endpoint factory
│   │   └── Makefile
│   └── edge/                      # Edge Layer (Dashboard)
│       ├── server.py              # Python HTTP server and rule interpreter
│       └── static/
│           ├── index.html         # Web dashboard & Mini-IDE interface
│           ├── style.css          
│           └── app.js             # Client-side API fetcher
└── PartTwo/                       # Part Two: Atlas Middleware integration
    ├── Atlas_IoTDDL.xml           # Atlas IoT-DDL XML specification
    └── demo_app.py                # Python demo application that uses microservices via Atlas
```

---

## 3. Part One: Connecting Multiple Services to Build an IoT Application

### Step 1: Application Scenario
We designed a **Smart Traffic Light & Proximity Warning System**:
- An ultrasonic sensor detects the distance of approaching objects.
- A 3-LED panel (Red, Yellow, Green) dynamically reflects the distance detected by the sensor:
  - **Red LED active** ($d < 5\,\text{cm}$)
  - **Yellow LED active** ($5\,\text{cm} \le d < 10\,\text{cm}$): Yellow LED active
  - **Green LED active** ($d \ge 10\,\text{cm}$)
  - **all LED active** ($d < 0\,\text{cm}$): Error/Out of range

---

### Step 2: Physical Layer (Hardware Wiring & C++ Microservices)

The physical layer is implemented in **C++** on the Raspberry Pi using `wiringPi` .

#### Software Architecture
The physical layer is modularized into three decoupled components:
1. **`UltrasonicSensor`** (`ultrasonic.hpp` / `ultrasonic.cpp`): Encapsulates Time-of-Flight pulse generation, timing measurement, and safety timeouts.
2. **`SemaphoreActuator`** (`semaphore.hpp` / `semaphore.cpp`): Encapsulates individual and aggregate control of the Red, Yellow, and Green LEDs, including an automatic turn-off destructor.
3. **`main.cpp`**, **`rest.hpp`**: Creates the REST microservices using `cpprestsdk` on port `8080`, automatically registers with the Edge node, and routes incoming HTTP requests to the sensor and actuator objects.

---

### Step 3: Edge Layer & Canonical Service Vectors

Upon startup, the Raspberry Pi transmits its available services to the Edge via HTTP to `/api/register`. Each service is declared using a **4-tuple vector**:

$$\text{Vector} = (\text{RPi identifier}, \, \text{service name}, \, \text{No. of inputs}, \, \text{parameter names})$$

| Service Name | Type | Canonical 4-Tuple Service Vector | Return Type | Description |
|---|---|---|---|---|
| `Read_Distance` | Sensor | `(RPi_1, Read_Distance, 0, None)` | `float (cm)` | Measures distance via ultrasonic pulse time-of-flight |
| `Set_LEDs` | Actuator | `(RPi_1, Set_LEDs, 3, Red Yellow Green)` | `void` | Sets state for all 3 LEDs simultaneously |
| `Set_Red_LED` | Actuator | `(RPi_1, Set_Red_LED, 1, State)` | `void` | Actuates Red LED (1 = ON, 0 = OFF) |
| `Set_Yellow_LED` | Actuator | `(RPi_1, Set_Yellow_LED, 1, State)` | `void` | Actuates Yellow LED (1 = ON, 0 = OFF) |
| `Set_Green_LED` | Actuator | `(RPi_1, Set_Green_LED, 1, State)` | `void` | Actuates Green LED (1 = ON, 0 = OFF) |
| `Turn_Off_LEDs` | Actuator | `(RPi_1, Turn_Off_LEDs, 0, None)` | `void` | Resets all 3 LEDs to the OFF state |

---

### Step 4: Mini-IDE & Rule Parser

The dashboard provides a text-based Mini-IDE supporting the following pseudo-language grammars:

1. **Condition-Based Relationships (`IF ... DO ... [ELSE DO ...]`)**:
   
   *Example*:
   ```text
   IF RPi_1.Read_Distance() < 10 DO RPi_1.Set_LEDs(1, 0, 0) ELSE DO RPi_1.Set_LEDs(0, 0, 1)
   ```

2. **Order-Based Relationships (`RUN ... THEN ...`)**:
   
   *Example*:
   ```text
   RUN RPi_1.Turn_Off_LEDs() THEN RPi_1.Set_Green_LED(1)
   ```

3. **Direct Service Calls (`CALL ...`)**:
   
   *Example*:
   ```text
   CALL RPi_1.Set_Yellow_LED(1)
   ```

---

### Step 5: Application Composition & Orchestration Engine

The Edge orchestrator (`server.py`) handles:
- **Rule Parsing**: Extracts the code submitted via mini-IDE from the web dashboard.
- **Microservice Translation**: Converts high-level IDE rules into REST calls to the RPi

---

### Step 6: Results Display

The web dashboard (`http://localhost:5001`) updates live:
- **Services Table**: Populated dynamically via HTTP request to `/api/services` endpoint.
- **Distance sensed by the ultrasonic sensor**: Displays distance measured in centimeters.
- **LED State Indicator**.
- **Execution Log Window**: Displays real-time API call traces, measured values, and branch evaluation results.

---

### How to Build & Run Part One

#### 1. Start the Edge Server (Laptop)
```bash
cd PartOne/edge
python3 server.py
```
Open **`http://localhost:5001`** in your browser.

#### 2. Compile & Run on the Raspberry Pi
On the Raspberry Pi:
```bash
cd PartOne/rpi
make clean && make
./sensor <LAPTOP_IP>
```

The Pi will register its service vectors with the Edge server specified by the parameter ```<LAPTOP_IP>```

---

## 4. Part Two: Building and Describing IoT Things using Atlas Middleware

### Atlas Middleware Architecture
In Part Two, the services developed in Part One are packaged into an **Atlas Thing** using the **Atlas Thing Middleware** and **IoT Device Description Language (IoT-DDL)**.

Atlas acts as middleware that:
1. Parses the declarative XML IoT-DDL file.
2. Dynamically generates microservices (based on IoT-DDL file).
3. Broadcasts JSON multicast tweets announcing its idenitity and services that are available.
4. Listens on a dedicated **TCP unicast socket (port 6668)** to execute remote service calls.

---

### Step 1: IoT-DDL Device Description Language

The configuration file [`Atlas_IoTDDL.xml`] defines:
- **Thing Metadata**:
  - `Thing_ATID`: `RPi_1`
  - `Thing_SSID`: `VSS` (Virtual Smart Space)
  - `Network_Name`: Wi-Fi SSID
- **Entities & Microservices**:
  1. **Entity 1 (`Sensor` - HC-SR04)**:
     - `Read_Distance`: Measures ultrasonic distance and returns a `float` in cm.
  2. **Entity 2 (`TrafficLightPanel` - 3 Discrete LEDs)**:
     - `Boot_Diagnostics`: On-boot self-test sequence cycling Red $\rightarrow$ Yellow $\rightarrow$ Green LEDs.
     - `Set_Red_LED`: Actuates Red LED (input: `state`).
     - `Set_Yellow_LED`: Actuates Yellow LED(input: `state`).
     - `Set_Green_LED`: Actuates Green LED (input: `state`).
     - `Turn_Off_LEDs`: Resets all three LEDs to `LOW`.

---

### Step 2: Atlas Middleware Deployment on Raspberry Pi

1. Place `Atlas_IoTDDL.xml` inside the Atlas directory on your Raspberry Pi:
   ```bash
   cp Atlas_IoTDDL.xml ~/Desktop/Software/Atlas-IoT_Thing/
   ```
2. Start the Atlas middleware executable:
   ```bash
   cd ~/Desktop/Software/Atlas-IoT_Thing
   sudo ./Atlas
   ```
3. Atlas validates the DDL and then generates the microservices that are now accessible from the Edge

---

### Step 3: Demo IoT Application

The Python script (`demo_app.py`) is a possible implementation of a **"Demo IoT Application"** developed calling microservices via Atlas Middleware. It unicasts service call tweets over a TCP socket to port `6668`:


#### Demo Sequence Walkthrough
When executed, `demo_app.py`:
1. Invokes `Boot_Diagnostics()` to verify all LEDs.
2. Launches a continuous distance monitoring loop recreating the proximity warning logic (implemented in C++ in the ```PartOne```) via Atlas.

When we firstly tested the `demo_app.py` we noticed that the response on the Physical Layer (Breadboard) was affected by a high latency between the given impulse and the observable effect.

So we decided to delete the ```wait(3)``` line in ```~/Desktop/AtlasThingMiddleware_RPI-master/Architecture/Communication_Manager.cpp```.

In this way the `demo_app.py` could invoke microservices via Atlas and get instantly a response.

---

### How to Run Part Two

1. Once that Atlas is started, run the Demo IoT Application from the Edge Node:
   ```bash
   cd PartTwo
   python3 demo_app.py <RASPBERRY_PI_IP>
   ```

---

## 5. Distribution of Effort

The table below documents the distribution of effort across the group members:

| Group Member | Primary Responsibilities & Contributions | Effort % |
|---|---|---|
| **Filippo Del Duca** | Designed the circuit layout, implemented `UltrasonicSensor` in C++, configured `cpprestsdk` HTTP endpoints and the business logic of the main application in C++ (for Part one). Developed `server.py` rule parser and web dashboard. | **33%** |
| **Filippo Gallinella** | Implemented `SemaphoreActuator` in C++ Configured `cpprestsdk` HTTP endpoints, implemented canonical 4-tuple service vector reporting. Developed `server.py` rule parser and web dashboard | **33%** |
| **Daniele Maccagnan** | Installed and configured Atlas Middleware and built `Atlas_IoTDDL.xml` using IoT-DDL Builder; wrote `demo_app.py` for testing microservices call via Atlas | **33%** |
---

