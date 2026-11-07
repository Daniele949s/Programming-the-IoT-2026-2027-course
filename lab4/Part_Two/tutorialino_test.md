# Lab 4 - Part Two: Atlas Thing Middleware Integration (Modular Services)
**Course**: B8019 - Programming the Internet of Things (Fall 2026)  
**Instructor**: Prof. Sumi Helal, Junjie Li  

---

## 1. Overview
In Part Two, tutti i servizi modulari sviluppati nel livello fisico (sensore ultrasuoni HC-SR04 e 3 LED discreti, più autodiagnostica iniziale) sono esposti tramite **Atlas Thing Middleware** usando il descrittore IoT-DDL (`Atlas_IoTDDL_Secondo.xml`).

Atlas effettua il parsing del file DDL, genera dinamicamente i microservizi C++ con **CppMicroServices**, annuncia i propri Tweet in multicast UDP e rimane in ascolto su socket unicast TCP (porta `6668`).

---

## 2. Servizi Modulari Configurati nell'IoT-DDL

- **Thing ID**: `RPi_1`
- **Space ID**: `VSS`
- **Porta Unicast TCP**: `6668`
- **Lista dei Servizi**:
  1. `Boot_Diagnostics`: Sequenza di autodiagnostica iniziale all'accensione (test sequenziale dei LED).
  2. `Set_Red_LED`: Controlla singolarmente il LED Rosso su GPIO 21 (input `state`: 1 = ON, 0 = OFF).
  3. `Set_Yellow_LED`: Controlla singolarmente il LED Giallo su GPIO 20 (input `state`: 1 = ON, 0 = OFF).
  4. `Set_Green_LED`: Controlla singolarmente il LED Verde su GPIO 16 (input `state`: 1 = ON, 0 = OFF).
  5. `Turn_Off_LEDs`: Spegne tutti e 3 i LED contemporaneamente.
  6. `Read_Distance`: Ritorna la distanza misurata in cm dall'HC-SR04 (`float`).

---

## 3. Come Testare la Demo

### Passo 1: Avvia Atlas sul Raspberry Pi
Sul Raspberry Pi:
```bash
cd ~/Desktop/Software/Atlas-IoT_Thing
sudo ./Atlas
```
Atlas mostrerà il caricamento di tutti i microservizi e confermerà:
```text
Your Atlas thing is now ready to accept calls for the offered services ....
```

### Passo 2: Esegui la Demo IoT Application
Dal laptop (o su un altro terminale del Pi):
```bash
cd "/home/daniele949/Desktop/Scuola/2 anno magistrale/Programming the IoT/Progetto/lab4/Part_Two"
python3 demo_app.py <IP_DEL_RASPBERRY_PI>
```
*(In locale, ometti l'IP o scrivi `127.0.0.1`)*.

La sequenza eseguirà:
1. Autodiagnostica iniziale (`Boot_Diagnostics`).
2. Reset di tutti i LED (`Turn_Off_LEDs`).
3. Accensione e spegnimento individuale del LED Rosso (`Set_Red_LED`).
4. Accensione e spegnimento individuale del LED Giallo (`Set_Yellow_LED`).
5. Accensione e spegnimento individuale del LED Verde (`Set_Green_LED`).
6. Lettura della distanza dal sensore (`Read_Distance`).
7. Dimostrazione reattiva *Condition-based* (accensione LED verde o rosso a seconda della distanza letta).
8. Cleanup finale (`Turn_Off_LEDs`).
