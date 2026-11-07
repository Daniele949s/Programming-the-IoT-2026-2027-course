# Lab 3 – Extending Your Metronome Thing with MQTT 
**Group Topic Prefix:** `metronome/fdfgroup/`

---

## Project Overview
This project extends the Raspberry Pi IoT Metronome built in Lab 2 by replacing the RESTful interaction with an event-driven **MQTT (Publish/Subscribe)** communication model. 

The system consists of:
1. **Device Client (`device/`)**: A Python-based metronome running on the Raspberry Pi, connected to the Mosquitto broker.
2. **Remote Interface (`remote/`)**: A web dashboard (HTML+CSS+JS) connected to the Mosquitto broker via WebSockets.
3. **MQTT Broker**: Mosquitto running on the Raspberry Pi configured for both TCP (port 1883) and WebSockets (port 9001).

---

## Repository Structure
```text
.
├── README.md
├── device/                # Raspberry Pi Metronome client code
│   ├── main.py
│   ├── metronome.py
│   └── requirements.txt
└── remote/                # Remote Web Dashboard
    ├── index.html
    ├── style.css
    └── app.js
```

---

## 1. Installing Dependencies

### On the Raspberry Pi (Device)
Update the system and install Mosquitto broker, client tools, and Python libraries:
```bash
sudo apt update
sudo apt install -y mosquitto mosquitto-clients python3-pip python3-gpiozero python3-paho-mqtt
```
Alternatively, install Python dependencies via `pip`:
```bash
pip install -r device/requirements.txt
```

### On the Remote Machine / Laptop
No installation is required. The remote dashboard uses **MQTT.js** loaded directly via `unpkg.com` instruction and so any modern web browser (Google Chrome, Firefox, Safari, Edge) can run it.

---

## 2. Broker Setup (Mosquitto)

The Mosquitto broker runs on the Raspberry Pi and must accept both native TCP connections (port 1883) and WebSockets connections (port 9001).

### Configuration
Create or edit the configuration file `/etc/mosquitto/conf.d/lab3.conf`:
```bash
sudo nano /etc/mosquitto/conf.d/lab3.conf
```
Add the following configuration:
```ini
listener 1883 0.0.0.0
allow_anonymous true

listener 9001 0.0.0.0
protocol websockets
```

### Start & Enable Service
```bash
sudo systemctl enable mosquitto
sudo systemctl restart mosquitto
sudo systemctl status mosquitto
```

---

## 3. MQTT Topic Hierarchy & Message Formats

All topics use the base prefix: **`metronome/fdfgroup/`**

### Topics Overview

| Topic | Direction | QoS | Retained | Payload Example | Description |
| :--- | :---: | :---: | :---: | :--- | :--- |
| **`status`** | Device $\rightarrow$ All | 1 | **Yes** | `{"status": "online"}` / `{"status": "offline"}` | Device availability (includes LWT) |
| **`state/bpm`** | Device $\rightarrow$ All | 1 | **Yes** | `{"bpm": 120}` | Current BPM setting |
| **`state/mode`** | Device $\rightarrow$ All | 1 | **Yes** | `{"mode": "play"}` / `{"mode": "learn"}` | Current operating mode |
| **`state/min`** | Device $\rightarrow$ All | 1 | **Yes** | `{"min": 60}` | Minimum BPM recorded |
| **`state/max`** | Device $\rightarrow$ All | 1 | **Yes** | `{"max": 180}` | Maximum BPM recorded |
| **`event/beat`** | Device $\rightarrow$ All | 0 | **No** | `{"timestamp": 1729000.0, "bpm": 120}` | Publish a message for each blink emitted on the green LED |
| **`cmd/set_bpm`** | Remote $\rightarrow$ Device | 1 | No | `{"bpm": 140}` | Remote command to set BPM |
| **`cmd/set_mode`** | Remote $\rightarrow$ Device | 1 | No | `{"mode": "play"}` / `{"mode": "learn"}` | Remote command to switch mode |
| **`cmd/reset_min`**| Remote $\rightarrow$ Device | 1 | No | `{"reset": true}` | Reset minimum BPM value to 0 |
| **`cmd/reset_max`**| Remote $\rightarrow$ Device | 1 | No | `{"reset": true}` | Reset maximum BPM value to 0 |
| **`cmd/tap`** | Remote $\rightarrow$ Device | 1 | No | `{"tap": true}` | Remote tap emulation in learn mode |

the topic **`metronome/fdfgroup/event/beat`** is not signed as Retained because it is vaniscient and temporary information, that is not considered worth to be retained. 
QoS for that topic is 0 (May Be), in this way is possible to introduce less overhead, if a message will be lost is not a real problem.

---

## 4. How to Run the Device Client

Open a terminal on the Raspberry Pi:
   ```bash
   cd device
   python3 main.py
   ```

To stop the device client gracefully, press `Ctrl+C`.

---

## 5. How to Run the Remote Web Dashboard

The remote interface is located in the `remote/` directory.

### Step 1: Verify the Broker IP Address
Ensure line 1 of `remote/app.js` points to your Raspberry Pi IP address:
```javascript
let brokerUrl = "ws://<RASPBERRY_PI_IP>:9001";
```

### Step 2: Launch the Dashboard


On the Raspberry Pi, navigate to the `remote/` folder and run Python's built-in HTTP server:
```bash
cd remote
python3 -m http.server 8000
```
On your laptop's browser, open:
```text
http://<RASPBERRY_PI_IP>:8000
```


### Dashboard Features:
- **Connection Badge:** Shows `Online` (green) or `Offline` (red) based on real-time LWT state.
- **Current BPM & Mode Display:** Updates automatically via retained messages upon page load.
- **Beat Pulse Indicator:** A circular virtual LED that flashes green in sync with the physical green LED on the Pi (`event/beat`).
- **Remote Controls:**
  - Input field & **Set BPM** button.
  - **Switch Mode** button (toggles Play / Learn).
  - **Tap** button (simulates remote tap during Learn mode).
  - **Set Min / Set Max** buttons (sets current BPM to min/max).
  - **Reset** buttons for Min and Max values.

---