# Lab 4 – Building Microservices for your Smart Space
**Course**: B8019 - Programming the Internet of Things (Fall 2026)  
**Institution**: University of Bologna (UniBo)  
**Instructors**: Prof. Sumi Helal, Junjie Li (`lijunjie@ufl.edu`)  
**Group Name**: FDFGROUP  
**Group Members & Effort Distribution**:
- **Daniele** (Physical Layer & Atlas Middleware): progettazione e cablaggio del circuito hardware (sensore HC-SR04, resistenze e 3 LED discreti in logica positiva), sviluppo dei driver e microservizi C++ su Raspberry Pi (`part1/rpi`), integrazione e compilazione di Atlas Thing Middleware con il descrittore IoT-DDL, sviluppo del ciclo di monitoraggio continuo in `demo_app.py`. (Effort: 50%)
- **Filippo** (Edge Layer & Web Dashboard): progettazione del server Edge in Python (`server.py`), interfaccia Web HTML5/CSS3/JavaScript con Mini-IDE grafico per la composizione di regole, gestione dell'engine di orchestrazione REST API, stesura del descrittore IoT-DDL XML per Atlas. (Effort: 50%)

---

## 1. Project Overview & Scenario (Part One - Step 1)

Il progetto implementa un **Virtual Smart Space (VSS)** multilivello per il monitoraggio e la sicurezza di prossimità (es. *Smart Parking Assistant* / *Collision Prevention System*). 

Il sistema si compone di:
1. **IoT Things (Raspberry Pi 4)**: ospita il sensore a ultrasuoni e il pannello attuatore luminoso a 3 LED, esponendo le funzionalità fisiche come microservizi indipendenti.
2. **Edge Layer (Laptop / Edge Node)**: interroga i dispositivi, memorizza il catalogo dei servizi (*Service Vectors*), fornisce una dashboard web e include un Mini-IDE per la composizione di applicazioni IoT basate sulle relazioni tra servizi.

---

## 2. Hardware Architecture & Pinout (Part One - Step 2)

Tutti i componenti fisici sono cablati direttamente sui pin GPIO (numerazione BCM) del Raspberry Pi.

```
                           +---------------------------+
                           |   Raspberry Pi 4 (RPi_1)  |
                           +---------------------------+
                             |     |     |     |     |
              GPIO 5 (Pin 29)+     |     |     |     +GPIO 21 (Pin 40) ---> [220 Ω] ---> LED Red
                             |     |     |     |
              GPIO 6 (Pin 31)+     |     |     +------+GPIO 20 (Pin 38) ---> [220 Ω] ---> LED Yellow
                             |     |     |     
                             |     |     +------------+GPIO 16 (Pin 36) ---> [220 Ω] ---> LED Green
                             |     |
                            [HC-SR04]                [All LED Cathodes connected to GND]
                            Trig  Echo
```

### HC-SR04 Ultrasonic Sensor
| Pin Sensore | Funzione | Pin Raspberry Pi (BCM) | Pin Fisico |
|---|---|---|---|
| **VCC** | Alimentazione 5V | **5V Power** | Pin 2 o 4 |
| **Trig** | Impulso di Trigger (10 µs) | **GPIO 5** | Pin 29 |
| **Echo** | Segnale di ritorno Time of Flight | **GPIO 6** *(con pull-down software attivo)* | Pin 31 |
| **GND** | Riferimento massa | **GND** | Pin 6 |

### 3 Discrete LEDs (Positive Logic, Common Cathode con Pull-Down da 220 Ω)
| LED | Funzione / Livello | Pin Raspberry Pi (BCM) | Pin Fisico | Logica |
|---|---|---|---|---|
| **Rosso (Red)** | Allarme Prossimità (< 5 cm) | **GPIO 21** | Pin 40 | `HIGH` = ON, `LOW` = OFF |
| **Giallo (Yellow)** | Attenzione (5 – 10 cm) | **GPIO 20** | Pin 38 | `HIGH` = ON, `LOW` = OFF |
| **Verde (Green)** | Spazio Libero (≥ 10 cm) | **GPIO 16** | Pin 36 | `HIGH` = ON, `LOW` = OFF |

---

## 3. Part One — Connecting Multiple Services to Build an IoT Application

### Step 2: Implementazione C/C++ dei Microservizi Fisici
Nel rispetto dei requisiti del lab (*"C/C++ coding – no Python allowed in this assignment"* per il Physical Layer), i microservizi sono implementati come funzioni C++ C++14 indipendenti prive di orchestrazione interna:
- `float service_read_distance()`: effettua la misura acustica e restituisce la distanza in centimetri.
- `void service_set_leds(int red, int yellow, int green)`: attua simultaneamente lo stato dei 3 LED.
- `void service_set_red_led(int state)`, `service_set_yellow_led(int state)`, `service_set_green_led(int state)`: attuatori singoli.
- `void service_turn_off_leds()`: resetta tutti i LED allo stato spento.

