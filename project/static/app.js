let workspace = null;
let loopTimer = null;
const registeredBlockTypes = new Set();
let discoveredServices = [];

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
    setInterval(fetchServices, 3000);

    // Controlli esecuzione
    document.getElementById('btn-run').addEventListener('click', runCode);
    document.getElementById('btn-loop').addEventListener('click', toggleLoop);
    document.getElementById('btn-stop').addEventListener('click', turnOffLeds);
    document.getElementById('btn-clear').addEventListener('click', clearBlocks);
    
    const simBtn = document.getElementById('btn-simulate');
    if (simBtn) {
        simBtn.addEventListener('click', () => {
            fetch('/api/simulate_discovery', { method: 'POST' })
                .then(res => res.json())
                .then(() => fetchServices());
        });
    }
});

// 1. Gestione Tab (Requisito 2 del PDF)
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

            // Quando si torna alla tab Apps, ridimensiona Blockly
            if (targetId === 'tab-apps' && workspace) {
                setTimeout(() => Blockly.svgResize(workspace), 50);
            }
        });
    });
}

// 2. Recupero Metadati Space (Req 2)
function fetchMeta() {
    fetch('/api/meta')
        .then(res => res.json())
        .then(meta => {
            if (meta.space) document.getElementById('meta-space').textContent = meta.space;
            if (meta.edge_ip) document.getElementById('meta-edge').textContent = `${meta.edge_ip}:${meta.port}`;
            if (meta.rpi_ip) document.getElementById('meta-rpi').textContent = `${meta.rpi_ip}:${meta.atlas_port}`;
        })
        .catch(err => console.warn('Meta fetch warning:', err));
}

// 3. Inizializzazione Blockly
function initBlockly() {
    const initialToolbox = {
        "kind": "categoryToolbox",
        "contents": [
            {
                "kind": "category",
                "name": "Sensors",
                "colour": "210",
                "contents": []
            },
            {
                "kind": "category",
                "name": "Actuators",
                "colour": "120",
                "contents": []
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

    // Aggiornamento live dell'anteprima del codice ad ogni modifica dei blocchi
    workspace.addChangeListener(() => {
        updateCodePreview();
    });
}

// 4. Registrazione DINAMICA dei blocchi per i servizi scoperti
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
                // BLOCCO SENSORE (Restituisce un valore numerico - si incastra nei confronti)
                const def = {
                    "type": blockType,
                    "message0": `${thingId}.${serviceName}()`,
                    "output": "Number",
                    "colour": 210,
                    "tooltip": `Calls ${serviceName} on ${thingId} and returns distance/value.`
                };
                defineBlock(def);

                if (pyGen) {
                    const fn = function() {
                        return [`${thingId}.${serviceName}()`, 0];
                    };
                    pyGen.forBlock ? (pyGen.forBlock[blockType] = fn) : (pyGen[blockType] = fn);
                }
            } else {
                // BLOCCO ATTUATORE (Istruzione con incastro verticale sopra e sotto)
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
                    // Singolo LED con parametro state (1 o 0)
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
                    // Azione generica senza parametri (es. Turn_Off_LEDs, Boot_Diagnostics)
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

// 5. Ricostruzione dinamica della Toolbox con i nuovi blocchi scoperti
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

// 6. Fetch dei servizi da Atlas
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

            // Registra dinamicamente i blocchi in Blockly
            registerDynamicBlocks(services);
        })
        .catch(err => console.warn('Error fetching services:', err));
}

// 7. Generazione codice da Blockly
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
        previewEl.textContent = "# Drag blocks above to see the generated code...";
    }
}

// 8. Esecuzione codice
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
    fetch('/api/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: 'RPi_1.Turn_Off_LEDs()' })
    })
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
