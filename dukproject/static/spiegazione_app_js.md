# Spiegazione Completa Funzione per Funzione — `static/app.js`

Documento di riferimento completo per [app.js](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js) (996 righe). Per ogni variabile globale e per **tutte le 49 funzioni/handler** viene spiegato:
- **Cosa fa e perché esiste (il senso)**
- **Come funziona il codice passo-passo**

---

## Sezione 1 — Stato Globale & Costanti ([L1–L40](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L1-L40))

### Variabili globali ([L4–L9](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L4-L9))
- `workspace`: contiene l'istanza attiva dell'editor Blockly creata da `Blockly.inject(...)`. Serve a tutte le funzioni che devono leggere, svuotare, ridimensionare o salvare i blocchi.
- `editorPollTimer`: salva l'ID numerico restituito da `setInterval(...)` quando eseguiamo un'app direttamente dall'editor con `Run`, così da poterlo fermare con `clearInterval` al termine o su `Stop`.
- `lastBlocksSig`: stringa-firma ("impronta digitale") che riassume tutti i servizi e le relazioni attualmente registrati in Blockly. **Senso**: dato che `fetchServices()` e `fetchRelationships()` girano ogni 2.5 secondi, confrontando la firma evitiamo di ricostruire il toolbox di Blockly inutilmente (che farebbe richiudere i menu mentre l'utente sta trascinando un blocco).
- `discoveredServices` e `discoveredRelationships`: array in memoria che tengono l'ultima lista di servizi e relazioni ricevuti dal server; servono sia per la generazione dei blocchi sia per verificare se entrambi i servizi di una relazione sono presenti.
- `currentApp`: oggetto `{ filename, name }` che ricorda quale file `.iot` stiamo modificando in questo momento (`filename: null` se è una nuova app non ancora salvata).

### `STATIC_TOOLBOX_CATEGORIES` ([L11–L40](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L11-L40))
Array JSON nel formato nativo del toolbox di Blockly che definisce le 3 categorie **fisse** sempre disponibili indipendentemente dai dispositivi connessi:
- **Logic** (`controls_if`, `logic_compare`, `logic_operation`, `logic_boolean`)
- **Loops** (`controls_repeat_ext`, `controls_whileUntil`)
- **Math** (`math_number`)

---

## Sezione 2 — Utility Condivise ([L42–L92](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L42-L92))

### 1. `getPyGenerator()` ([L45–L49](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L45-L49))
- **Senso**: Recupera in modo sicuro il generatore Python di Blockly indipendentemente dalla versione caricata da CDN.
- **Come funziona**: Controlla prima la nuova API (`window.python.pythonGenerator`, Blockly v10+), poi il fallback legacy (`window.Blockly.Python`); se nessuno esiste restituisce `null`.

### 2. `postJson(url, body = {})` ([L51–L57](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L51-L57))
- **Senso**: Evita di ripetere lo stesso boilerplate `fetch` in ogni chiamata `POST` verso `server.py`.
- **Come funziona**: Esegue `fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })` e concatena `.then(res => res.json())` restituendo una `Promise` già parsata in oggetto JS.

### 3. `escapeHtml(str)` ([L59–L67](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L59-L67))
- **Senso**: Sicurezza (anti-XSS) e integrità del DOM. Poiché le tabelle e le card vengono costruite tramite template literal (`innerHTML`), qualsiasi testo proveniente da tweet esterni o nomi file deve essere "neutralizzato".
- **Come funziona**: Se `str` è `null`/`undefined` ritorna `''`, altrimenti converte a stringa e sostituisce `&`, `<`, `>`, `"`, `'` con le rispettive entità HTML (`&amp;`, `&lt;`, ecc.).

### 4. `sanitizePyIdent(raw)` ([L69–L73](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L69-L73))
- **Senso**: Garantisce che nomi provenienti da Atlas (es. `RPi-1` o `Read Distance`) diventino identificatori Python validi (usabili come `RPi_1.Read_Distance()`), rispecchiando l'identica funzione sul server Python.
- **Come funziona**: Sostituisce ogni carattere non alfanumerico/underscore con `_` tramite regex `/[^A-Za-z0-9_]/g`; se la stringa è vuota o inizia con una cifra (`/^[0-9]/`), prepone `_`.

### 5. `getServiceBlockType(s)` ([L75–L77](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L75-L77))
- **Senso**: Genera l'ID univoco (`type`) con cui un blocco servizio viene registrato in `Blockly.Blocks` e serializzato nei file `.iot`.
- **Come funziona**: Concatena `atlas_`, il `thing` sanitizzato e il `name` sanitizzato, forzando tutto in minuscolo con `.toLowerCase()` (es. `atlas_rpi_fdf_set_leds`).

### 6. `getRelationshipBlockType(r)` ([L79–L81](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L79-L81))
- **Senso**: Stesso ruolo di `getServiceBlockType`, ma per i blocchi delle **Relationships** (prefisso `atlas_rel_` così da non collidere mai con un servizio omonimo).
- **Come funziona**: Restituisce `` `atlas_rel_${sanitizePyIdent(r.thing)}_${sanitizePyIdent(r.name)}`.toLowerCase() ``.

### 7. `isSensorService(s)` ([L83–L87](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L83-L87))
- **Senso**: Decide se un servizio è un **Sensore** (blocco blu con valore di ritorno da incastrare in `if`/confronti) o un **Attuatore** (blocco verde "istruzione" da impilare in sequenza).
- **Come funziona**: Legge `s.atlas_type || s.type` e `s.return` normalizzati in minuscolo. Ritorna `true` se il tipo è `'report'` o `'sensor'`, **oppure** se il tipo di ritorno non è vuoto, non è `'void'` e non è `'null'`.

### 8. `_isBinaryOptions(options)` ([L89–L92](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L89-L92))
- **Senso**: Riconosce se una lista di opzioni dichiarata nelle keyword DDL rappresenta uno stato puramente binario ON/OFF (es. `options=0|1`).
- **Come funziona**: Verifica che `options` sia un array non vuoto e che **ogni** elemento (`every`) abbia `value` in `['0', '1', 'true', 'false']`.

---

## Sezione 3 — Inizializzazione & Navigazione Tab ([L94–L169](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L94-L169))

### 9. `window.addEventListener('load', ...)` ([L97–L131](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L97-L131))
- **Senso**: Bootstrap dell'intera interfaccia web non appena DOM e script Blockly sono pronti.
- **Come funziona**:
  1. Chiama `initTabs()`, `initBlockly()`, `triggerScan()`, `fetchSavedApps()`, `fetchAppStatus()`.
  2. Avvia i 5 `setInterval` di polling automatico verso il server:
     - `fetchServices` ogni `2500 ms`
     - `fetchRelationships` ogni `2500 ms`
     - `fetchThings` + `fetchMeta` ogni `3000 ms`
     - `fetchTelemetry` ogni `1500 ms`
     - `fetchAppStatus` ogni `1500 ms`
  3. Collega tutti gli event listener `click`/`change` dei pulsanti (App Manager, Upload tramite input file nascosto `#app-file-input`, Scan, Save, Finalize, Run, Stop, Clear).

### 10. `initTabs()` ([L133–L161](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L133-L161))
- **Senso**: Gestisce la navigazione tra le 4 schede principali (`Things`, `Services`, `Relationships`, `Apps`) senza ricaricare la pagina.
- **Come funziona**:
  - Seleziona tutti i `.tab-btn`. Al click legge `data-tab` (es. `'tab-services'`).
  - Rimuove `.active` da tutti i bottoni e da tutti i `.tab-content`, poi aggiunge `.active` solo al bottone cliccato e al pannello con `id === targetId`.
  - Esegue subito il fetch pertinente al tab appena aperto; se si apre `tab-apps`, dopo `50 ms` chiama `Blockly.svgResize(workspace)` per ricalcolare le dimensioni SVG del canvas Blockly.

### 11. `triggerScan()` ([L163–L169](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L163-L169))
- **Senso**: Azione di refresh globale invocata all'avvio e dai pulsanti *Scan / Refresh*.
- **Come funziona**: Chiama in parallelo `fetchMeta()`, `fetchThings()`, `fetchServices()`, `fetchRelationships()` e `fetchTelemetry()`.

---

## Sezione 4 — Discovery Smart Space ([L171–L305](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L171-L305))

### 12. `fetchMeta()` ([L174–L188](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L174-L188))
- **Senso**: Aggiorna i metadati nell'intestazione della dashboard (nome dello Smart Space, IP:Porta del server Edge, conteggio dei Thing attivi e percorso della working directory delle app).
- **Come funziona**: Fa `GET /api/meta` e scrive via `textContent` nei 4 elementi `#meta-space`, `#meta-edge`, `#meta-things` e `#working-dir-display`.

### 13. `fetchThings()` ([L190–L221](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L190-L221))
- **Senso**: Mostra nel tab **Things** tutti i dispositivi Atlas scoperti nello Smart Space e se sono `Online` o `Offline`.
- **Come funziona**:
  - Fa `GET /api/things`. Se l'array `things` è vuoto, inserisce una riga segnaposto con `colspan="6"`.
  - Altrimenti mappa ogni Thing `t` in una riga `<tr>`: formatta la lista delle sue entity (`name (id)`), sceglie la classe badge (`badge-offline` vs `badge-active`) e popola le 6 colonne (`thing_id`, `name`, `ip:port`, `space`, `entities`, `status`).

### 14. `fetchServices()` ([L223–L257](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L223-L257))
- **Senso**: Mantiene sincronizzati sia la tabella **Available Services** sia i blocchi disponibili in Blockly.
- **Come funziona**:
  - Fa `GET /api/services` e aggiorna la variabile globale `discoveredServices`.
  - Per ogni servizio `s` costruisce la descrizione degli input (`numero (nome:tipo, ...)`), colora il tipo (blu per sensore, verde per attuatore) e mostra ritorno + eventuale unità di misura.
  - Alla fine chiama `syncDynamicBlocks(services)` così che ogni nuovo servizio (o servizio scomparso) aggiorni subito il toolbox di Blockly.

### 15. `fetchRelationships()` ([L259–L305](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L259-L305))
- **Senso**: Visualizza nel tab **Relationships** le relazioni annunciate dal DDL come card grafiche `Sorgente ──(tipo)──▶ Destinazione` e sincronizza i relativi blocchi Blockly.
- **Come funziona**:
  - Fa `GET /api/relationships` e aggiorna `discoveredRelationships`.
  - Se vuota, mostra il placeholder informativo; altrimenti per ogni relazione `r` genera una `.rel-card`:
    - Mostra il badge del tipo (`Condition` o `Order`), nome, Thing di appartenenza e stato `Ready` / `Unavailable` (basato su `r.ready`).
    - Evidenzia con classe `.missing` il nodo sinistro (`fs`) o destro (`ss`) se il rispettivo servizio non è attualmente disponibile nello Smart Space.
  - Alla fine richiama `syncDynamicBlocks()` per aggiungere/rimuovere i blocchi viola delle relazioni pronte nel toolbox.

---

## Sezione 5 — Blockly Editor & Generazione Dinamica Blocchi ([L307–L581](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L307-L581))

### 16. `_buildToolboxConfig(sensorBlocks, actuatorBlocks, relationshipBlocks)` ([L310–L320](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L310-L320))
- **Senso**: Costruisce l'oggetto JSON del menu laterale di Blockly unendo le 3 categorie dinamiche IoT con quelle statiche.
- **Come funziona**: Restituisce un `categoryToolbox` contenente `Sensors` (colore 210, blu), `Actuators` (colore 120, verde), `Relationships` (colore 290, viola) seguite da `...STATIC_TOOLBOX_CATEGORIES`.

### 17. `initBlockly()` ([L322–L339](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L322-L339))
- **Senso**: Inizializza l'editor visuale dentro `<div id="blocklyDiv">`.
- **Come funziona**: Chiama `Blockly.inject('blocklyDiv', ...)` con toolbox inizialmente vuoto, cestino, scrollbar, suoni disattivati e controlli zoom; poi registra `workspace.addChangeListener(updateCodePreview)` affinché ogni trascinamento o modifica di un campo aggiorni in tempo reale il codice Python mostrato sotto.

### 18. `_formatPyArg(val, ptype)` ([L341–L348](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L341-L348))
- **Senso**: Converte un valore letto da un campo Blockly (che spesso è una stringa) in un letterale Python sintatticamente corretto.
- **Come funziona**:
  - Se `ptype === 'string'` quota la stringa con `JSON.stringify`.
  - Se `val` è già un numero valido (regex `/^-?\d+(\.\d+)?$/`), lo lascia nudo (es. `1`, `12.5`).
  - Se `ptype` è `'int'` o `'float'`, forza la conversione numerica (`Number(strVal) || 0`).
  - Altrimenti quota come stringa JSON.

### 19. `_buildFieldDef(i, ptype, options, prefix = 'PARAM')` ([L350–L368](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L350-L368))
- **Senso**: Sceglie il widget Blockly più adatto per ciascun parametro di ingresso di un servizio.
- **Come funziona**:
  - `bool`/`boolean` → `field_dropdown` con opzioni `0` e `1`.
  - `options` non vuote e non puramente binarie (es. modalità o enum testuali) → `field_dropdown` con le coppie `[label, value]` dal DDL.
  - `string` → `field_input` testuale.
  - Default (`int`, `float`, ecc.) → `field_number` con valore iniziale `0`.
  - Il parametro `prefix` permette di distinguere i campi di un servizio normale (`PARAM_0`) da quelli del primo e secondo servizio di una relazione (`FS_PARAM_0`, `SS_PARAM_0`).

### 20. `_buildServiceCallSpec(s, prefix = 'PARAM')` ([L370–L387](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L370-L387))
- **Senso**: Genera insieme il testo visualizzato sul blocco (es. `RPi_FDF.Set_Leds( red: %1, yellow: %2, green: %3 )`) e la lista `args` dei relativi campi editabili.
- **Come funziona**: Cicla da `0` a `numInputs - 1`, ricava nome e tipo del parametro (`s.params[i]`, `s.param_types[i]`), chiama `_buildFieldDef` per creare il campo e concatena il segnaposto `%1`, `%2`, ... richiesto dalla sintassi `message0`/`args0` di Blockly.

### 21. `_buildCompareValueField(retType)` ([L389–L398](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L389-L398))
- **Senso**: Crea il campo valore di soglia (`REL_VAL`) dentro un blocco Relationship di tipo `condition` (es. il `10` in `IF Read_Distance() < 10 cm`).
- **Come funziona**: In base al tipo di ritorno del primo servizio (`retType`), restituisce un `field_dropdown` `0/1` (se `bool`), un `field_input` (se `string`) o un `field_number` (se numerico).

### 22. `_readCallArgs(block, s, prefix = 'PARAM')` ([L400–L409](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L400-L409))
- **Senso**: Usata durante la generazione del codice Python: estrae i valori attualmente inseriti dall'utente in un blocco e produce l'espressione Python della chiamata al servizio.
- **Come funziona**: Per ogni input `i` chiama `block.getFieldValue(prefix + '_' + i)`, lo formatta con `_formatPyArg` e restituisce `` `${sanitizePyIdent(s.thing)}.${sanitizePyIdent(s.name)}(${callArgs.join(', ')})` ``.

### 23. `_buildTooltip(s, isSensor)` ([L411–L419](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L411-L419))
- **Senso**: Crea il testo di aiuto mostrato quando si passa col mouse sopra un blocco servizio.
- **Come funziona**: Combina (se presenti) descrizione, `[app_category]` e, per i sensori, `Output: <label> (<unit>)`, separandoli con ` • `.

### 24. `defineBlock(def)` ([L421–L429](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L421-L429))
- **Senso**: Registra una definizione JSON di blocco in Blockly in modo compatibile con tutte le versioni della libreria.
- **Come funziona**: Prova `Blockly.common.defineBlocksWithJsonArray([def])`, poi `Blockly.defineBlocksWithJsonArray([def])`, e come fallback assegna direttamente `Blockly.Blocks[def.type]`.

### 25. `syncDynamicBlocks(services, relationships)` ([L431–L548](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L431-L548))
- **Senso**: È il motore centrale che trasforma i metadati dinamici scoperti via tweet in veri blocchi Blockly e nei corrispondenti generatori di codice Python.
- **Come funziona**:
  1. **Deduplica con firma (`sig`)** ([L432–L448](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L432-L448)): crea una `Map` `thing::name -> servizio` e costruisce una stringa `sig` che concatena tutti i campi rilevanti di servizi e relazioni. Se `sig === lastBlocksSig`, ritorna subito senza fare lavoro inutile.
  2. **Registrazione blocchi Servizio** ([L453–L484](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L453-L484)):
     - Calcola `blockType`, `isSensor` e `callSpec`.
     - Se `isSensor`: imposta `blockDef.output` (`String`, `Boolean` o `Number`) e colore `210` (blu). Il generatore Python ritorna `[expr, 0]` (espressione con precedenza atomica).
     - Se attuatore: imposta `previousStatement = null` e `nextStatement = null` (blocco impilabile) e colore `120` (verde). Il generatore Python ritorna `` `${expr}\n` ``.
     - Registra il blocco (`defineBlock`) e il suo generatore in `pyGen.forBlock[blockType]`.
  3. **Registrazione blocchi Relationship** ([L487–L545](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L487-L545)):
     - Procede solo se `r.ready` è `true` ed entrambi i servizi `fsSvc` e `ssSvc` esistono in `svcMap`.
     - Costruisce un blocco viola (`colour: 290`) su 3 righe (`message0`, `message1`, `message2`):
       - Se `r.kind === 'condition'`: riga `IF <fs> <REL_OP> <REL_VAL> <unit>` + riga `THEN <ss>`. Il generatore Python produce:
         ```python
         _rel_val = Thing.FirstService(...)
         if _rel_val is not None and _rel_val <op> <val>:
           Thing.SecondService(...)
         ```
       - Se `r.kind === 'order'`: riga `RUN <fs>` + riga `THEN <ss>`. Il generatore Python produce:
         ```python
         if Thing.FirstService(...) is not None:
           Thing.SecondService(...)
         ```
  4. Chiama `updateToolbox()` per rendere i blocchi visibili nel menu laterale.

### 26. `updateToolbox()` ([L550–L569](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L550-L569))
- **Senso**: Aggiorna dinamicamente le 3 categorie IoT del pannello laterale di Blockly quando appaiono o scompaiono dispositivi, servizi o relazioni.
- **Come funziona**: Smista `discoveredServices` in `sensorBlocks` e `actuatorBlocks`, filtra `discoveredRelationships` tenendo solo quelle `ready` con entrambi i servizi in `svcSet`, e chiama `workspace.updateToolbox(_buildToolboxConfig(...))`.

### 27. `getGeneratedCode()` ([L571–L574](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L571-L574))
- **Senso**: Converte lo stato attuale dei blocchi nel workspace nella stringa di codice Python eseguibile.
- **Come funziona**: Chiama `pyGen.workspaceToCode(workspace).trim()` (o restituisce `""` se Blockly/generatore non sono pronti).

### 28. `updateCodePreview()` ([L576–L581](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L576-L581))
- **Senso**: Mostra in tempo reale all'utente il codice Python generato sotto il workspace.
- **Come funziona**: Scrive `getGeneratedCode()` dentro `#code-preview` (oppure un commento segnaposto se il workspace è vuoto).

---

## Sezione 6 — Device & Status ([L583–L670](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L583-L670))

### 29. `fetchTelemetry()` ([L586–L591](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L586-L591))
- **Senso**: Recupera periodicamente lo stato live di tutti i device fisici (letture sensori e stato canali attuatori).
- **Come funziona**: Fa `GET /api/telemetry` e passa il JSON ricevuto direttamente a `renderTelemetry`.

### 30. `_formatValueWithUnit(val, unit)` ([L593–L599](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L593-L599))
- **Senso**: Formatta in modo pulito i valori numerici (evitando 15 decimali float) e accoda l'unità di misura (es. `12.4 cm`).
- **Come funziona**: Ritorna `'--'` se il valore è assente; se è un numero non intero lo arrotonda a 1 cifra decimale (`toFixed(1)`); se c'è `unit`, la accoda con uno spazio.

### 31. `_isBinaryMeta(val, cmeta)` ([L601–L608](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L601-L608))
- **Senso**: Decide se un canale di un attuatore va disegnato come "pallino ON/OFF" (es. LED) oppure come "etichetta: valore" (es. angolo di un servo in gradi).
- **Come funziona**: Se ha un'unità di misura (`cmeta.unit`) ritorna `false`; se ha opzioni binarie (`0|1`), tipo `bool`, o valore booleano ritorna `true`.

### 32. `renderTelemetry(telemetry)` ([L610–L670](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L610-L670))
- **Senso**: Costruisce la griglia di card **Device & Status** in modo 100% generico (nessun sensore/attuatore è hardcodato).
- **Come funziona**:
  - Se `telemetry.devices` è vuoto mostra `"Waiting for devices..."`.
  - Per ogni dispositivo `d`:
    - **Corpo (`bodyHtml`)**: se è un sensore con più letture (`d.readings`), genera una riga `etichetta: valore unità` per ognuna; altrimenti mostra il singolo valore (`d.label: d.value`).
    - **Canali (`channelsHtml`)**: se `d.channels` non è vuoto (es. `red`, `yellow`, `green`), disegna per ciascuno una `.channel-pill` con pallino acceso `.on` (se binario) oppure `nome: valore`.
    - Assembla la card `.telemetry-card` con intestazione `Sensor/Actuator • Online/Offline`, nome dispositivo, corpo, canali e footer con `d.thing`.

---

## Sezione 7 — App Manager ([L672–L908](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L672-L908))

### 33. `showManagerView()` ([L675–L679](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L675-L679))
- **Senso**: Torna dalla vista Editor Blockly alla lista delle app salvate.
- **Come funziona**: Mostra `#apps-manager-view`, nasconde `#apps-editor-view` e ricarica la tabella con `fetchSavedApps()`.

### 34. `showEditorView()` ([L681–L685](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L681-L685))
- **Senso**: Passa dalla lista app all'Editor Blockly.
- **Come funziona**: Nasconde `#apps-manager-view`, mostra `#apps-editor-view` e dopo `50 ms` chiama `Blockly.svgResize(workspace)` affinché Blockly si ridimensioni correttamente nello spazio appena reso visibile.

### 35. `startNewApp()` ([L687–L693](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L687-L693))
- **Senso**: Prepara un editor pulito per creare una nuova applicazione IoT da zero.
- **Come funziona**: Resetta `currentApp` a `{ filename: null, name: "New App" }`, svuota `workspace`, aggiorna l'intestazione (`New App (unsaved)`) e apre l'editor con `showEditorView()`.

### 36. `fetchSavedApps()` ([L695–L727](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L695-L727))
- **Senso**: Popola la tabella delle app `.iot` salvate nella working directory del server.
- **Come funziona**:
  - Fa `GET /api/apps`. Se vuota mostra un messaggio `colspan="2"`.
  - Altrimenti crea una riga per ogni file `.iot` con `filename` e 3 pulsanti (`Edit`, `Activate`, `Delete`).
  - Aggiunge a ogni `<tr>` un listener `dblclick` che apre direttamente l'app nell'editor.

### 37. `openAppEditor(filename)` ([L729–L763](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L729-L763))
- **Senso**: Carica un file `.iot` esistente nell'Editor Blockly per ispezionarlo o modificarlo.
- **Come funziona**:
  - Fa `GET /api/apps/load?file=...`. Aggiorna `currentApp` e i titoli `#current-app-name` / `#current-app-file`.
  - Svuota il workspace e chiama `Blockly.serialization.workspaces.load(data.blockly_state, workspace)`.
  - Se qualche blocco salvato fa riferimento a un Thing/servizio non ancora scoperto (quindi `type` sconosciuto in `Blockly.Blocks`), il `catch (e)` evita il crash, mostra comunque il codice Python testuale in `#code-preview` e scrive un avviso in `#log-output`.
  - Infine apre l'editor con `showEditorView()`.

### 38. `saveApp(isFinalize = false)` ([L765–L795](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L765-L795))
- **Senso**: Salva l'app corrente su disco (usata sia da **Save App** con `isFinalize=false`, sia da **Finalize App** con `isFinalize=true`).
- **Come funziona**:
  - Se `currentApp.filename` è `null` (nuova app), chiede il nome con `prompt(...)` e aggiunge `.iot` se mancante.
  - Serializza lo stato visivo dei blocchi (`Blockly.serialization.workspaces.save(workspace)`) insieme al codice Python (`getGeneratedCode()`) e li invia con `POST /api/apps/save`.
  - Aggiorna intestazione e log; se `isFinalize === true`, mostra una conferma e riporta l'utente alla lista app (`showManagerView()`).

### 39. `handleAppFileUpload(e)` ([L797–L826](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L797-L826))
- **Senso**: Permette di importare un file `.iot` dal PC locale nella working directory del server.
- **Come funziona**:
  - Verifica che il file selezionato termini con `.iot` (altrimenti blocca con `alert`).
  - Usa `FileReader.readAsText(file)` per leggere il file, esegue `JSON.parse(...)`, imposta eventuali `filename`/`name` mancanti e invia il contenuto a `POST /api/apps/upload`.
  - Al successo apre subito l'app caricata con `openAppEditor(data.filename)` e resetta `e.target.value = ""` (così è possibile ricaricare lo stesso file in seguito).

### 40. `activateApp(filename)` ([L828–L839](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L828-L839))
- **Senso**: Avvia in background un'app salvata (visibile poi nell'**App Status Panel**).
- **Come funziona**: Invia `POST /api/apps/activate` con `{ filename }`, aggiorna `#log-output` con il messaggio di attivazione e chiama `fetchAppStatus()` per aggiornare subito lo Status Panel.

