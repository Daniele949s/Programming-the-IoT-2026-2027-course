# Documentazione Completa del Codice — Atlas IoT Application IDE (`dukproject`)

Questa guida spiega **blocco per blocco** e **metodo per metodo** l'intero funzionamento dei tre file principali dell'IDE dopo la pulizia e il riordino del codice:
- Backend Edge Python: [server.py](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py)
- Interfaccia Web HTML: [index.html](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/index.html)
- Logica Frontend & Blockly JS: [app.js](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js)

---

## Architettura Generale

```mermaid
flowchart LR
    RPi["Atlas Thing (Raspberry Pi)"] -->|"UDP Multicast 232.1.1.1:1235\n(Identity, Service, Relationship)"| Listener["start_multicast_listener\n(server.py)"]
    Listener --> State["Stato in Memoria\n(THINGS, SERVICES, RELATIONSHIPS, DEVICE_STATUS)"]
    HB["start_heartbeat_monitor\n(TTL adattivo)"] --> State
    Browser["Dashboard Web\n(index.html + app.js + Blockly)"] <-->|"REST API /api/* (HTTP 5001)"| HTTP["EdgeHandler\n(server.py)"]
    HTTP --> State
    HTTP --> Sandbox["Sandbox AST + ThingProxy\n(_run_sandboxed_code)"]
    Sandbox -->|"TCP Unicast porta 6668\n(Service call JSON)"| RPi
```

---

## Parte 1 — Backend Python: [server.py](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py)

Il file è organizzato in **9 sezioni logiche** dall'alto verso il basso.

### Sezione 1 — Configurazione e Costanti ([righe 16–45](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L16-L45))
- `PORT` (default `5001`, sovrascrivibile da riga di comando es. `python server.py 8080`), `ATLAS_PORT = 6668` (porta TCP unicast di Atlas), `MULTICAST_GROUP = "232.1.1.1"` e `MULTICAST_PORT = 1235` (gruppo UDP dei tweet Atlas).
- `BASE_DIR`, `APPS_DIR` (`./apps`, creata automaticamente se manca), `STATIC_DIR` (`./static`).
- Soglie di heartbeat/TTL: `HEARTBEAT_INTERVAL = 3.0`, eventuali override da variabili d'ambiente (`ENV_THING_OFFLINE_SEC`, `ENV_THING_TTL`, `ENV_SERVICE_TTL`) e fallback iniziali (`DEFAULT_THING_OFFLINE_SEC = 25.0`, `DEFAULT_THING_TTL = 45.0`, `DEFAULT_SERVICE_TTL = 50.0`) usati solo prima che venga misurato il primo ciclo reale di Atlas.
- `_TYPE_ALIASES`: tabella di normalizzazione dei tipi DDL (`integer` → `int`, `double` → `float`, `boolean` → `bool`, `str`/`char` → `string`).

### Sezione 2 — Stato Runtime Globale & Lock ([righe 47–60](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L47-L60))
- `DISCOVERED_THINGS`: dizionario `thing_id -> info` (IP, porta, Space ID, lista entità, stato `online`/`offline`, `last_seen`, `observed_cycle_sec`, set dei servizi/relazioni visti nel ciclo corrente).
- `REGISTERED_SERVICES`: lista dei servizi scoperti (1 voce per coppia `thing` + `name`).
- `DISCOVERED_RELATIONSHIPS`: lista delle relazioni normalizzate scoperte dai tweet `Relationship`.
- `DEVICE_STATUS`: dizionario `"Thing.Entity" -> stato` aggregato per **device fisico** (usato da *Device & Status*).
- `ACTIVE_APPS`: dizionario `filename -> stato` delle app avviate tramite *Activate* (mostrate nello *Status Panel*).
- `EDITOR_RUN`: stato dell'esecuzione live lanciata dal bottone *Run* nell'Editor (`thread`, `stop_event`, `status`, `logs`).
- `STATE_LOCK` (`RLock`): protegge tutti gli accessi concorrenti alle strutture globali tra thread HTTP, thread Multicast e thread Heartbeat.
- `EXEC_LOCK` (`Lock`): serializza le operazioni di cleanup hardware degli attuatori allo STOP.

