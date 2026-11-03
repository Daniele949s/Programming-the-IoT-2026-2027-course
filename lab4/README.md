# Lab 4: Controllo Sensore a Ultrasuoni Freenove (HC-SR04) su Raspberry Pi

Questo progetto implementa un modulo C++ modulare, robusto e moderno per il controllo del **Freenove Ultrasonic Ranging Sensor** (modulo compatibile HC-SR04) collegato ai pin GPIO del Raspberry Pi.

---

## 1. Schema Elettrico e Collegamenti

### Pinout del Sensore (Configurazione Attuale)

| Pin Sensore | Descrizione | Collegamento Raspberry Pi | Pin Fisico Pi |
|-------------|-------------|----------------------------|---------------|
| **VCC**     | Alimentazione 5V | **5V Power**             | Pin 2 o 4     |
| **Trig**    | Segnale di Trigger (Input sensore) | **GPIO 5 (BCM)**   | Pin 29        |
| **Echo**    | Segnale di Ritorno (Output)        | **GPIO 6 (BCM)**   | Pin 31        |
| **GND**     | Massa       | **Ground**                 | Pin 6, 9, 14, 30, ecc. |

### Pinout del LED RGB

| Piedino LED RGB | Descrizione | Resistore consigliato | Collegamento Raspberry Pi | Pin Fisico Pi |
|-----------------|-------------|-----------------------|----------------------------|---------------|
| **R (Rosso)**   | Anodo/Catodo Rosso | 220 Ω / 330 Ω | **GPIO 17 (BCM)** | Pin 11 |
| **Pin Lungo**   | Catodo (GND) o Anodo (3.3V) | Diretto | **GND** (o **3.3V** se Anodo Comune) | Pin 6 o Pin 1 |
| **G (Verde)**   | Anodo/Catodo Verde | 220 Ω / 330 Ω | **GPIO 18 (BCM)** | Pin 12 |
| **B (Blu)**     | Anodo/Catodo Blu   | 220 Ω / 330 Ω | **GPIO 27 (BCM)** | Pin 13 |

> [!NOTE]
> **Comportamento Colori LED RGB**:
> - $< 10\,\text{cm}$: **Rosso** (`[ALLARME PROSSIMITÀ]`)
> - $10\text{--}30\,\text{cm}$: **Giallo** (`[VICINO]`, Rosso + Verde)
> - $\ge 30\,\text{cm}$: **Verde** (`[LIBERO]`)
> - Nessun ostacolo / timeout: **Spento**

> [!NOTE]
> **Collegamento Diretto Freenove**:
> Come indicato nella [guida ufficiale Freenove](https://docs.freenove.com/projects/fnk0017/en/latest/fnk0017/codes/tutorial/24_Ultrasonic_Ranging.html), i moduli sensore forniti nei kit Freenove sono progettati per essere collegati **direttamente** ai pin GPIO del Raspberry Pi (Trig su GPIO 5 e Echo su GPIO 6), senza richiedere partitori di tensione esterni.

---

## 2. Principio di Funzionamento

1. **Trigger**:
   - Il Raspberry Pi invia un impulso HIGH di $10\,\mu\text{s}$ sul pin `Trig`.
2. **Emissione Sonora**:
   - Il sensore trasmette un treno d'onda di 8 impulsi a ultrasuoni a **40 kHz**.
3. **Ritorno (Echo)**:
   - Non appena l'onda parte, il sensore alza il pin `Echo` a livello HIGH.
   - Quando l'onda incontra un ostacolo e rimbalza indietro fino al ricevitore, il pin `Echo` torna a livello LOW.
4. **Calcolo della Distanza (Time of Flight)**:
   - La durata dell'impulso HIGH ($\Delta t$) corrisponde al tempo totale di andata e ritorno dell'onda.
   - Sapendo che la velocità del suono nell'aria a $20^\circ\text{C}$ è di circa $v \approx 343\,\text{m/s} = 0.0343\,\text{cm}/\mu\text{s}$:
     $$\text{Distanza (cm)} = \frac{\Delta t (\mu\text{s}) \times 0.0343}{2} = \frac{\Delta t (\mu\text{s})}{58.3}$$
   - Il driver implementa anche la correzione della velocità del suono in funzione della temperatura:
     $$v(T) = 331.3 + 0.606 \times T \, (^\circ\text{C})$$

---

## 3. Struttura del Codice

- `ultrasonic.hpp`: Dichiarazione della classe `UltrasonicSensor`.
  - Configurazione pin GPIO BCM.
  - Funzione `get_distance_cm()` con salvaguardia **timeout** (evita loop infiniti se il cavo si scollega).
  - Funzione `get_filtered_distance_cm()` basata sulla **mediana** per eliminare spike e rumore.
  - Compensazione della temperatura.
- `ultrasonic.cpp`: Implementazione della logica di temporizzazione ad alta risoluzione (`std::chrono::steady_clock`) e interfaccia `wiringPi`.
- `main.cpp`: Applicazione dimostrativa con monitoraggio in tempo reale, barra visuale ASCII, allarme di prossimità e gestione di terminazione pulita (`Ctrl+C`).
- `CMakeLists.txt` e `Makefile`: Script di compilazione completi.

---

## 4. Compilazione ed Esecuzione

### Metodo 1: Tramite CMake (Consigliato per il corso)

```bash
cd lab4
mkdir build
cd build
cmake ..
make
sudo ./sensor
```

### Metodo 2: Tramite Makefile diretto

```bash
cd lab4
make
sudo ./sensor
```

*(Nota: a seconda della configurazione dei gruppi utente `gpio` su Raspberry Pi OS, l'esecuzione potrebbe richiedere `sudo` o meno).*
