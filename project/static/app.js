let workspace = null;
let loopTimer = null;
let loopRunning = false;
let currentExecPromise = null;
const registeredBlockTypes = new Set();
let discoveredServices = [];

// Stato dell'applicazione aperta nell'editor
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
    fetchThings();
    fetchServices();
    fetchSavedApps();
    fetchAppStatus();
    fetchTelemetry();

    // Polling periodico per cose, servizi, telemetria e stato esecuzione app
    setInterval(fetchServices, 3000);
    setInterval(fetchThings, 5000);
    setInterval(fetchTelemetry, 2000);
    setInterval(fetchAppStatus, 2000);

    // Controlli App Manager (Requirement 4)
    document.getElementById('btn-start-new-app').addEventListener('click', startNewApp);
    document.getElementById('btn-trigger-upload').addEventListener('click', () => {
        document.getElementById('app-file-input').click();
    });
    document.getElementById('app-file-input').addEventListener('change', handleAppFileUpload);
    document.getElementById('btn-back-to-apps').addEventListener('click', showManagerView);

    // Scan / Refresh buttons
    const btnScanThings = document.getElementById('btn-scan-things');
    if (btnScanThings) btnScanThings.addEventListener('click', triggerScan);
    const btnScanServices = document.getElementById('btn-scan-services');
    if (btnScanServices) btnScanServices.addEventListener('click', triggerScan);

    // Controlli Editor (Requirements 2 e 3)
    document.getElementById('btn-save-app').addEventListener('click', () => saveApp(false));
    document.getElementById('btn-finalize-app').addEventListener('click', () => saveApp(true));
    document.getElementById('btn-run').addEventListener('click', runCode);
    document.getElementById('btn-loop').addEventListener('click', toggleLoop);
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

            if (targetId === 'tab-things') {
                fetchThings();
            } else if (targetId === 'tab-services') {
                fetchServices();
            } else if (targetId === 'tab-apps') {
                fetchSavedApps();
                fetchAppStatus();
                fetchTelemetry();
                if (workspace) {
                    setTimeout(() => Blockly.svgResize(workspace), 50);
                }
            }
        });
    });
}

// -------------------------------------------------------------
// 2. RECUPERO METADATI SPACE & SCAN TRIGGER
// -------------------------------------------------------------
function triggerScan() {
    fetchMeta();
    fetchThings();
    fetchServices();
}