### Sezione 3 — Utility di Rete ([righe 62–105](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L62-L105))
- **`get_all_local_ips()`** ([riga 65](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L65)): raccoglie tutti gli IPv4 locali non-loopback tramite `socket.getaddrinfo` (funziona nativamente su Windows) più fallback `ifconfig` (Linux/macOS/WSL). Serve al listener multicast per iscriversi su tutte le interfacce di rete disponibili.
- **`get_local_ip()`** ([riga 86](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L86)): determina l'IP locale dell'Edge sulla LAN verso i Thing scoperti (o verso un IP di rete) aprendo una socket UDP senza inviare pacchetti.

### Sezione 4 — Metadati DDL & Stato Device ([righe 107–349](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L107-L349))
- **`sanitize_py_ident(raw)`** ([riga 110](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L110)): converte un nome qualsiasi (es. `RPi-1`) in un identificatore Python valido (`RPi_1`).
- **`_parse_keywords(raw_kw)`** ([riga 116](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L116)): estrae coppie strutturate `chiave=valore` dal campo `<Keywords>` dei tweet Atlas (`unit`, `channel`, `role`, `label`, `options=0|1` oppure `options=LABEL:VAL|...`), senza alcuna euristica sui nomi.
- **`_is_truthy(val)`** ([riga 139](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L139)): valuta se il valore di un canale binario rappresenta acceso (`True`, `> 0`) o spento (`0`, `False`, `"off"`, `""`, ecc.).
- **`_is_binary_channel(val, cmeta)`** ([riga 154](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L154)): determina esclusivamente dai metadati DDL se un canale è binario (assenza di `unit` e presenza di `options` con soli valori `0`/`1`/`true`/`false`, oppure tipo `bool`).
- **`_format_actuator_state(dev)`** ([riga 166](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L166)): sintetizza i canali di un attuatore nella stringa riepilogativa della card (es. `Channels: Red + Green` oppure `OFF` per canali binari; `Speed: 80 rpm` per canali numerici con/senza unità).
- **`_reset_device_channels_locked(dev, fallback_value)`** ([riga 193](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L193)): azzera a `0` tutti i canali binari e rimuove i non-binari, poi riformatta la card. Usata sia quando si invoca un servizio `role=reset` sia nello STOP/cleanup.
- **`_resolve_entity_name(thing_id, entity_id)`** ([riga 208](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L208)): traduce l'ID tecnico dell'entità (es. `TrafficLightPanel`) nel nome leggibile (es. `LED_Panel`) ricevuto via `Identity_Entity`.
- **`_ensure_device_entry(thing_id, entity_id, svc_meta)`** ([riga 216](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L216)): crea o aggiorna la card del device fisico `Thing.Entity` in `DEVICE_STATUS` e pre-registra automaticamente i canali binari dichiarati nel DDL (`channel=...`, `options=0|1`, `bool`).
- **`_update_device_after_call(...)`** ([riga 275](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L275)): aggiorna `DEVICE_STATUS` dopo ogni chiamata riuscita ad Atlas:
  - se è un **sensore**, aggiorna la lettura (`readings[label]`, `value`, `unit`);
  - se è un servizio con `role=reset`, resetta i canali del device;
  - se è un **attuatore con 1 o N input**, aggiorna i rispettivi canali (`channels`) e ricalcola il riepilogo.
- **`get_telemetry_snapshot()`** ([riga 334](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L334)): restituisce una copia profonda thread-safe di `DEVICE_STATUS` ordinata per Thing e nome.

### Sezione 5 — Chiamata TCP ad Atlas Middleware ([righe 351–456](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L351-L456))
- **`call_atlas(service_name, inputs, thing_id)`** ([riga 354](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L354)):
  1. Verifica che il Thing esista, sia `online`, abbia un IP valido e che il servizio sia effettivamente registrato.
  2. Costruisce il JSON `"Tweet Type": "Service call"` con `Service Inputs` nel formato `(arg1,arg2,...)`.
  3. Apre una socket TCP verso `(target_ip, target_port)` con timeout `3.0s`, invia il JSON e riceve la risposta.
  4. Parsa il valore di ritorno (`Service Result` / `value` / `Result`), converte eventuali numeri stringa in `int`/`float` e gestisce eventuali `Status: Unsuccessful`.
  5. Aggiorna `DEVICE_STATUS` tramite `_update_device_after_call(...)`. In caso di errore di rete, marca il Thing `offline` e restituisce `{"error": ...}`.

