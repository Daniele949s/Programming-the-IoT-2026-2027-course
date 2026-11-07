let loopTimer = null;

window.addEventListener('load', () => {
    fetchServices();
    setInterval(fetchServices, 3000);

    document.getElementById('btn-run').addEventListener('click', runCode);
    document.getElementById('btn-loop').addEventListener('click', toggleLoop);
    document.getElementById('btn-stop').addEventListener('click', turnOffLeds);
});

// Fetch available service vector
function fetchServices() {
    fetch('/api/services')
        .then(res => res.json())
        .then(data => {
            const tbody = document.getElementById('services-body');
            if (!data.services || data.services.length === 0) {
                tbody.innerHTML = '<tr><td colspan="4">No services registered yet. Start RPi program.</td></tr>';
                return;
            }
            tbody.innerHTML = data.services.map(s => `
                <tr>
                    <td>${s.rpi_id}</td>
                    <td><b>${s.name}</b></td>
                    <td>${s.num_inputs}</td>
                    <td>${s.inputs}</td>
                </tr>
            `).join('');
        })
        .catch(err => console.warn('Error fetching services:', err));
}

// ============================================================================
// NUOVA FUNZIONE: Parsing e validazione sintattica lato Client
// ============================================================================
function parseAndValidate(code) {
    if (!code || code.trim() === '') {
        return { valid: false, error: "L'editor è vuoto. Inserisci una regola." };
    }

    const clean = code.trim();

    // 1. Pattern CONDITION-BASED: IF <servizio> <operatore> <soglia> DO <azione> [ELSE DO <azione>]
    const condRegex = /^IF\s+([A-Za-z0-9_.]+\(.*?\))\s*(<=|>=|!=|==|<|>)\s*([0-9.]+)\s+DO\s+([A-Za-z0-9_.]+\(.*?\))(?:\s+ELSE\s+DO\s+([A-Za-z0-9_.]+\(.*?\)))?$/i;
    if (clean.toUpperCase().startsWith("IF")) {
        const match = clean.match(condRegex);
        if (!match) {
            return {
                valid: false,
                error: "Sintassi CONDITION-BASED non valida.\nEsempio corretto:\nIF RPi_1.Read_Distance() < 10 DO RPi_1.Set_LEDs(1, 0, 0) ELSE DO RPi_1.Set_LEDs(0, 0, 1)"
            };
        }
        return { valid: true, type: "condition" };
    }

    // 2. Pattern ORDER-BASED: RUN <azione1> THEN <azione2>
    const orderRegex = /^RUN\s+([A-Za-z0-9_.]+\(.*?\))\s+THEN\s+([A-Za-z0-9_.]+\(.*?\))$/i;
    if (clean.toUpperCase().startsWith("RUN") || clean.toUpperCase().includes("THEN")) {
        const match = clean.match(orderRegex);
        if (!match) {
            return {
                valid: false,
                error: "Sintassi ORDER-BASED non valida.\nEsempio corretto:\nRUN RPi_1.Turn_Off_LEDs() THEN RPi_1.Set_Green_LED(1)"
            };
        }
        return { valid: true, type: "order" };
    }

    // 3. Pattern DIRECT CALL: CALL <servizio> oppure Service()
    const callRegex = /^(?:CALL\s+)?([A-Za-z0-9_.]+\(.*?\))$/i;
    const match = clean.match(callRegex);
    if (match) {
        return { valid: true, type: "direct" };
    }

    return {
        valid: false,
        error: "Formato regola non riconosciuto.\nUsa 'IF ... DO ...', 'RUN ... THEN ...' o 'CALL ...'"
    };
}

// Run code in the IDE
function runCode() {
    const code = document.getElementById('code-editor').value.trim();

    // 1. PARSING LATO CLIENT: Se fallisce, fermiamo tutto QUI!
    const validation = parseAndValidate(code);
    if (!validation.valid) {
        // Mostra subito l'errore all'utente nel riquadro dei log
        document.getElementById('log-output').textContent = `[ERRORE DI SINTASSI CLIENT]\n${validation.error}`;

        // Se c'è un loop attivo, lo interrompe subito per non spammare errori
        if (loopTimer) {
            clearInterval(loopTimer);
            loopTimer = null;
            document.getElementById('btn-loop').textContent = 'Start Loop';
        }
        return; // <-- BLOCCO: nessuna richiesta HTTP parte verso server.py!
    }

    // 2. Se è valido, invia la richiesta al server Python
    fetch('/api/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code })
    })
    .then(res => res.json())
    .then(data => {
        //display results
        if (data.sensor_value !== null && data.sensor_value !== undefined) {
            document.getElementById('dist-display').textContent = data.sensor_value.toFixed(1);
        }
        if (data.led_states) {
            const active = [];
            if (data.led_states.red) active.push('RED');
            if (data.led_states.yellow) active.push('YELLOW');
            if (data.led_states.green) active.push('GREEN');
            document.getElementById('led-display').textContent = active.length > 0 ? active.join(' + ') : 'ALL OFF';
        }
        if (data.logs) {
            document.getElementById('log-output').textContent = data.logs.join('\n');
        }
    })
    .catch(err => {
        document.getElementById('log-output').textContent = 'Error: ' + err.message;
    });
}

function toggleLoop() {
    const btn = document.getElementById('btn-loop');
    if (loopTimer) {
        clearInterval(loopTimer);
        loopTimer = null;
        btn.textContent = 'Start Loop';
    } else {
        loopTimer = setInterval(runCode, 500);
        btn.textContent = 'Stop Loop';
        runCode();
    }
}

function turnOffLeds() {
    if (loopTimer) {
        clearInterval(loopTimer);
        loopTimer = null;
        document.getElementById('btn-loop').textContent = 'Start Loop';
    }
    fetch('/api/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: 'CALL RPi_1.Turn_Off_LEDs()' })
    })
    .then(res => res.json())
    .then(data => {
        document.getElementById('led-display').textContent = 'ALL OFF';
        document.getElementById('log-output').textContent = 'Turned off all LEDs.';
    })
    .catch(err => {
        document.getElementById('log-output').textContent = 'Error: ' + err.message;
    });
}

function loadExample(code) {
    document.getElementById('code-editor').value = code;
}