### 41. `stopApp(filename, btnEl)` ([L841–L858](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L841-L858))
- **Senso**: Arresta un'app in esecuzione dallo Status Panel e aggiorna la UI dopo il reset degli attuatori.
- **Come funziona**: Disabilita temporaneamente il pulsante `STOP` cambiandolo in `"Stopping..."`, invia `POST /api/apps/stop`, mostra il risultato nei log e aggiorna sia lo Status Panel (`fetchAppStatus`) sia la telemetria (`renderTelemetry` + `fetchTelemetry`).

### 42. `deleteApp(filename)` ([L860–L875](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L860-L875))
- **Senso**: Elimina definitivamente un'app `.iot` dal server (dopo averla fermata se attiva).
- **Come funziona**: Chiede conferma con `confirm(...)`, invia `POST /api/apps/delete` e, se va a buon fine, aggiorna lista app, Status Panel, telemetria e log.

### 43. `fetchAppStatus()` ([L877–L908](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L877-L908))
- **Senso**: Mantiene aggiornato il pannello fisso **App Status Panel** in basso con lo stato di ogni app attivata.
- **Come funziona**: Fa `GET /api/apps/status`. Se nessuna app è stata attivata mostra una riga `colspan="4"`; altrimenti per ciascuna app mostra nome, filename, badge colorato (`active` / `completed` / `stopped`) e il bottone `STOP` solo se `status === 'active'`.