### Sezione 6 — Sandbox Interrompibile & Esecuzione Live ([righe 458–655](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L458-L655))
- **`_AppStopped`** ([riga 461](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L461)): eccezione interna usata per uscire immediatamente da qualunque punto del codice quando l'utente preme *Stop*.
- **`_SafeTime`** ([riga 465](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L465)): sostituisce `time.sleep(s)` con `stop_event.wait(s)` così una pausa lunga si interrompe istantaneamente allo *Stop*.
- **`_LoopStopTransformer`** ([riga 479](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L479)): `ast.NodeTransformer` che modifica l'albero sintattico di tutti i `while` (`visit_While`) e `for` (`visit_For`) iniettando `not is_stopped()` e `if is_stopped(): break`, rendendo interrompibile anche un ciclo infinito (`while True`).
- **`compile_interruptible(code)`** ([riga 500](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L500)): fa `ast.parse` → applica `_LoopStopTransformer` → `compile`.
- **`_append_log(logs, msg)`** ([riga 507](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L507)): aggiunge una riga ai log mantenendo al massimo le ultime 200 righe.
- **`ThingProxy`** ([riga 513](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L513)): classe proxy dinamica. Grazie a `__getattr__(service_name)`, qualsiasi chiamata nel codice Blockly (es. `RPi_1.Set_Leds(1, 0, 0)`) viene intercettata, controlla `stop_event`, registra il log, invoca `call_atlas(...)` e restituisce il valore (oppure `None` in caso di errore).
- **`_run_sandboxed_code(code, stop_event, logs)`** ([riga 548](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L548)): prepara l'ambiente sandbox `env` con i `ThingProxy` di tutti i Thing online, `time`/`sleep` sicuri, `is_stopped` e una whitelist ristretta di `__builtins__` (`range`, `int`, `float`, `print`, ecc.), poi esegue `exec(compiled, env)`.
- **`cleanup_discovered_actuators()`** ([riga 581](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L581)): cerca tutti i servizi marcati `role=reset` nel DDL (es. `Turn_Off_LEDs`) per le entità attive, li invoca via `call_atlas` e azzera lo stato grafico in `DEVICE_STATUS`.
- **`stop_editor_execution()`** ([riga 606](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L606)): imposta `stop_event`, attende il termine del thread dell'Editor (`join`), esegue `cleanup_discovered_actuators()` e restituisce stato + telemetria + log.
- **`execute_app_code(code)`** ([riga 626](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L626)): ferma eventuali esecuzioni precedenti dell'Editor, avvia `_worker()` in un thread daemon, attende brevemente (`0.35s`) per completare subito gli script veloci oppure restituisce `status: "running"` (che il frontend seguirà tramite polling).

### Sezione 7 — App Manager ([righe 657–806](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L657-L806))
- **`sanitize_iot_filename(filename)`** ([riga 660](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L660)): forza l'estensione `.iot` e rimuove caratteri non sicuri (previene path traversal).
- **`get_saved_apps()`** ([riga 668](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L668)): scansiona `APPS_DIR`, legge i metadati di tutti i file `.iot` e li restituisce ordinati per nome.
- **`save_app_file(data)`** ([riga 691](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L691)): salva su disco un JSON `.iot` contenente `name`, `filename`, `updated_at`, `blockly_state` (stato serializzato dei blocchi) e `code` (codice Python generato).
- **`activate_app(filename)`** ([riga 710](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L710)): carica il `.iot` dal disco, avvia `run_thread()` in background con `_run_sandboxed_code` e traccia lo stato (`active` → `completed` se termina spontaneamente, oppure `stopped`).
- **`stop_app(filename)`** ([riga 761](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L761)): interrompe un'app `active` nello Status Panel tramite `stop_event`, attende il thread ed esegue `cleanup_discovered_actuators()`. Se è già `completed`, segnala che non è arrestabile (come richiesto dal PDF).
- **`delete_app(filename)`** ([riga 782](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L782)): ferma l'app se attiva, la rimuove da `ACTIVE_APPS` e cancella il file `.iot` dal disco.
- **`get_app_statuses()`** ([riga 795](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L795)): restituisce la lista di tutte le app attivate per popolare lo *Status Panel*.

