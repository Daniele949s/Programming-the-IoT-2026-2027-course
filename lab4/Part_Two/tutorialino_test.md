# Lab 4 - Part Two: Atlas Thing Middleware Integration
**Course**: B8019 - Programming the Internet of Things (Fall 2026)  
**Instructor**: Prof. Sumi Helal, Junjie Li  

---

## 1. Overview
In Part Two, the services developed for the physical layer (HC-SR04 ultrasonic sensor and 3-LED panel) are integrated with the **Atlas Thing Middleware** using an IoT-DDL description file (`Atlas_IoTDDL_primo.xml`).

Atlas parses the DDL, generates microservices dynamically with **CppMicroServices**, announces identity and service tweets to the VSS via multicast UDP, and exposes a TCP unicast socket on port `6668` for service invocations.

---

## 2. Configured Smart Thing & Services

- **Thing ID**: `RPi_1`
- **Space ID**: `VSS`
- **Communication Protocol**: Sockets (TCP port `6668`)
- **Entities & Services**:
  1. **Entity `Sensor` (`HC-SR04`)**:
     - `Read_Distance`: Measures distance via ultrasonic pulse time-of-flight (returns `int`/`float`).
  2. **Entity `TrafficLightPanel` (`LED_Panel`)**:
     - `Set_LEDs`: Inputs `(red, yellow, green)` - controls all 3 LEDs.
     - `Turn_Off_LEDs`: Inputs `()` - turns off all LEDs.

---

## 3. How to Test the Demo

### Step 1: Start Atlas on the Raspberry Pi
On the Raspberry Pi:
```bash
cd Atlas-IoT_Thing
sudo ./Atlas
```
Atlas will initialize, announce the tweets to the network, and print:
```
Your Atlas thing is now ready to accept calls for the offered services ....
```

### Step 2: Run the Demo IoT Application
From your laptop (or on the Pi itself):
```bash
python3 demo_app.py <RASPBERRY_PI_IP>
```
*(If running locally on the Pi, you can simply run `python3 demo_app.py 127.0.0.1`)*.

The script executes the following test sequence:
1. Resets the LEDs (`Turn_Off_LEDs`).
2. Cycles through Green, Yellow, and Red states (`Set_LEDs`).
3. Queries the ultrasonic sensor (`Read_Distance`).
4. Performs a final cleanup (`Turn_Off_LEDs`).
