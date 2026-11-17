let workspace = null;
let loopTimer = null;
const registeredBlockTypes = new Set();
let discoveredServices = [];

// Stato dell'applicazione attualmente aperta nell'editor
let currentApp = {
    filename: null,
    name: "New App"
};

// Riferimento al generatore Python di Blockly
function getPyGenerator() {
    if (window.python && window.python.pythonGenerator) {
        return window.python.pythonGenerator;
    }
    if (window.Blockly && window.Blockly.Python) {
        return window.Blockly.Python;
    }
    return null;
}

window.addEventListener('load', () => {
    initTabs();
    initBlockly();
    fetchMeta();
    fetchServices();
    fetchSavedApps();
    fetchAppStatus();

    // Polling periodico per servizi, metadati e stato esecuzione app
    setInterval(fetchServices, 3000);
    setInterval(fetchAppStatus, 2000);

    // Controlli App Manager (Requirement 4)
    document.getElementById('btn-start-new-app').addEventListener('click', startNewApp);
    document.getElementById('btn-trigger-upload').addEventListener('click', () => {
        document.getElementById('app-file-input').click();
    });
    document.getElementById('app-file-input').addEventListener('change', handleAppFileUpload);
    document.getElementById('btn-back-to-apps').addEventListener('click', showManagerView);

    // Controlli Editor (Requirements 2 e 3)
    document.getElementById('btn-save-app').addEventListener('click', () => saveApp(false));
    document.getElementById('btn-finalize-app').addEventListener('click', () => saveApp(true));
    document.getElementById('btn-run').addEventListener('click', runCode);
    document.getElementById('btn-loop').addEventListener('click', toggleLoop);
    document.getElementById('btn-stop').addEventListener('click', turnOffLeds);
    document.getElementById('btn-clear').addEventListener('click', clearBlocks);
});

// -------------------------------------------------------------
// 1. GESTIONE TAB PRINCIPALI
// -------------------------------------------------------------
function initTabs() {
    const tabButtons = document.querySelectorAll('.tab-btn');
    tabButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            const targetId = btn.getAttribute('data-tab');

            tabButtons.forEach(b => b.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));

            btn.classList.add('active');
            const targetContent = document.getElementById(targetId);
            if (targetContent) {
                targetContent.classList.add('active');
            }

            if (targetId === 'tab-apps') {
                fetchSavedApps();
                fetchAppStatus();
                if (workspace) {
                    setTimeout(() => Blockly.svgResize(workspace), 50);
                }
            }
        });
    });
}

// -------------------------------------------------------------
// 2. RECUPERO METADATI SPACE
// -------------------------------------------------------------
function fetchMeta() {
    fetch('/api/meta')
        .then(res => res.json())
        .then(meta => {
            if (meta.space) document.getElementById('meta-space').textContent = meta.space;
            if (meta.edge_ip) document.getElementById('meta-edge').textContent = `${meta.edge_ip}:${meta.port}`;
            if (meta.rpi_ip) document.getElementById('meta-rpi').textContent = `${meta.rpi_ip}:${meta.atlas_port}`;
            if (meta.working_dir) {
                const badge = document.getElementById('working-dir-display');
                if (badge) badge.textContent = meta.working_dir;
            }
        })
        .catch(err => console.warn('Meta fetch warning:', err));
}

