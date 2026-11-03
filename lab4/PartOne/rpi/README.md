# Lab 4 - Part One: Microservizi IoT su Raspberry Pi

Questo modulo implementa la componente **Physical Layer & Microservices** per il Raspberry Pi, conformemente alle specifiche di **Lab 4 (Prof. Sumi Helal, TA Junjie Li)**.

---

## 1. Schema Hardware e Collegamenti GPIO (BCM)

### Sensore a Ultrasuoni HC-SR04
| Pin Sensore | Descrizione | Collegamento Raspberry Pi | Pin Fisico Pi |
|-------------|-------------|----------------------------|---------------|
| **VCC**     | Alimentazione 5V | **5V Power**             | Pin 2 o 4     |
| **Trig**    | Segnale di Trigger | **GPIO 5 (BCM)**         | Pin 29        |
| **Echo**    | Segnale di Ritorno | **GPIO 6 (BCM)**         | Pin 31        |
| **GND**     | Massa       | **Ground**                 | Pin 6, 9, 14, 20... |

*Nota sul pin Echo*: I GPIO 0-8 del Raspberry Pi presentano un resistore interno di pull-up attivo al boot. Il driver abilita via software `pullUpDnControl(6, PUD_DOWN)` per garantire letture affidabili.

### 3 LED Discreti (Logica Positiva, Catodo Comune con Pull-Down a 220 Ω)
| LED | Descrizione | Segnale GPIO (BCM) | Pin Fisico Pi | Resistore |
|-----|-------------|-------------------|---------------|-----------|
| **Rosso (Red)** | Indicatore Allarme / Ostacolo Vicino | **GPIO 21 (BCM)** | Pin 40 | 220 Ω verso GND |
| **Giallo (Yellow)** | Indicatore Attenzione / Distanza Media | **GPIO 20 (BCM)** | Pin 38 | 220 Ω verso GND |
| **Verde (Green)** | Indicatore Spazio Libero / Distanza Sicura | **GPIO 16 (BCM)** | Pin 36 | 220 Ω verso GND |

---

## 2. Step 3: Specifiche dei Service Vector

I microservizi implementati sul Raspberry Pi sono descritti formalmente tramite il formato a 4 tuple:
$$\text{Vector} = (\text{RPi\_identifier}, \text{service\_name}, \text{num\_inputs}, \text{input\_parameter\_names})$$

I vettori esportati dal nostro Raspberry Pi (`RPi_1`) verso il layer Edge sono:
1. `(RPi_1, Read_Distance, 0, none)` — **Sensore**: misura e restituisce la distanza in cm (output `float`).
2. `(RPi_1, Set_LEDs, 3, red_yellow_green)` — **Attuatore**: imposta lo stato dei 3 LED (parametri: `red`, `yellow`, `green` con valori 0 o 1).
3. `(RPi_1, Set_Red_LED, 1, state)` — **Attuatore**: controlla singolarmente il LED Rosso.
4. `(RPi_1, Set_Yellow_LED, 1, state)` — **Attuatore**: controlla singolarmente il LED Giallo.
5. `(RPi_1, Set_Green_LED, 1, state)` — **Attuatore**: controlla singolarmente il LED Verde.
6. `(RPi_1, Turn_Off_LEDs, 0, none)` — **Attuatore**: spegne tutti i LED contemporaneamente.

### Registrazione e REST Discovery:
- **Automatic Registration**: all'avvio, l'RPi invia un pacchetto HTTP POST all'indirizzo dell'Edge server (`POST http://<edge_ip>:5001/api/register`) contenente l'elenco dei vettori in JSON.
- **REST Discovery Endpoint**: il server REST locale risponde su `GET /api/services` con l'elenco completo dei vettori.

---

## 3. Step 4: Trivial Programming Environment (CLI Mini-IDE)

Come richiesto dallo **Step 4**, è stato integrato un ambiente di programmazione minimale basato su linea di comando (CLI IDE) scritto in C++ che permette di comporre ed eseguire applicazioni IoT basate sulle due relazioni fondamentali:

### 1) Relazione Sequenziale (Order-based)
> *"Service B may run only after service A runs successfully to completion."*
- **Sintassi**: `RUN Service_A THEN Service_B`
- **Esempio**: `RUN RPi_1.Read_Distance() THEN RPi_1.Set_LEDs(0, 1, 0)`
- **Comportamento**: invia una chiamata REST `GET` a `Read_Distance`. Solo dopo che la chiamata si conclude con successo (HTTP 200 OK), invia la chiamata REST `POST` a `Set_LEDs`.

### 2) Relazione Condizionale (Condition-based)
> *"Service B runs conditionally based on a specific outcome (return value) resulting from running Service A."*
- **Sintassi**: `IF Service_A < soglia DO Service_B ELSE DO Service_C`
- **Esempio**: `IF RPi_1.Read_Distance() < 10.0 DO RPi_1.Set_LEDs(1, 0, 0) ELSE DO RPi_1.Set_LEDs(0, 0, 1)`
- **Comportamento**: invia `GET /api/services/Read_Distance` via REST, valuta la condizione numerica sul valore di ritorno e invoca via REST il ramo `DO` (se vera) o `ELSE DO` (se falsa).

---

## 4. Compilazione ed Esecuzione su Raspberry Pi

### Compilazione tramite Makefile
```bash
cd lab4/PartOne/rpi
make clean && make
```

### Modalità di Esecuzione

1. **Modalità Predefinita (REST Server + Trivial CLI IDE interattivo)**:
   ```bash
   ./sensor
   # Oppure specificando l'IP dell'Edge laptop per la registrazione automatica:
   ./sensor 192.168.8.XXX 5001
   ```
   Questa modalità avvia il server REST microservizi in background sulla porta 8080 (in modo che anche la Web Dashboard Edge di Filippo possa inviare chiamate REST) e contestualmente apre il menu interattivo del Trivial IDE nel terminale.

2. **Modalità Server Headless (solo REST Server in foreground)**:
   ```bash
   ./sensor --server 192.168.8.XXX 5001
   ```

3. **Modalità Test Hardware Diretto**:
   ```bash
   ./sensor --test
   ```

---

## 5. Endpoints REST Esportati dal Raspberry Pi (Porta 8080)

| Metodo | Endpoint | Descrizione | Payload / Parametri |
|--------|----------|-------------|---------------------|
| `GET` | `/api/services` | Restituisce l'elenco dei service vectors (JSON) | Nessuno |
| `GET` | `/api/services/Read_Distance` | Misura e restituisce la distanza | Nessuno |
| `POST` | `/api/services/Set_LEDs` | Imposta lo stato dei 3 LED | `{"red": 0\|1, "yellow": 0\|1, "green": 0\|1}` |
| `POST` | `/api/services/Set_Red_LED` | Accende/spegne il LED Rosso | `{"state": 0\|1}` |
| `POST` | `/api/services/Set_Yellow_LED` | Accende/spegne il LED Giallo | `{"state": 0\|1}` |
| `POST` | `/api/services/Set_Green_LED` | Accende/spegne il LED Verde | `{"state": 0\|1}` |
| `POST` | `/api/services/Turn_Off_LEDs` | Spegne tutti i LED | Nessuno |