### Sezione 8 — Discovery, Multicast & Heartbeat Adattivo ([righe 808–1310](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L808-L1310))
- **`_parse_typed_pairs(segment)`** ([riga 811](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L811)): spezza i segmenti di firma API Atlas su `,` e `|` (es. `"red",int,NULL|"green",int,NULL`), scarta `NULL` ed estrae le coppie `(nome_parametro, tipo)`.
- **`_parse_service_signature(tweet, kw_meta)`** ([riga 832](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L832)): parsa il campo `API` (`Nome:[input]:(output)`), ricava numero/nomi/tipi degli ingressi, tipo di ritorno, etichetta di output e classifica il servizio come `Sensor` (`Type` = `Report`/`Sensor` o ritorno non `void`) oppure `Actuator`.
- **`_prune_orphan_devices(thing_id)`** ([riga 884](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L884)): rimuove da `DEVICE_STATUS` le entità rimaste senza alcun servizio attivo.
- **`_remove_thing_locked(thing_id)`** ([riga 894](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L894)): rimuove completamente un Thing scaduto o disconnesso insieme a tutti i suoi servizi, relazioni (anche se referenziate come `fs_thing`/`ss_thing`) e card device.
- **`_upsert_service_locked(...)`** ([riga 906](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L906)): inserisce o aggiorna un servizio in `REGISTERED_SERVICES` azzerandone `missed_cycles` e aggiornando `DEVICE_STATUS`.
- **`_register_service_dict_locked(thing_id, s, now)`** ([riga 942](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L942)): helper condiviso che registra un servizio in formato dizionario (usato sia dai tweet `Heartbeat` sia da `POST /api/register`).
- **`_prune_missed_in_cycle_locked(items, thing_id, seen_names, label)`** ([riga 964](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L964)): a fine ciclo incrementa `missed_cycles` per i servizi o le relazioni non annunciati e li elimina al raggiungimento di `2` cicli mancati consecutivi.
- **`process_tweet(tweet, source_ip)`** ([riga 981](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L981)): cuore del discovery. Gestisce tutti i tipi di tweet:
  - `Bye`/`Unregister`/`Offline` → rimozione immediata del Thing.
  - `Identity_Entity` → registra nome/ID dell'entità e aggiorna la label della card device.
  - `Identity_Language` → aggiorna la porta TCP del Thing (ignorando eventuali `"0.0.0.0"` e mantenendo `source_ip`).
  - `Identity_Thing` → segna l'inizio di un nuovo ciclo di annuncio, aggiorna la media mobile `observed_cycle_sec` e avvia il pruning dei servizi e delle relazioni mancanti per 2 cicli.
  - `Service` → estrae firma e metadati e chiama `_upsert_service_locked`.
  - `Relationship` → normalizza `FS name`, `SS name`, `FS tID`/`SS tID`, `kind` (`condition` vs `order`) e fa upsert senza duplicati in `DISCOVERED_RELATIONSHIPS`.
- **`_get_thing_ttls(info)`** ([riga 1127](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1127)): calcola dinamicamente per ogni Thing le 3 soglie di scadenza in base al ciclo osservato (`offline = 1.6x`, `remove = 2.8x`, `service_ttl = 3.0x`).
- **`start_heartbeat_monitor()`** ([riga 1142](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1142)): thread daemon che ogni `HEARTBEAT_INTERVAL` secondi controlla Thing, servizi e relazioni: marca `offline` dopo `offline_sec`, rimuove il Thing dopo `remove_sec` e pulisce servizi/relazioni scaduti.
- **`parse_atlas_json(raw)`** ([riga 1183](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1183)): decodifica il JSON dei tweet Atlas ripulendo automaticamente eventuali virgolette non-escaped dentro `:[...]:(...)` prodotte dal C++ di Atlas.
- **`start_multicast_listener()`** ([riga 1193](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1193)): thread daemon UDP che si iscrive al gruppo multicast `232.1.1.1:1235` su tutte le interfacce IPv4 locali e passa ogni pacchetto a `parse_atlas_json` → `process_tweet`.
- **`get_things_snapshot()`** ([riga 1233](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1233)), **`get_services_snapshot()`** ([riga 1253](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1253)), **`get_relationships_snapshot()`** ([riga 1282](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1282)): costruiscono in modo thread-safe gli snapshot JSON per le API REST; in particolare `get_relationships_snapshot()` calcola live `fs_available`, `ss_available` e `ready` incrociando `DISCOVERED_THINGS` e `REGISTERED_SERVICES`.