// -------------------------------------------------------------
// 3. INIZIALIZZAZIONE BLOCKLY
// -------------------------------------------------------------
function initBlockly() {
    const initialToolbox = {
        "kind": "categoryToolbox",
        "contents": [
            { "kind": "category", "name": "Sensors (RPi)", "colour": "210", "contents": [] },
            { "kind": "category", "name": "Actuators (RPi)", "colour": "120", "contents": [] },
            {
                "kind": "category",
                "name": "Logic",
                "colour": "210",
                "contents": [
                    { "kind": "block", "type": "controls_if" },
                    { "kind": "block", "type": "logic_compare" },
                    { "kind": "block", "type": "logic_operation" },
                    { "kind": "block", "type": "logic_boolean" }
                ]
            },
            {
                "kind": "category",
                "name": "Loops",
                "colour": "120",
                "contents": [
                    { "kind": "block", "type": "controls_repeat_ext" },
                    { "kind": "block", "type": "controls_whileUntil" }
                ]
            },
            {
                "kind": "category",
                "name": "Math",
                "colour": "230",
                "contents": [
                    { "kind": "block", "type": "math_number" }
                ]
            }
        ]
    };

    workspace = Blockly.inject('blocklyDiv', {
        toolbox: initialToolbox,
        trashcan: true,
        scrollbars: true,
        sounds: false,
        zoom: {
            controls: true,
            wheel: true,
            startScale: 0.9,
            maxScale: 2.0,
            minScale: 0.5,
            scaleSpeed: 1.1
        }
    });

    workspace.addChangeListener(() => {
        updateCodePreview();
    });
}

// -------------------------------------------------------------
// 4. GENERAZIONE DINAMICA DEI BLOCCHI PER I SERVIZI SCOPERTI
// -------------------------------------------------------------
function registerDynamicBlocks(services) {
    if (!services || services.length === 0) return;

    const pyGen = getPyGenerator();
    let hasNewBlocks = false;

    services.forEach(s => {
        const thingId = s.thing || s.rpi_id || 'RPi_1';
        const serviceName = s.name;
        const blockType = `rpi_${serviceName.toLowerCase()}`;

        if (!registeredBlockTypes.has(blockType)) {
            registeredBlockTypes.add(blockType);
            hasNewBlocks = true;

            const isSensor = (s.type === 'Sensor' || (s.return && s.return !== 'void') || /read|get|distance|sensor/i.test(serviceName));

            if (isSensor) {
                // BLOCCO VALORE (Sensore)
                const def = {
                    "type": blockType,
                    "message0": `${thingId}.${serviceName}()`,
                    "output": "Number",
                    "colour": 210,
                    "tooltip": `Calls ${serviceName} on ${thingId} and returns value.`
                };
                defineBlock(def);

                if (pyGen) {
                    const fn = function() {
                        return [`${thingId}.${serviceName}()`, 0];
                    };
                    pyGen.forBlock ? (pyGen.forBlock[blockType] = fn) : (pyGen[blockType] = fn);
                }
            } else {
                // BLOCCO ISTRUZIONE (Attuatore)
                if (serviceName.includes('Set_LEDs') || serviceName.includes('SetLEDs')) {
                    const def = {
                        "type": blockType,
                        "message0": `${thingId}.Set_LEDs( Red: %1 Yellow: %2 Green: %3 )`,
                        "args0": [
                            { "type": "field_dropdown", "name": "RED", "options": [["ON", "1"], ["OFF", "0"]] },
                            { "type": "field_dropdown", "name": "YELLOW", "options": [["ON", "1"], ["OFF", "0"]] },
                            { "type": "field_dropdown", "name": "GREEN", "options": [["ON", "1"], ["OFF", "0"]] }
                        ],
                        "previousStatement": null,
                        "nextStatement": null,
                        "colour": 120,
                        "tooltip": "Sets states for all 3 LEDs simultaneously."
                    };
                    defineBlock(def);

                    if (pyGen) {
                        const fn = function(block) {
                            const r = block.getFieldValue('RED');
                            const y = block.getFieldValue('YELLOW');
                            const g = block.getFieldValue('GREEN');
                            return `${thingId}.Set_LEDs(${r}, ${y}, ${g})\n`;
                        };
                        pyGen.forBlock ? (pyGen.forBlock[blockType] = fn) : (pyGen[blockType] = fn);
                    }
                } else if (serviceName.includes('LED') && !serviceName.includes('Turn_Off')) {
                    const def = {
                        "type": blockType,
                        "message0": `${thingId}.${serviceName}( state: %1 )`,
                        "args0": [
                            {
                                "type": "field_dropdown",
                                "name": "STATE",
                                "options": [["ON (1)", "1"], ["OFF (0)", "0"]]
                            }
                        ],
                        "previousStatement": null,
                        "nextStatement": null,
                        "colour": 120,
                        "tooltip": `Actuates ${serviceName}`
                    };
                    defineBlock(def);

                    if (pyGen) {
                        const fn = function(block) {
                            const state = block.getFieldValue('STATE');
                            return `${thingId}.${serviceName}(${state})\n`;
                        };
                        pyGen.forBlock ? (pyGen.forBlock[blockType] = fn) : (pyGen[blockType] = fn);
                    }
                } else {
                    const def = {
                        "type": blockType,
                        "message0": `${thingId}.${serviceName}()`,
                        "previousStatement": null,
                        "nextStatement": null,
                        "colour": 120,
                        "tooltip": `Executes action ${serviceName}`
                    };
                    defineBlock(def);

                    if (pyGen) {
                        const fn = function() {
                            return `${thingId}.${serviceName}()\n`;
                        };
                        pyGen.forBlock ? (pyGen.forBlock[blockType] = fn) : (pyGen[blockType] = fn);
                    }
                }
            }
        }
    });

    if (hasNewBlocks) {
        updateToolbox();
    }
}