---

## Sezione 8 — Esecuzione Live dall'Editor ([L910–L996](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L910-L996))

### 44. `setEditorRunningUI(running)` ([L913–L918](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L913-L918))
- **Senso**: Impedisce di premere `Run` due volte contemporaneamente e abilita `Stop` solo mentre c'è un'esecuzione live in corso.
- **Come funziona**: Imposta `runBtn.disabled = running` e `stopBtn.disabled = !running`.

### 45. `stopEditorPolling()` ([L920–L925](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L920-L925))
- **Senso**: Ferma in modo pulito il timer di polling dell'esecuzione live per non lasciare richieste orfane in background.
- **Come funziona**: Se `editorPollTimer` è attivo, chiama `clearInterval(editorPollTimer)` e lo riporta a `null`.

### 46. `pollEditorStatus()` ([L927–L941](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L927-L941))
- **Senso**: Aggiorna in tempo reale i log e le card dispositivi mentre uno script dell'editor (es. con `while`) sta ancora girando sul server.
- **Come funziona**: Fa `GET /api/execute/status`, aggiorna telemetria e `#log-output`; non appena `data.status !== 'running'` (cioè `completed`, `stopped` o `error`), ferma il polling (`stopEditorPolling()`) e riabilita `Run` (`setEditorRunningUI(false)`).

