# Lab 4 - Part One: Building Microservices for your Smart Space
**Course**: B8019 - Programming the Internet of Things (Fall 2026)  
**Instructor**: Prof. Sumi Helal, Junjie Li  

---

## 1. System Architecture

The Virtual Smart Space (VSS) implemented for Part One consists of two interacting layers:

1. **Physical Layer (Raspberry Pi — `RPi_1`)**:
   - C++14 implementation with `wiringPi`.
   - **Sensor**: Ultrasonic Distance Sensor (HC-SR04 / Freenove) for Time-of-Flight ranging.
   - **Actuators**: 3 Discrete LEDs configured as a Traffic Light / Proximity Warning Panel:
     - 🔴 **Red LED**: GPIO 21 (Pin 40)
     - 🟡 **Yellow LED**: GPIO 20 (Pin 38)
     - 🟢 **Green LED**: GPIO 16 (Pin 36)
   - **Microservice Server**: REST microserver on port `8080` using `cpprestsdk` (C++ REST SDK, same framework used in Lab 2) and `rest.hpp`. Registers its service vectors with the Edge device upon boot and executes remote invocations from the Mini-IDE.
2. **Edge Layer (Laptop)**:
   - Lightweight Python 3 HTTP server on port `5001` (Python standard library only).
   - Web Dashboard & Mini-IDE (HTML5/CSS3/JavaScript).
   - **Service Registry (Step 3)**: Discovers and stores the canonical 4-tuple service vectors reported by the Pi.
   - **Mini-IDE & Orchestrator (Steps 4 & 5)**: Parses Order-based and Condition-based rules and translates them into REST API calls.
   - **Results & Telemetry Display (Step 6)**: Live distance meter (cm), visual 3-LED panel showing active states, and real-time execution trace.

```
┌─────────────────────────────────────────────────────────────┐
│                 EDGE LAYER (Laptop)                         │
│  - Web Dashboard & Mini-IDE at http://localhost:5001        │
│  - Service Vector Registry                                  │
│  - Rule Parser & API Orchestration Engine                   │
└──────────────────────────┬──────────────────────────────────┘
                           │
             HTTP REST     │ (Local Network / Wi-Fi)
                           │
┌──────────────────────────▼──────────────────────────────────┐
│             PHYSICAL LAYER (Raspberry Pi - RPi_1)           │
│  - HTTP REST Microserver on port 8080                       │
│  - 6 Granular Microservices (Sensor & Actuators)            │
│  - HC-SR04 Sensor + 3 Discrete LEDs (Red, Yellow, Green)   │
└─────────────────────────────────────────────────────────────┘
```

---

## 2. Hardware Wiring (Physical Layer)

### Ultrasonic Sensor (HC-SR04)
| Sensor Pin | Description | Raspberry Pi Connection | Physical Pin |
|---|---|---|---|
| **VCC** | 5V Power Supply | 5V Power | Pin 2 or 4 |
| **Trig** | Trigger Signal | GPIO 5 (BCM) | Pin 29 |
| **Echo** | Echo Return Signal | GPIO 6 (BCM) | Pin 31 |
| **GND** | Ground | Ground | Pin 6 |

### 3 Discrete LEDs (Traffic Light Setup)
| LED | Function | Recommended Resistor | Raspberry Pi Connection | Physical Pin |
|---|---|---|---|---|
| 🔴 **Red LED** | Proximity / Danger | 220 Ω / 330 Ω | GPIO 21 (BCM) | Pin 40 |
| 🟡 **Yellow LED** | Warning / Caution | 220 Ω / 330 Ω | GPIO 20 (BCM) | Pin 38 |
| 🟢 **Green LED** | Clear / Safe | 220 Ω / 330 Ω | GPIO 16 (BCM) | Pin 36 |
| **Cathodes (-)** | Common Ground | Direct | GND | Pin 39 (or any GND) |

---

## 3. Service Vectors Specification (Step 3)

Every service offered by the Raspberry Pi is formally reported to the Edge using the canonical 4-tuple vector format:
$$\text{Vector} = (\text{RPi identifier}, \, \text{service name}, \, \text{No. of inputs}, \, \text{parameter names})$$