### Sezione 9 — HTTP Server & API REST ([righe 1312–1441](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1312-L1441))
- **`EdgeHandler`** ([riga 1315](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1315)): sottoclasse di `SimpleHTTPRequestHandler` che serve i file in `STATIC_DIR` e gestisce le API JSON:
  - `end_headers()` ([riga 1321](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1321)): aggiunge header CORS e `Cache-Control: no-cache, no-store, must-revalidate`.
  - `do_OPTIONS()` ([riga 1328](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1328)) e `_send_json()` ([riga 1332](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1332)): supporto preflight CORS e serializzazione JSON.
  - `do_GET()` ([riga 1338](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1338)): espone `/api/services`, `/api/things`, `/api/relationships`, `/api/telemetry`, `/api/meta`, `/api/apps`, `/api/apps/load?file=...`, `/api/apps/status`, `/api/execute/status`, più fallback ai file statici (`index.html`, `app.js`, `style.css`).
  - `do_POST()` ([riga 1383](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1383)): espone `/api/register`, `/api/execute`, `/api/execute/stop`, `/api/apps/save`, `/api/apps/upload`, `/api/apps/activate`, `/api/apps/stop`, `/api/apps/delete`.
- **`open_dashboard()`** ([riga 1416](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1416)) e **`if __name__ == "__main__":`** ([riga 1423](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/server.py#L1423)): avviano i due thread in background (multicast + heartbeat), istanziano `ThreadingHTTPServer`, aprono automaticamente il browser dopo `1s` (se `ATLAS_NO_BROWSER != 1`) e mettono il server in ascolto.

---

## Parte 2 — Struttura HTML: [index.html](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/index.html)

L'HTML è una Single-Page Application leggera suddivisa in 6 blocchi strutturali:

1. **`<head>` ([righe 3–8](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/index.html#L3-L8))**: metadati UTF-8/viewport e collegamento a `style.css?v=4`.
2. **Intestazione & Barra Meta ([righe 10–16](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/index.html#L10-L16))**: titolo e tre badge aggiornati live da `fetchMeta()` (`#meta-space`, `#meta-edge`, `#meta-things`).
3. **Navigazione a 4 Tab ([righe 18–24](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/index.html#L18-L24))**: pulsanti `.tab-btn` con attributo `data-tab` per commutare tra `Things`, `Services`, `Relationships` e `Apps` (attiva di default).
4. **Contenuto delle 3 Tab di Discovery ([righe 26–88](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/index.html#L26-L88))**:
   - `#tab-things`: pulsante `#btn-scan-things` e tabella `#things-table` (corpo `#things-body`).
   - `#tab-services`: pulsante `#btn-scan-services` e tabella `#services-table` (corpo `#services-body`).
   - `#tab-relationships`: contenitore `#relationships-container` popolato con le card grafiche delle relazioni.
5. **Tab `Apps` ([righe 90–185](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/index.html#L90-L185))**, composta da 4 sezioni:
   - **Vista 4A — App Manager (`#apps-manager-view`)**: pulsanti *Start New App* (`#btn-start-new-app`), *Upload App (.iot)* (`#btn-trigger-upload` + input file nascosto `#app-file-input`), badge `#working-dir-display` e tabella `#saved-apps-table` (`#saved-apps-body`).
   - **Vista 4B — App Editor (`#apps-editor-view`, nascosta finché non si apre/crea un'app)**: header con *Back to Apps List*, nome/file corrente (`#current-app-name`, `#current-app-file`), barra azioni (`#btn-save-app`, `#btn-finalize-app`, `#btn-run`, `#btn-stop`, `#btn-clear`), area Blockly `#blocklyDiv` e anteprima Python `#code-preview`.
   - **Device & Status + Log ([righe 152–161](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/index.html#L152-L161))**: griglia `#telemetry-display` (card uniformi per ogni device fisico) e console `#log-output`.
   - **App Status Panel fisso in basso ([righe 163–183](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/index.html#L163-L183))**: tabella `#status-panel-table` (`#status-panel-body`) con tutte le app attivate, ora di avvio, stato (`active`/`completed`/`stopped`) e pulsante `STOP`.
6. **Script ([righe 188–191](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/index.html#L188-L191))**: carica Blockly core + generatore Python da CDN `unpkg` e poi `app.js?v=4`.

---

## Parte 3 — Frontend JavaScript: [app.js](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js)

Il file è strutturato in **8 sezioni logiche**, senza duplicazioni.

### Sezione 1 — Stato Globale & Costanti ([righe 1–40](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L1-L40))
- `workspace`: istanza del workspace Blockly.
- `editorPollTimer`: ID dell'intervallo attivo mentre l'Editor esegue uno script in background.
- `lastBlocksSig`: firma serializzata di servizi e relazioni usata per evitare di ricostruire inutilmente il toolbox Blockly quando non ci sono cambiamenti.
- `discoveredServices` e `discoveredRelationships`: cache locale degli ultimi dati ricevuti dal backend.
- `currentApp`: `{ filename, name }` dell'app attualmente aperta nell'Editor.
- `STATIC_TOOLBOX_CATEGORIES`: definizione unica delle categorie fisse di Blockly (`Logic`, `Loops`, `Math`), condivisa tra `initBlockly()` e `updateToolbox()`.

### Sezione 2 — Utility Condivise ([righe 42–92](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L42-L92))
- **`getPyGenerator()`** ([riga 45](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L45)): recupera il generatore Python compatibile con diverse versioni di Blockly (`window.python.pythonGenerator` o `window.Blockly.Python`).
- **`postJson(url, body)`** ([riga 51](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L51)): wrapper compatto per tutte le chiamate `POST` JSON verso `server.py`.
- **`escapeHtml(str)`** ([riga 59](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L59)): sanifica il testo prima dell'inserimento in `innerHTML` per prevenire XSS.
- **`sanitizePyIdent(raw)`** ([riga 69](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L69)): omologo JS di `sanitize_py_ident` in Python.
- **`getServiceBlockType(s)`** ([riga 75](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L75)) e **`getRelationshipBlockType(r)`** ([riga 79](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L79)): generano gli ID univoci dei blocchi Blockly (`atlas_<thing>_<service>` e `atlas_rel_<thing>_<rel>`).
- **`isSensorService(s)`** ([riga 83](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L83)): distingue servizi sensore (output valore) da attuatori (statement) dai metadati DDL.
- **`_isBinaryOptions(options)`** ([riga 89](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L89)): verifica se un array di `options` rappresenta una scelta binaria (`0`/`1`/`true`/`false`).

### Sezione 3 — Inizializzazione & Navigazione Tab ([righe 94–169](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L94-L169))
- **`window.addEventListener('load', ...)`** ([riga 97](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L97)): inizializza tab e Blockly, esegue la prima scansione completa (`triggerScan()`, `fetchSavedApps()`, `fetchAppStatus()`), avvia i timer di polling periodico (`2.5s` servizi/relazioni, `3s` things/meta, `1.5s` telemetria/status app) e collega i listener a tutti i bottoni della UI.
- **`initTabs()`** ([riga 133](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L133)): gestisce il cambio tab attivando il pannello scelto, aggiornando i relativi dati dal server e ridimensionando l'SVG di Blockly quando si torna nella tab *Apps*.
- **`triggerScan()`** ([riga 163](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L163)): forza un refresh immediato di meta, things, servizi, relazioni e telemetria.

### Sezione 4 — Discovery Smart Space ([righe 171–307](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L171-L307))
- **`fetchMeta()`** ([riga 174](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L174)): interroga `/api/meta` e aggiorna i badge in alto e il percorso della working directory.
- **`fetchThings()`** ([riga 190](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L190)): interroga `/api/things` e popola la tabella dei Raspberry Pi con IP, porta, entità, heartbeat (inclusa la durata del ciclo osservato) e stato `Online`/`Offline`.
- **`fetchServices()`** ([riga 225](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L225)): interroga `/api/services`, aggiorna `discoveredServices`, disegna la tabella ordinata alfabeticamente e chiama `syncDynamicBlocks(services)`.
- **`fetchRelationships()`** ([riga 261](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L261)): interroga `/api/relationships`, aggiorna `discoveredRelationships`, renderizza le card grafiche `FS ──(tipo)──▶ SS` con badge `Ready`/`Unavailable` (evidenziando eventuali servizi mancanti) e chiama `syncDynamicBlocks()`.

### Sezione 5 — Blockly Editor & Generazione Dinamica Blocchi ([righe 309–583](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L309-L583))
- **`_buildToolboxConfig(sensorBlocks, actuatorBlocks, relationshipBlocks)`** ([riga 312](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L312)): assembla l'oggetto toolbox unendo le 3 categorie dinamiche (`Sensors`, `Actuators`, `Relationships`) a `STATIC_TOOLBOX_CATEGORIES`.
- **`initBlockly()`** ([riga 324](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L324)): inietta Blockly in `#blocklyDiv` con zoom/cestino/scrollbar e collega `updateCodePreview` a ogni modifica del workspace.
- **`_formatPyArg(val, ptype)`** ([riga 343](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L343)): formatta un argomento letto da un campo Blockly in sintassi Python valida (stringhe tra virgolette, numeri puliti).
- **`_buildFieldDef(i, ptype, options, prefix)`** ([riga 352](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L352)): costruisce il widget Blockly per il parametro `i`-esimo:
  - `bool`/`boolean` → dropdown `0` / `1`;
  - opzioni discrete non binarie → `field_dropdown`;
  - `string` → `field_input`;
  - `int`/`float` (anche con opzioni binarie `0`/`1`) → `field_number` (omogeneo sotto `0`/`1` per tutti gli attuatori).
- **`_buildServiceCallSpec(s, prefix)`** ([riga 372](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L372)): costruisce testo `Thing.Service( p1: %1, ... )` e lista di campi editabili, riutilizzato identico sia dai blocchi Servizio sia dai blocchi Relationship.
- **`_buildCompareValueField(retType)`** ([riga 391](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L391)): crea il campo soglia/valore (`REL_VAL`) delle relazioni condizionali adattandolo al tipo di ritorno di `FS` (`bool`, `string` o numero).
- **`_readCallArgs(block, s, prefix)`** ([riga 402](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L402)): legge i valori correnti dei campi del blocco e genera la chiamata Python `Thing.Service(arg1, arg2)`.
- **`_buildTooltip(s, isSensor)`** ([riga 413](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L413)): compone il tooltip informativo del blocco da `description`, `app_category`, `output_label` e `unit`.
- **`defineBlock(def)`** ([riga 423](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L423)): registra una definizione JSON di blocco su Blockly (compatibile con versioni v9–v12+).
- **`syncDynamicBlocks(services, relationships)`** ([riga 433](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L433)):
  1. Calcola la firma complessiva `svcSig##relSig`; se coincide con `lastBlocksSig`, non fa nulla.
  2. Registra i blocchi e i generatori Python di ogni servizio (blu con output per i sensori, verdi a statement per gli attuatori).
  3. Registra i blocchi viola e i generatori Python di ogni **Relationship** pronta (`r.ready` e entrambi i servizi presenti):
     - **Condition**: blocco a 3 righe con operatore `REL_OP`, soglia `REL_VAL` (più eventuale unità `unit`) e parametri di `FS`/`SS` tutti modificabili → genera `_rel_val = FS(...)\nif _rel_val is not None and _rel_val <op> <val>:\n  SS(...)`.
     - **Order**: blocco `RUN FS(...) / THEN SS(...)` con parametri modificabili → genera `if FS(...) is not None:\n  SS(...)`.
  4. Chiama `updateToolbox()`.
- **`updateToolbox()`** ([riga 552](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L552)): ripopola dinamicamente le categorie `Sensors`, `Actuators` e `Relationships` (includendo solo relazioni attive con entrambi i servizi esistenti).
- **`getGeneratedCode()`** ([riga 573](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L573)) e **`updateCodePreview()`** ([riga 578](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L578)): convertono il workspace Blockly in codice Python e aggiornano il riquadro `#code-preview`.

### Sezione 6 — Device & Status / Telemetria ([righe 585–672](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L585-L672))
- **`fetchTelemetry()`** ([riga 588](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L588)): legge `/api/telemetry` e passa i dati a `renderTelemetry`.
- **`_formatValueWithUnit(val, unit)`** ([riga 595](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L595)): formatta interi senza decimali, float a 1 decimale e accoda l'eventuale unità di misura (es. `57 cm`).
- **`_isBinaryMeta(val, cmeta)`** ([riga 603](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L603)): decide se disegnare il pallino luminoso ON/OFF del canale o il valore testuale.
- **`renderTelemetry(telemetry)`** ([riga 612](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L612)): genera le card uniformi in `#telemetry-display` (1 card per device fisico `Thing.Entity`: sensori con valore/letture multiple e attuatori con riepilogo + pill dei canali).

### Sezione 7 — App Manager ([righe 674–913](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L674-L913))
- **`showManagerView()`** ([riga 677](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L677)) e **`showEditorView()`** ([riga 683](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L683)): alternano tra la lista delle app salvate e l'Editor Blockly.
- **`startNewApp()`** ([riga 689](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L689)): resetta `currentApp`, svuota il workspace e apre l'Editor.
- **`fetchSavedApps()`** ([riga 697](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L697)): popola la tabella delle app `.iot` con bottoni *Edit / Inspect*, *Activate*, *Delete* e supporto doppio clic su riga.
- **`openAppEditor(filename)`** ([riga 733](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L733)): carica un `.iot` via `/api/apps/load` e ripristina i blocchi Blockly tramite `Blockly.serialization.workspaces.load(...)` (gestendo il caso in cui i servizi del Thing non siano ancora stati scoperti).
- **`saveApp(isFinalize)`** ([riga 769](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L769)): chiede il nome file se è una nuova app, assegna `.iot` e invia stato Blockly + codice Python a `/api/apps/save`. Se `isFinalize === true` torna alla lista app.
- **`handleAppFileUpload(e)`** ([riga 801](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L801)): accetta solo file `.iot`, verifica che siano JSON validi, li salva sul server tramite `/api/apps/upload` e li apre nell'Editor.
- **`activateApp(filename)`** ([riga 832](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L832)), **`stopApp(filename, btnEl)`** ([riga 845](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L845)), **`deleteApp(filename)`** ([riga 864](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L864)): invocano i corrispondenti endpoint POST di ciclo di vita e aggiornano Status Panel e telemetria.
- **`fetchAppStatus()`** ([riga 881](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L881)): aggiorna lo *Status Panel* in basso mostrando il bottone `STOP` solo per le app in stato `active`.

### Sezione 8 — Esecuzione Live dall'Editor ([righe 915–1002](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L915-L1002))
- **`setEditorRunningUI(running)`** ([riga 918](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L918)): abilita/disabilita i pulsanti `Run` e `Stop` in mutua esclusione.
- **`stopEditorPolling()`** ([riga 925](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L925)) e **`pollEditorStatus()`** ([riga 932](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L932)): interrogano `/api/execute/status` ogni `450ms` finché uno script lanciato con *Run* resta in esecuzione, aggiornando log e card device in tempo reale.
- **`runCode()`** ([riga 948](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L948)): prende il codice Python generato da Blockly, lo invia a `/api/execute` e, se rimane `running`, attiva il polling live.
- **`stopEditorRun()`** ([riga 976](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L976)): invia `/api/execute/stop`, ferma il polling e aggiorna log e stato degli attuatori resettati.
- **`clearBlocks()`** ([riga 995](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L995)): svuota il workspace Blockly e ripulisce l'anteprima del codice.