function defineBlock(def) {
    if (Blockly.common && Blockly.common.defineBlocksWithJsonArray) {
        Blockly.common.defineBlocksWithJsonArray([def]);
    } else if (Blockly.defineBlocksWithJsonArray) {
        Blockly.defineBlocksWithJsonArray([def]);
    } else {
        Blockly.Blocks[def.type] = {
            init: function() {
                this.jsonInit(def);
            }
        };
    }
}

function updateToolbox() {
    const sensorBlocks = [];
    const actuatorBlocks = [];

    discoveredServices.forEach(s => {
        const blockType = `rpi_${s.name.toLowerCase()}`;
        const isSensor = (s.type === 'Sensor' || (s.return && s.return !== 'void') || /read|get|distance|sensor/i.test(s.name));

        if (isSensor) {
            sensorBlocks.push({ "kind": "block", "type": blockType });
        } else {
            actuatorBlocks.push({ "kind": "block", "type": blockType });
        }
    });

    const updatedToolbox = {
        "kind": "categoryToolbox",
        "contents": [
            {
                "kind": "category",
                "name": "Sensors (RPi)",
                "colour": "210",
                "contents": sensorBlocks
            },
            {
                "kind": "category",
                "name": "Actuators (RPi)",
                "colour": "120",
                "contents": actuatorBlocks
            },
            {
                "kind": "category",
                "name": "Logic",
                "colour": "210",
                "contents": [
                    { "kind": "block", "type": "controls_if" },
                    { "kind": "block", "type": "logic_compare" },
                    { "kind": "block", "type": "logic_operation" },
                    { "kind": "block", "type": "logic_boolean" }
                ]
            },
            {
                "kind": "category",
                "name": "Loops",
                "colour": "120",
                "contents": [
                    { "kind": "block", "type": "controls_repeat_ext" },
                    { "kind": "block", "type": "controls_whileUntil" }
                ]
            },
            {
                "kind": "category",
                "name": "Math",
                "colour": "230",
                "contents": [
                    { "kind": "block", "type": "math_number" }
                ]
            }
        ]
    };

    workspace.updateToolbox(updatedToolbox);
}

function fetchServices() {
    fetch('/api/services')
        .then(res => res.json())
        .then(data => {
            const tbody = document.getElementById('services-body');
            const services = data.services || [];
            discoveredServices = services;

            if (services.length === 0) {
                tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; color:#777; padding:16px;">Scanning for Atlas tweets in smart space VSS... Waiting for RPi to announce services.</td></tr>';
                return;
            }

            tbody.innerHTML = services.map(s => `
                <tr>
                    <td><b>${s.thing || s.rpi_id || 'RPi_1'}</b></td>
                    <td>${s.entity || 'General'}</td>
                    <td><b>${s.name}</b></td>
                    <td><span style="color: ${s.type === 'Sensor' ? '#0056b3' : '#28a745'}; font-weight:bold;">${s.type || 'Action'}</span></td>
                    <td>${s.inputs !== undefined ? s.inputs : s.num_inputs || 0}</td>
                    <td><code>${s.return || 'void'}</code></td>
                </tr>
            `).join('');

            registerDynamicBlocks(services);
        })
        .catch(err => console.warn('Error fetching services:', err));
}