| Service Name | Type | Canonical Service Vector | Return Type | Description |
|---|---|---|---|---|
| `Read_Distance` | Sensor | `(RPi_1, Read_Distance, 0, none)` | `float (cm)` | Measures distance via ultrasonic pulse time-of-flight |
| `Set_LEDs` | Actuator | `(RPi_1, Set_LEDs, 3, red_yellow_green)` | `void` | Sets state for all 3 LEDs (1 = ON, 0 = OFF) |
| `Set_Red_LED` | Actuator | `(RPi_1, Set_Red_LED, 1, state)` | `void` | Controls Red LED individually (1 = ON, 0 = OFF) |
| `Set_Yellow_LED` | Actuator | `(RPi_1, Set_Yellow_LED, 1, state)` | `void` | Controls Yellow LED individually (1 = ON, 0 = OFF) |
| `Set_Green_LED` | Actuator | `(RPi_1, Set_Green_LED, 1, state)` | `void` | Controls Green LED individually (1 = ON, 0 = OFF) |
| `Turn_Off_LEDs` | Actuator | `(RPi_1, Turn_Off_LEDs, 0, none)` | `void` | Turns off all 3 LEDs |

---

## 4. Mini-IDE Grammar and Supported Relationships (Steps 4 & 5)

### Relationship 1: Order-Based (Sequential Execution)
> *Service B runs only after Service A runs successfully to completion.*

**Syntax**:
```text
RUN <RPi>.<ServiceA>(args) THEN <RPi>.<ServiceB>(args)
```
**Examples**:
```text
RUN RPi_1.Turn_Off_LEDs() THEN RPi_1.Read_Distance()
RUN RPi_1.Read_Distance() THEN RPi_1.Set_Green_LED(1)
```

### Relationship 2: Condition-Based (Reactive Execution)
> *Service B runs conditionally based on a specific outcome (return value) from Service A.*

**Syntax**:
```text
IF <RPi>.<SensorService>() <operator> <threshold> DO <RPi>.<ActuatorService>(args) [ELSE DO <RPi>.<ActuatorService>(args)]
```
Supported operators: `<`, `<=`, `>`, `>=`, `==`, `!=`.

**Examples**:
```text
// Proximity Stop & Go: Red if distance < 10 cm, Green otherwise
IF RPi_1.Read_Distance() < 10 DO RPi_1.Set_Red_LED(1) ELSE DO RPi_1.Set_Green_LED(1)

// 3-Stage Distance Warning:
IF RPi_1.Read_Distance() < 5 DO RPi_1.Set_LEDs(1, 0, 0) ELSE DO RPi_1.Set_LEDs(0, 0, 1)
```

---

## 5. How to Run the Demonstration

### Step A: Start the Edge Layer Server (Laptop)
In a terminal on your laptop:
```bash
cd PartOne/edge
python3 server.py
```
Note the displayed laptop IP (e.g., `192.168.1.45`) and open **`http://localhost:5001`** in your browser.

### Step B: Start the Physical Layer on the Raspberry Pi
On the Raspberry Pi:
```bash
cd PartOne/rpi
make
sudo ./sensor <LAPTOP_IP>
```
*(Example: `sudo ./sensor 192.168.1.45`)*.

- The RPi registers its 6 service vectors with the Edge server.
- The browser dashboard immediately updates the **Reported Service Vectors** table.
- Select a preset (e.g. *3-Stage Distance*) in the Mini-IDE and click **"Start Continuous Loop"**.
- Move an object in front of the ultrasonic sensor to see the distance change, the corresponding LED light up, and the full API trace logged in real-time.

---

## 6. Distribution of Effort (Team Contribution)

| Member Name | Tasks & Responsibilities | Effort Percentage |
|---|---|---|
| **Member 1** | Ultrasonic driver design, median filtering, GPIO pinout, hardware testing | 33% |
| **Member 2** | C++ REST microservice server via cpprestsdk, 3-LED multi-service registration, rest.hpp integration | 33% |
| **Member 3** | Edge Python orchestrator, Mini-IDE rule parser, HTML5/CSS/JS dashboard, documentation | 34% |