### 47. `runCode()` ([L943–L969](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L943-L969))
- **Senso**: Esegue al volo i blocchi attualmente presenti nell'editor senza doverli prima salvare come app.
- **Come funziona**:
  - Legge `code = getGeneratedCode()`. Se vuoto scrive un errore nei log e si ferma.
  - Ferma eventuale polling precedente, blocca il tasto `Run` (`setEditorRunningUI(true)`) e invia `POST /api/execute` con `{ code }`.
  - Mostra subito telemetria e log iniziali; se il server risponde `status === 'running'` (esecuzione ancora in corso in background), avvia `editorPollTimer = setInterval(pollEditorStatus, 450)`, altrimenti ripristina subito i bottoni.

### 48. `stopEditorRun()` ([L971–L988](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L971-L988))
- **Senso**: Interrompe l'esecuzione live avviata con `Run` e riporta gli attuatori allo stato sicuro.
- **Come funziona**: Chiama `stopEditorPolling()`, disabilita `Stop` per evitare doppi click, invia `POST /api/execute/stop`, aggiorna telemetria e log finali e riabilita `Run`.

### 49. `clearBlocks()` ([L990–L996](file:///C:/Users/Utente/Desktop/Programming-the-IoT-2026-2027-course/dukproject/static/app.js#L990-L996))
- **Senso**: Pulisce rapidamente il workspace dell'editor per ricominciare da capo.
- **Come funziona**: Chiama `workspace.clear()`, aggiorna l'anteprima Python (`updateCodePreview()`) e scrive `"Workspace cleared."` in `#log-output`.