function getGeneratedCode() {
    const pyGen = getPyGenerator();
    if (!pyGen || !workspace) return "";
    return pyGen.workspaceToCode(workspace).trim();
}

function updateCodePreview() {
    const code = getGeneratedCode();
    const previewEl = document.getElementById('code-preview');
    if (code) {
        previewEl.textContent = code;
    } else {
        previewEl.textContent = "# Drag blocks above to see the generated Python code...";
    }
}

// -------------------------------------------------------------
// 5. APP MANAGER LOGIC (Requirement 4)
// -------------------------------------------------------------

// Visualizzazione e navigazione viste
function showManagerView() {
    document.getElementById('apps-manager-view').style.display = 'block';
    document.getElementById('apps-editor-view').style.display = 'none';
    fetchSavedApps();
}

function showEditorView() {
    document.getElementById('apps-manager-view').style.display = 'none';
    document.getElementById('apps-editor-view').style.display = 'block';
    if (workspace) {
        setTimeout(() => Blockly.svgResize(workspace), 50);
    }
}

// Avvio di una nuova applicazione
function startNewApp() {
    currentApp = {
        filename: null,
        name: "New App"
    };
    if (workspace) {
        workspace.clear();
    }
    document.getElementById('current-app-name').textContent = "New App";
    document.getElementById('current-app-file').textContent = "(unsaved)";
    showEditorView();
}

// Scansione e caricamento delle app salvate
function fetchSavedApps() {
    fetch('/api/apps')
        .then(res => res.json())
        .then(data => {
            const tbody = document.getElementById('saved-apps-body');
            const apps = data.apps || [];

            if (apps.length === 0) {
                tbody.innerHTML = '<tr><td colspan="4" style="text-align:center; color:#777; padding:16px;">No saved applications found in Atlas working directory. Click "Start New App" or "Upload App (.iot)".</td></tr>';
                return;
            }

            tbody.innerHTML = apps.map(app => `
                <tr data-file="${app.filename}">
                    <td><strong>${escapeHtml(app.name)}</strong></td>
                    <td><code>${escapeHtml(app.filename)}</code></td>
                    <td style="font-size:12px; color:#555;">${app.updated_at}</td>
                    <td>
                        <button class="btn-sm btn-primary" onclick="openAppEditor('${escapeHtml(app.filename)}')">Edit / Inspect</button>
                        <button class="btn-sm btn-success" onclick="activateApp('${escapeHtml(app.filename)}')">Activate</button>
                        <button class="btn-sm btn-danger" onclick="deleteApp('${escapeHtml(app.filename)}')">Delete</button>
                    </td>
                </tr>
            `).join('');

            // Supporto doppio click sulla riga per aprire l'editor (specificato nel Requisito 4)
            tbody.querySelectorAll('tr').forEach(tr => {
                tr.addEventListener('dblclick', () => {
                    const fname = tr.getAttribute('data-file');
                    if (fname) openAppEditor(fname);
                });
            });
        })
        .catch(err => console.warn('Error fetching saved apps:', err));
}