### Step 3: Service Reporting e Registrazione all'Edge
I servizi disponibili sull'RPi sono formalizzati secondo il vettore a 4 tuple:
$$\text{Vector} = (\text{RPi\_identifier}, \text{service\_name}, \text{num\_inputs}, \text{input\_parameter\_names})$$

All'avvio, l'RPi espone e annuncia:
1. `(RPi_1, Read_Distance, 0, none)` — *Sensor* $\rightarrow$ `float (cm)`
2. `(RPi_1, Set_LEDs, 3, red_yellow_green)` — *Actuator* $\rightarrow$ `void`
3. `(RPi_1, Set_Red_LED, 1, state)` — *Actuator* $\rightarrow$ `void`
4. `(RPi_1, Set_Yellow_LED, 1, state)` — *Actuator* $\rightarrow$ `void`
5. `(RPi_1, Set_Green_LED, 1, state)` — *Actuator* $\rightarrow$ `void`
6. `(RPi_1, Turn_Off_LEDs, 0, none)` — *Actuator* $\rightarrow$ `void`

- **Registrazione automatica**: invio di un pacchetto `POST http://<edge_ip>:5001/api/register`.
- **Discovery Endpoint**: `GET http://<rpi_ip>:8080/api/services` (JSON array).

### Step 4: Trivial Programming Environment (Mini-IDE)
Il Mini-IDE (disponibile sia come interfaccia web sull'Edge, sia come Trivial CLI IDE interattivo direttamente nel binario C++ `./sensor`) supporta le due relazioni richieste dalle specifiche:
1. **Order-based Relationship** (`RUN Service_A THEN Service_B`):  
   *Service B viene eseguito solo dopo che Service A si è concluso con successo.*  
   *Esempio*: `RUN RPi_1.Read_Distance() THEN RPi_1.Set_LEDs(0, 1, 0)`
2. **Condition-based Relationship** (`IF Service_A < soglia DO Service_B ELSE DO Service_C`):  
   *Service B viene eseguito condizionatamente all'esito numerico restituito da Service A.*  
   *Esempio*: `IF RPi_1.Read_Distance() < 10.0 DO RPi_1.Set_LEDs(1, 0, 0) ELSE DO RPi_1.Set_LEDs(0, 0, 1)`

### Step 5 & Step 6: Esecuzione e Visualizzazione dei Risultati
L'orchestrazione traduce le regole in chiamate REST API reali (`GET /api/services/Read_Distance`, `POST /api/services/Set_LEDs`), raccoglie le risposte e visualizza a schermo il feedback (distanza in cm, stato LED e log con timestamp).

---

## 4. Part Two — Describe and Build your IoT Thing (Atlas Middleware)

Nella seconda parte, l'RPi viene integrato con l'**Atlas Thing Architecture**:

### Step 1: Specifiche IoT-DDL (`Atlas_IoTDDL_Secondo.xml`)
Il descrittore XML formalizza l'identità del Thing e le sue entità interne:
- **Thing**: `RPi_1` in Smart Space `VSS`.
- **Entity 1 (`Sensor`)**: HC-SR04, con il microservizio `Read_Distance`.
- **Entity 2 (`TrafficLightPanel`)**: pannello LED, con i microservizi `Boot_Diagnostics`, `Set_Red_LED`, `Set_Yellow_LED`, `Set_Green_LED`, `Turn_Off_LEDs`.
- Il codice delle formule inserito nel DDL riutilizza la logica di basso livello `wiringPi` collaudata in Part One.

### Step 2: Deployment Middleware Atlas
- Il file XML viene posizionato in `ConfigurationFiles/Atlas_IoTDDL.xml`.
- Atlas genera dinamicamente il codice C++ dei bundle e compila le librerie condivise (`libRead_Distance.so`, `libBoot_Diagnostics.so`, ecc.) tramite **CppMicroServices**.
- Atlas annuncia i Tweet di identità in multicast UDP e si pone in ascolto TCP unicast su porta `6668`.

### Step 3: Demo IoT Application (`demo_app.py`)
Lo script Python implementa la "Demo IoT Application" richiesta:
1. Connessione TCP unicast a porta `6668` tramite tweet JSON:
   ```json
   {
     "Tweet Type": "Service call",
     "Thing ID": "RPi_1",
     "Space ID": "VSS",
     "Service Name": "Read_Distance",
     "Service Inputs": "()"
   }
   ```
2. Sequenza di collaudo modulare completa:
   - `Boot_Diagnostics()`: sequenza diagnostica visiva dei LED.
   - `Turn_Off_LEDs()`: spegnimento di sicurezza.
   - Test individuale di accensione/spegnimento per LED Rosso, Giallo e Verde.
   - `Read_Distance()`: acquisizione telemetria.
   - Logica reattiva *Condition-based*: se distanza < 15 cm attiva Allarme (Rosso), altrimenti Spazio Libero (Verde).
   - **Ciclo di monitoraggio continuo**: loop in tempo reale con aggiornamento istantaneo del terminale (`\r[TEST] Distance: XX.X cm`) e commutazione dinamica delle soglie luminose fino alla pressione di `Ctrl+C`.

---

## 5. Struttura dei File del Progetto

```text
lab4/
├── README.md                          # Questo documento riassuntivo
├── part1/                             # PART ONE - Multi-service & REST Layer
│   ├── rpi/                           # Codice Physical Layer su Raspberry Pi (C++14)
│   │   ├── Makefile                   # Script di compilazione con -lwiringPi -lpthread
│   │   ├── main.cpp                   # Hardware init, service vectors e CLI IDE
│   │   ├── ultrasonic.hpp / .cpp      # Driver Time of Flight HC-SR04
│   │   ├── rpi_server.hpp / .cpp      # REST HTTP Server (porta 8080) e Client
│   │   └── README.md                  # Documentazione dettagliata del modulo RPi
│   └── edge/                          # Codice Edge Layer (Laptop)
│       ├── server.py                  # Server HTTP REST, Registry & Orchestrator (porta 5001)
│       └── static/                    # Frontend Web Dashboard (HTML5, CSS3, app.js)
└── Part_Two/                          # PART TWO - Atlas Thing Middleware
    ├── Atlas_IoTDDL_Secondo.xml       # Descrittore IoT-DDL completo per Atlas Builder
    ├── demo_app.py                    # Demo IoT Application con monitoraggio continuo
    └── tutorialino_test.md            # Guida operativa ai comandi di test
```

---

## 6. Istruzioni di Avvio e Demo

### Esecuzione Part One (Microservizi REST & Web Dashboard)

1. **Avvio sul Raspberry Pi**:
   ```bash
   cd ~/Desktop/Unibo/Programming-the-IoT-2026-2027-course/lab4/part1/rpi
   make clean && make
   # Avvio del server REST con registrazione verso l'Edge:
   ./sensor <IP_LAPTOP_EDGE> 5001
   ```
   *Nota*: l'RPi avvierà il server REST su porta `8080` e contestualmente renderà disponibile il Trivial CLI IDE nel terminale.

2. **Avvio sul Laptop Edge**:
   ```bash
   cd lab4/part1/edge
   python3 server.py 5001
   ```
3. Aprire il browser su `http://localhost:5001`:
   - Vengono mostrati i vettori registrati dall'RPi.
   - È possibile digitare regole nell'editor del Mini-IDE (`RUN ... THEN ...` oppure `IF ... DO ... ELSE DO ...`) ed eseguirle con feedback grafico immediato.

---

### Esecuzione Part Two (Atlas Thing Middleware)

1. **Avvio del Middleware Atlas sul Raspberry Pi**:
   ```bash
   cd ~/Desktop/AtlasThingMiddleware_RPI-master
   ./Atlas
   ```
   Atlas carica i microservizi compilati e conferma:
   `Your Atlas thing is now ready to accept calls for the offered services ....`

2. **Avvio della Demo IoT Application**:
   Dal laptop (o da un secondo terminale sul Pi):
   ```bash
   cd lab4/Part_Two
   python3 demo_app.py <IP_DEL_RASPBERRY_PI>
   ```
   Lo script eseguirà l'intera suite di test diagnostici e poi entrerà nel ciclo di monitoraggio continuo in tempo reale. Per terminare il monitoraggio e spegnere i LED, premere `Ctrl+C`.

---

### Note di Configurazione e Risoluzione Problemi
- **Compilatore Atlas**: Atlas richiede la compilazione con `gcc-12` e `g++-12` per compatibilità con `CppMicroServices`.
- **Flag `-lpigpio` in Atlas**: Nel `Makefile` interno di Atlas (`Architecture/GeneratedServices/service/Makefile`, riga 13), è stato rimosso il flag `-lpigpio` poiché il codice dei servizi fa affidamento unicamente sulla libreria `wiringPi`, evitando conflitti di linking su sistemi Debian 13 (Trixie).
- **Sensore HC-SR04**: Il pin GPIO 6 (Echo) ha la resistenza di pull-up abilitata di default dal processore BCM del Pi; il driver imposta via software il pull-down (`pullUpDnControl(6, PUD_DOWN)`) garantendo letture stabili.