function fetchThings() {
    fetch('/api/things')
        .then(res => res.json())
        .then(data => {
            const tbody = document.getElementById('things-body');
            if (!tbody) return;
            const things = data.things || [];
            if (things.length === 0) {
                tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; color:#777; padding:16px;">Scanning for Atlas Things in smart space VSS...</td></tr>';
                return;
            }
            tbody.innerHTML = things.map(t => {
                const entitiesStr = (t.entities && t.entities.length > 0)
                    ? t.entities.map(e => `${e.name || e.id} (${e.id})`).join(', ')
                    : '--';
                return `
                    <tr>
                        <td><b>${escapeHtml(t.thing_id)}</b></td>
                        <td>${escapeHtml(t.name)}</td>
                        <td><code>${escapeHtml(t.ip || '--')}</code></td>
                        <td><span class="meta-badge">${escapeHtml(t.space || 'VSS')}</span></td>
                        <td>${escapeHtml(entitiesStr)}</td>
                        <td><span class="badge badge-active">Connected</span></td>
                    </tr>
                `;
            }).join('');
        })
        .catch(err => console.warn('Error fetching things:', err));
}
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

            const isSensor = (s.type === 'Sensor' || (s.return && s.return !== 'void') || /read|get|distance|sensor|temp|measure/i.test(serviceName));

            if (isSensor) {
                // BLOCCO VALORE (Sensore generico)
                const def = {
                    "type": blockType,
                    "message0": `${thingId}.${serviceName}()`,
                    "output": "Number",
                    "colour": 210,
                    "tooltip": `Calls ${serviceName} on ${thingId} and returns reading.`
                };
                defineBlock(def);

                if (pyGen) {
                    const fn = function() {
                        return [`${thingId}.${serviceName}()`, 0];
                    };
                    pyGen.forBlock ? (pyGen.forBlock[blockType] = fn) : (pyGen[blockType] = fn);
                }
            } else {
                // BLOCCO ISTRUZIONE (Attuatore generico)
                const numInputs = s.inputs !== undefined ? s.inputs : (s.num_inputs || 0);

                if (numInputs === 0) {
                    // Azione senza argomenti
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
                } else if (numInputs === 1) {
                    // Attuatore con singolo parametro di stato (es. 1 o 0)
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
                    // Attuatore multi-parametro (es. Set_LEDs con 3 parametri)
                    const args = [];
                    let msg = `${thingId}.${serviceName}(`;
                    for (let i = 0; i < numInputs; i++) {
                        args.push({ "type": "field_number", "name": `PARAM_${i}`, "value": 0 });
                        msg += ` p${i + 1}: %${i + 1}`;
                        if (i < numInputs - 1) msg += ",";
                    }
                    msg += " )";

                    const def = {
                        "type": blockType,
                        "message0": msg,
                        "args0": args,
                        "previousStatement": null,
                        "nextStatement": null,
                        "colour": 120
                    };
                    defineBlock(def);

                    if (pyGen) {
                        const fn = function(block) {
                            const vals = [];
                            for (let i = 0; i < numInputs; i++) {
                                vals.push(block.getFieldValue(`PARAM_${i}`));
                            }
                            return `${thingId}.${serviceName}(${vals.join(', ')})\n`;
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
        const isSensor = (s.type === 'Sensor' || (s.return && s.return !== 'void') || /read|get|distance|sensor|temp|measure/i.test(s.name));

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
// 5. TELEMETRIA GENERICA E DINAMICA (Slegata da un device specifico)
// -------------------------------------------------------------
function fetchTelemetry() {
    fetch('/api/telemetry')
        .then(res => res.json())
        .then(telemetry => {
            renderTelemetry(telemetry);
        })
        .catch(err => console.warn('Telemetry fetch error:', err));
}

function renderTelemetry(telemetry) {
    const container = document.getElementById('telemetry-display');
    if (!container) return;

    const sensors = (telemetry && telemetry.sensors) ? Object.values(telemetry.sensors) : [];
    const actuators = (telemetry && telemetry.actuators) ? Object.values(telemetry.actuators) : [];

    if (sensors.length === 0 && actuators.length === 0) {
        container.innerHTML = '<div style="color: #777; font-size: 13px;">Waiting for sensor readings or actuator commands...</div>';
        return;
    }

    let html = '';

    // Renderizza schede sensori dinamiche
    sensors.forEach(s => {
        let valDisplay = s.value;
        if (typeof valDisplay === 'number') {
            valDisplay = valDisplay.toFixed(1);
        }
        html += `
            <div class="telemetry-card sensor">
                <div class="telemetry-card-type">📡 Sensor</div>
                <div class="telemetry-card-name">${escapeHtml(s.service)}</div>
                <div class="telemetry-card-val">${escapeHtml(String(valDisplay))}</div>
                <div class="telemetry-card-meta">${escapeHtml(s.thing)} • ${s.updated_at}</div>
            </div>
        `;
    });

    // Renderizza schede attuatori dinamiche
    actuators.forEach(a => {
        let stateStr = formatActuatorState(a.state);
        html += `
            <div class="telemetry-card actuator">
                <div class="telemetry-card-type">💡 Actuator</div>
                <div class="telemetry-card-name">${escapeHtml(a.service)}</div>
                <div class="telemetry-card-val actuator-val">${escapeHtml(stateStr)}</div>
                <div class="telemetry-card-meta">${escapeHtml(a.thing)} • ${a.updated_at}</div>
            </div>
        `;
    });

    container.innerHTML = html;
}

function formatActuatorState(state) {
    if (state === 1 || state === "1") return "ON (1)";
    if (state === 0 || state === "0") return "OFF (0)";
    if (Array.isArray(state)) return `[ ${state.join(', ')} ]`;
    if (state === undefined || state === null) return "Triggered";
    return String(state);
}

// -------------------------------------------------------------
// 6. APP MANAGER LOGIC (Requirement 4)
// -------------------------------------------------------------
function showManagerView() {
    if (loopRunning) {
        stopEditorLoop(true);
    }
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

            tbody.querySelectorAll('tr').forEach(tr => {
                tr.addEventListener('dblclick', () => {
                    const fname = tr.getAttribute('data-file');
                    if (fname) openAppEditor(fname);
                });
            });
        })
        .catch(err => console.warn('Error fetching saved apps:', err));
}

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

function saveApp(isFinalize = false) {
    if (!workspace) return;

    let filename = currentApp.filename;
    let name = currentApp.name;

    if (!filename) {
        const inputName = prompt("Enter App Name (extension .iot will be automatically assigned):", "MyIoTApp");
        if (!inputName || inputName.trim() === "") return;

        let clean = inputName.trim();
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

function handleAppFileUpload(e) {
    const file = e.target.files[0];
    if (!file) return;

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
        fetchAppStatus();
        fetchTelemetry();
    })
    .catch(err => alert(`Stop failed: ${err.message}`));
}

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
// 7. ESECUZIONE LIVE DEL CODICE DALL'EDITOR
// -------------------------------------------------------------
function runCode() {
    const code = getGeneratedCode();

    if (!code) {
        document.getElementById('log-output').textContent = "[ERROR] Workspace is empty. Drag some blocks into the editor.";
        if (loopRunning) {
            stopEditorLoop(false);
        }
        return Promise.resolve();
    }

    currentExecPromise = fetch('/api/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code })
    })
    .then(res => res.json())
    .then(data => {
        if (data.telemetry) {
            renderTelemetry(data.telemetry);
        }
        if (data.logs) {
            document.getElementById('log-output').textContent = data.logs.join('\n');
        }
    })
    .catch(err => {
        document.getElementById('log-output').textContent = 'Error: ' + err.message;
    })
    .finally(() => {
        currentExecPromise = null;
    });

    return currentExecPromise;
}

function scheduleLoopTick() {
    if (!loopRunning) return;
    runCode().then(() => {
        if (loopRunning) {
            loopTimer = setTimeout(scheduleLoopTick, 600);
        }
    });
}

function stopEditorLoop(cleanup = true) {
    loopRunning = false;
    if (loopTimer) {
        clearTimeout(loopTimer);
        loopTimer = null;
    }
    const btn = document.getElementById('btn-loop');
    if (btn) btn.textContent = 'Start Loop';

    if (cleanup) {
        const pending = currentExecPromise || Promise.resolve();
        pending.finally(() => {
            fetch('/api/stop_loop', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({})
            })
            .then(res => res.json())
            .then(data => {
                if (data.telemetry) renderTelemetry(data.telemetry);
                document.getElementById('log-output').textContent = '[Loop Stopped] Execution stopped and active actuators reset.';
            })
            .catch(err => console.warn('Cleanup error:', err));
        });
    }
}

function toggleLoop() {
    const btn = document.getElementById('btn-loop');
    if (loopRunning) {
        stopEditorLoop(true);
    } else {
        loopRunning = true;
        btn.textContent = 'Stop Loop';
        scheduleLoopTick();
    }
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