// Carica un'app nell'editor da file locale
function openAppEditor(filename) {
    fetch(`/api/apps/load?file=${encodeURIComponent(filename)}`)
        .then(res => res.json())
        .then(data => {
            if (data.error) {
                alert(`Error loading app: ${data.error}`);
                return;
            }

            currentApp = {
                filename: data.filename || filename,
                name: data.name || filename.replace(/\.iot$/i, '')
            };

            document.getElementById('current-app-name').textContent = currentApp.name;
            document.getElementById('current-app-file').textContent = `(${currentApp.filename})`;

            if (workspace) {
                workspace.clear();
                if (data.blockly_state && Object.keys(data.blockly_state).length > 0) {
                    Blockly.serialization.workspaces.load(data.blockly_state, workspace);
                }
            }

            showEditorView();
            document.getElementById('log-output').textContent = `Loaded application "${currentApp.name}" (${currentApp.filename}) into editor.`;
        })
        .catch(err => {
            alert(`Error reading application file: ${err.message}`);
        });
}

// SAVE APP & FINALIZE APP (Requirements 2, 3 e 4)
function saveApp(isFinalize = false) {
    if (!workspace) return;

    let filename = currentApp.filename;
    let name = currentApp.name;

    // Se è una nuova app non ancora salvata, chiedi il nome allo sviluppatore
    if (!filename) {
        const inputName = prompt("Enter App Name (extension .iot will be automatically assigned):", "MyIoTApp");
        if (!inputName || inputName.trim() === "") return;

        let clean = inputName.trim();
        // Regola estensione dal PDF: se l'utente inserisce "name.ext", diventa "name.ext.iot"
        if (!clean.endsWith('.iot')) {
            filename = clean + '.iot';
        } else {
            filename = clean;
        }

        name = filename.endsWith('.iot') ? filename.slice(0, -4) : filename;
        currentApp.filename = filename;
        currentApp.name = name;
    }

    const blocklyState = Blockly.serialization.workspaces.save(workspace);
    const code = getGeneratedCode();

    const payload = {
        name: name,
        filename: filename,
        blockly_state: blocklyState,
        code: code
    };

    fetch('/api/apps/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
    })
    .then(res => res.json())
    .then(data => {
        document.getElementById('current-app-name').textContent = data.name;
        document.getElementById('current-app-file').textContent = `(${data.filename})`;
        document.getElementById('log-output').textContent = `[App Manager] App successfully saved into ${data.filename}`;

        if (isFinalize) {
            alert(`IoT App "${data.name}" finalized and saved on machine!`);
            showManagerView();
        }
    })
    .catch(err => {
        alert(`Error saving app: ${err.message}`);
    });
}

// UPLOAD APP (Caricamento di file .iot da disco - Requisito 4)
function handleAppFileUpload(e) {
    const file = e.target.files[0];
    if (!file) return;

    // Vincolo fondamentale: accetta SOLO file con estensione .iot
    if (!file.name.toLowerCase().endsWith('.iot')) {
        alert("Invalid file type: you can ONLY upload Atlas IoT application files (.iot)!");
        e.target.value = "";
        return;
    }

    const reader = new FileReader();
    reader.onload = function(evt) {
        try {
            const content = JSON.parse(evt.target.result);
            if (!content.filename) {
                content.filename = file.name;
            }
            if (!content.name) {
                content.name = file.name.replace(/\.iot$/i, '');
            }

            // Invia al server per salvarlo nella working directory
            fetch('/api/apps/upload', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(content)
            })
            .then(res => res.json())
            .then(data => {
                alert(`App "${data.name}" successfully uploaded and saved into Atlas working directory!`);
                openAppEditor(data.filename);
            })
            .catch(err => {
                alert(`Error uploading app to server: ${err.message}`);
            });

        } catch (err) {
            alert(`Error parsing .iot file: ${err.message}. Ensure the file contains valid JSON.`);
        }
    };
    reader.readAsText(file);
    e.target.value = "";
}

// ACTIVATE APP (Ciclo di vita esecuzione - Requisito 4)
function activateApp(filename) {
    fetch('/api/apps/activate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename })
    })
    .then(res => res.json())
    .then(data => {
        if (data.error) {
            alert(`Activation error: ${data.error}`);
            return;
        }
        document.getElementById('log-output').textContent = `[Lifecycle] Activated application "${data.app.name}" (${filename}) at ${data.app.start_time}`;
        fetchAppStatus();
    })
    .catch(err => alert(`Activation failed: ${err.message}`));
}

// STOP APP (Requisito 4)
function stopApp(filename) {
    fetch('/api/apps/stop', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename })
    })
    .then(res => res.json())
    .then(data => {
        if (data.error) {
            alert(data.error);
            return;
        }
        document.getElementById('log-output').textContent = `[Lifecycle] Stopped application "${filename}". Services cleaned up.`;
        document.getElementById('led-display').textContent = 'ALL OFF';
        fetchAppStatus();
    })
    .catch(err => alert(`Stop failed: ${err.message}`));
}

// DELETE APP (Requisito 4)
function deleteApp(filename) {
    if (!confirm(`Are you sure you want to permanently delete "${filename}" from IDE and local storage?`)) {
        return;
    }

    fetch('/api/apps/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename })
    })
    .then(res => res.json())
    .then(data => {
        if (data.error) {
            alert(`Delete error: ${data.error}`);
            return;
        }
        fetchSavedApps();
        fetchAppStatus();
        document.getElementById('log-output').textContent = `[App Manager] Deleted "${filename}" from local storage.`;
    })
    .catch(err => alert(`Delete failed: ${err.message}`));
}

// STATO DELLO STATUS PANEL IN BASSO (Requisito 4)
function fetchAppStatus() {
    fetch('/api/apps/status')
        .then(res => res.json())
        .then(data => {
            const tbody = document.getElementById('status-panel-body');
            const apps = data.running_apps || [];

            if (apps.length === 0) {
                tbody.innerHTML = '<tr><td colspan="5" style="text-align:center; color:#777; padding: 10px;">No applications activated yet.</td></tr>';
                return;
            }

            tbody.innerHTML = apps.map(app => {
                let badgeClass = 'badge-stopped';
                if (app.status === 'active') badgeClass = 'badge-active';
                else if (app.status === 'completed') badgeClass = 'badge-completed';

                let actionBtn = '';
                if (app.status === 'active') {
                    actionBtn = `<button class="btn-sm btn-danger" onclick="stopApp('${escapeHtml(app.filename)}')">STOP</button>`;
                } else {
                    actionBtn = `<span style="color:#888; font-size:11px;">--</span>`;
                }

                return `
                    <tr>
                        <td><strong>${escapeHtml(app.name)}</strong></td>
                        <td><code>${escapeHtml(app.filename)}</code></td>
                        <td>${app.start_time}</td>
                        <td><span class="badge ${badgeClass}">${app.status}</span></td>
                        <td>${actionBtn}</td>
                    </tr>
                `;
            }).join('');
        })
        .catch(err => console.warn('Status panel fetch warning:', err));
}

// -------------------------------------------------------------
// 6. ESECUZIONE LIVE DEL CODICE DALL'EDITOR
// -------------------------------------------------------------
function runCode() {
    const code = getGeneratedCode();

    if (!code) {
        document.getElementById('log-output').textContent = "[ERROR] Workspace is empty. Drag some blocks into the editor.";
        if (loopTimer) {
            clearInterval(loopTimer);
            loopTimer = null;
            document.getElementById('btn-loop').textContent = 'Start Loop';
        }
        return;
    }

    fetch('/api/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code })
    })
    .then(res => res.json())
    .then(data => {
        if (data.sensor_value !== null && data.sensor_value !== undefined && data.sensor_value >= 0) {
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
        loopTimer = setInterval(runCode, 600);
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
    fetch('/api/turn_off')
        .then(res => res.json())
        .then(data => {
            document.getElementById('led-display').textContent = 'ALL OFF';
            document.getElementById('log-output').textContent = 'Atlas: Turned off all LEDs.';
        })
        .catch(err => {
            document.getElementById('log-output').textContent = 'Error: ' + err.message;
        });
}

function clearBlocks() {
    if (workspace) {
        workspace.clear();
        updateCodePreview();
        document.getElementById('log-output').textContent = 'Workspace cleared.';
    }
}

function escapeHtml(str) {
    if (!str) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}
