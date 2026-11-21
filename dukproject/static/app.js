let workspace = null;
let editorPollTimer = null;
let lastServicesSig = "";
let discoveredServices = [];
let discoveredRelationships = [];

// Stato dell'applicazione aperta nell'editor
let currentApp = {
    filename: null,
    name: "New App"
};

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
    fetchRelationships();
    fetchSavedApps();
    fetchAppStatus();
    fetchTelemetry();

    // Polling periodico per heartbeat, servizi, device status e stato app
    setInterval(fetchServices, 2500);
    setInterval(() => { fetchThings(); fetchMeta(); }, 3000);
    setInterval(fetchTelemetry, 1500);
    setInterval(fetchAppStatus, 1500);
    setInterval(fetchRelationships, 2500);

    // Controlli App Manager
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

    // Controlli Editor (senza Start Loop)
    document.getElementById('btn-save-app').addEventListener('click', () => saveApp(false));
    document.getElementById('btn-finalize-app').addEventListener('click', () => saveApp(true));
    document.getElementById('btn-run').addEventListener('click', runCode);
    document.getElementById('btn-stop').addEventListener('click', stopEditorRun);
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
                fetchMeta();
            } else if (targetId === 'tab-services') {
                fetchServices();
            } else if (targetId === 'tab-relationships') {
                fetchRelationships();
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
// 2. RECUPERO METADATI SPACE & THINGS HEARTBEAT
// -------------------------------------------------------------
function triggerScan() {
    fetchMeta();
    fetchThings();
    fetchServices();
    fetchRelationships();
    fetchTelemetry();
}

function fetchRelationships() {
    fetch('/api/relationships')
        .then(res => res.json())
        .then(data => {
            const rels = data.relationships || [];
            discoveredRelationships = rels;

            const container = document.getElementById('relationships-container');
            if (container) {
                if (rels.length === 0) {
                    container.innerHTML = `<div class="placeholder-box"><strong>Relationships Explorer</strong><br>No explicit inter-service relationships announced yet. Compose logic in the Blockly Editor under the Apps tab.</div>`;
                } else {
                    container.innerHTML = rels.map(r => {
                        const isCond = r.kind === 'condition';
                        const kindLabel = isCond ? 'Condition' : 'Order';
                        const statusBadge = r.ready
                            ? `<span class="badge badge-active">Ready</span>`
                            : `<span class="badge badge-offline">Unavailable</span>`;
                        const fsClass = r.fs_available ? '' : ' missing';
                        const ssClass = r.ss_available ? '' : ' missing';
                        const arrowLabel = r.type || kindLabel.toLowerCase();
                        return `
                            <div class="rel-card ${r.ready ? '' : 'unavailable'}">
                                <div class="rel-card-header">
                                    <div>
                                        <span class="rel-badge-kind ${r.kind}">${kindLabel}</span>
                                        <strong>${escapeHtml(r.name)}</strong>
                                        <span style="color:#666; font-size:12px;">(${escapeHtml(r.thing)})</span>
                                    </div>
                                    ${statusBadge}
                                </div>
                                <div class="rel-flow">
                                    <span class="rel-node${fsClass}">${escapeHtml(r.fs_thing)}.${escapeHtml(r.fs_name)}</span>
                                    <span class="rel-arrow">──(${escapeHtml(arrowLabel)})──▶</span>
                                    <span class="rel-node${ssClass}">${escapeHtml(r.ss_thing)}.${escapeHtml(r.ss_name)}</span>
                                </div>
                                ${r.description ? `<div class="rel-desc">${escapeHtml(r.description)}</div>` : ''}
                            </div>
                        `;
                    }).join('');
                }
            }

            syncDynamicBlocks();
        })
        .catch(err => console.warn('Error fetching relationships:', err));
}

function fetchThings() {
    fetch('/api/things')
        .then(res => res.json())
        .then(data => {
            const tbody = document.getElementById('things-body');
            if (!tbody) return;
            const things = data.things || [];
            if (things.length === 0) {
                tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; color:#777; padding:16px;">Scanning Smart Space for Atlas Things...</td></tr>';
                return;
            }
            tbody.innerHTML = things.map(t => {
                const entitiesStr = (t.entities && t.entities.length > 0)
                    ? t.entities.map(e => `${e.name || e.id} (${e.id})`).join(', ')
                    : '--';
                const isOffline = t.status === 'offline';
                const badgeClass = isOffline ? 'badge-offline' : 'badge-active';
                const statusLabel = isOffline ? 'Offline' : 'Online';
                const cycleInfo = t.observed_cycle ? ` (cycle ~${t.observed_cycle}s)` : '';
                return `
                    <tr>
                        <td><b>${escapeHtml(t.thing_id)}</b></td>
                        <td>${escapeHtml(t.name)}</td>
                        <td><code>${escapeHtml(t.ip || '--')}:${escapeHtml(t.port || '')}</code></td>
                        <td><span class="meta-badge">${escapeHtml(t.space || '--')}</span></td>
                        <td>${escapeHtml(entitiesStr)}</td>
                        <td style="font-size:12px; color:#555;">${escapeHtml(t.last_seen_ago || '--')}${escapeHtml(cycleInfo)}</td>
                        <td><span class="badge ${badgeClass}">${statusLabel}</span></td>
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
            const thingsEl = document.getElementById('meta-things');
            if (thingsEl && meta.things_count !== undefined) thingsEl.textContent = String(meta.things_count);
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
            { "kind": "category", "name": "Sensors", "colour": "210", "contents": [] },
            { "kind": "category", "name": "Actuators", "colour": "120", "contents": [] },
            { "kind": "category", "name": "Relationships", "colour": "290", "contents": [] },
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
// 4. GENERAZIONE DINAMICA BLOCCHI (100% guidata da DDL Atlas)
// -------------------------------------------------------------
function sanitizePyIdent(raw) {
    let clean = String(raw || '').replace(/[^A-Za-z0-9_]/g, '_');
    if (!clean || /^[0-9]/.test(clean)) clean = '_' + clean;
    return clean;
}

function getServiceBlockType(s) {
    return `atlas_${sanitizePyIdent(s.thing)}_${sanitizePyIdent(s.name)}`.toLowerCase();
}

function getRelationshipBlockType(r) {
    return `atlas_rel_${sanitizePyIdent(r.thing)}_${sanitizePyIdent(r.name)}`.toLowerCase();
}

function isSensorService(s) {
    const t = String(s.atlas_type || s.type || '').trim().toLowerCase();
    const ret = String(s.return || 'void').trim().toLowerCase();
    return t === 'report' || t === 'sensor' || (ret !== '' && ret !== 'void' && ret !== 'null');
}

function _formatPyArg(val, ptype) {
    const pt = String(ptype || '').toLowerCase();
    const strVal = String(val === undefined || val === null ? '' : val);
    if (pt === 'string') return JSON.stringify(strVal);
    if (/^-?\d+(\.\d+)?$/.test(strVal.trim())) return strVal.trim();
    if (pt === 'int' || pt === 'float') return String(Number(strVal) || 0);
    return JSON.stringify(strVal);
}

function _buildFieldDef(i, ptype, options, prefix = 'PARAM') {
    const name = `${prefix}_${i}`;
    const pt = String(ptype || '').toLowerCase();
    const hasOpts = Array.isArray(options) && options.length > 0;
    const isBinaryOpts = hasOpts &&
        options.every(o => ['0', '1', 'true', 'false'].includes(String(o.value).toLowerCase()));

    if (pt === 'bool' || pt === 'boolean') {
        return {
            "type": "field_dropdown",
            "name": name,
            "options": [["0", "0"], ["1", "1"]]
        };
    }
    if (hasOpts && !isBinaryOpts) {
        return {
            "type": "field_dropdown",
            "name": name,
            "options": options.map(o => [String(o.label), String(o.value)])
        };
    }
    if (pt === 'string') {
        return { "type": "field_input", "name": name, "text": "" };
    }
    return { "type": "field_number", "name": name, "value": 0 };
}

function _buildServiceCallSpec(s, prefix) {
    const numInputs = s.inputs !== undefined ? s.inputs : (s.num_inputs || 0);
    const params = Array.isArray(s.params) ? s.params : [];
    const paramTypes = Array.isArray(s.param_types) ? s.param_types : [];
    const options = Array.isArray(s.options) ? s.options : [];
    const args = [];
    let text = `${s.thing}.${s.name}(`;
    for (let i = 0; i < numInputs; i++) {
        const pLabel = params[i] || `p${i + 1}`;
        const pType = paramTypes[i] || 'int';
        args.push(_buildFieldDef(i, pType, options, prefix));
        text += ` ${pLabel}: %${i + 1}`;
        if (i < numInputs - 1) text += ',';
    }
    text += numInputs > 0 ? ' )' : ')';
    return { text, args, numInputs, paramTypes };
}

function _buildCompareValueField(retType) {
    const rt = String(retType || '').toLowerCase();
    if (rt === 'bool' || rt === 'boolean') {
        return { "type": "field_dropdown", "name": "REL_VAL", "options": [["0", "0"], ["1", "1"]] };
    }
    if (rt === 'string') {
        return { "type": "field_input", "name": "REL_VAL", "text": "" };
    }
    return { "type": "field_number", "name": "REL_VAL", "value": 0 };
}

function _readCallArgs(block, s, prefix) {
    const numInputs = s.inputs !== undefined ? s.inputs : (s.num_inputs || 0);
    const paramTypes = Array.isArray(s.param_types) ? s.param_types : [];
    const callArgs = [];
    for (let i = 0; i < numInputs; i++) {
        const rawVal = block.getFieldValue(`${prefix}_${i}`);
        callArgs.push(_formatPyArg(rawVal, paramTypes[i] || 'int'));
    }
    return `${sanitizePyIdent(s.thing)}.${sanitizePyIdent(s.name)}(${callArgs.join(', ')})`;
}

function _buildTooltip(s, thingId, isSensor) {
    const parts = [];
    if (s.description) parts.push(s.description);
    if (s.app_category) parts.push(`[${s.app_category}]`);
    if (isSensor && s.output_label) {
        parts.push(`Output: ${s.output_label}${s.unit ? ` (${s.unit})` : ''}`);
    }
    return parts.length > 0 ? parts.join(' • ') : `${thingId}.${s.name}`;
}

function syncDynamicBlocks(services = discoveredServices, relationships = discoveredRelationships) {
    const svcMap = new Map(services.map(s => [`${s.thing}::${s.name}`, s]));
    const svcSig = services.map(s => [
        s.thing || '', s.entity || '', s.name, s.type || '', s.atlas_type || '',
        s.inputs !== undefined ? s.inputs : 0, (s.params || []).join(','),
        (s.param_types || []).join(','), s.return || 'void',
        s.output_label || '', s.unit || '', s.channel || '', s.role || '',
        JSON.stringify(s.options || []), s.app_category || '', s.description || ''
    ].join('|')).join(';');
    const relSig = relationships.map(r => [
        r.thing || '', r.name || '', r.kind || '', r.type || '',
        r.fs_thing || '', r.fs_name || '', r.ss_thing || '', r.ss_name || '',
        r.ready ? '1' : '0', r.description || ''
    ].join('|')).join(';');
    const sig = `${svcSig}##${relSig}`;

    if (sig === lastServicesSig) return;
    lastServicesSig = sig;

    const pyGen = getPyGenerator();

    services.forEach(s => {
        const thingId = s.thing;
        const pyThing = sanitizePyIdent(thingId);
        const pyService = sanitizePyIdent(s.name);
        if (!thingId || !s.name) return;

        const blockType = getServiceBlockType(s);
        const isSensor = isSensorService(s);
        const numInputs = s.inputs !== undefined ? s.inputs : (s.num_inputs || 0);
        const params = Array.isArray(s.params) ? s.params : [];
        const paramTypes = Array.isArray(s.param_types) ? s.param_types : [];
        const options = Array.isArray(s.options) ? s.options : [];

        const args = [];
        let msg = `${thingId}.${s.name}(`;
        for (let i = 0; i < numInputs; i++) {
            const pLabel = params[i] || `p${i + 1}`;
            const pType = paramTypes[i] || 'int';
            args.push(_buildFieldDef(i, pType, options));
            msg += ` ${pLabel}: %${i + 1}`;
            if (i < numInputs - 1) msg += ',';
        }
        msg += numInputs > 0 ? ' )' : ')';

        const blockDef = {
            "type": blockType,
            "message0": msg,
            "colour": isSensor ? 210 : 120,
            "tooltip": _buildTooltip(s, thingId, isSensor)
        };
        if (args.length > 0) blockDef.args0 = args;

        if (isSensor) {
            const ret = String(s.return || '').toLowerCase();
            blockDef.output = ret === 'string' ? 'String' : (ret === 'bool' ? 'Boolean' : 'Number');
        } else {
            blockDef.previousStatement = null;
            blockDef.nextStatement = null;
        }

        defineBlock(blockDef);

        if (pyGen) {
            const fn = function(block) {
                const callArgs = [];
                for (let i = 0; i < numInputs; i++) {
                    const rawVal = block.getFieldValue(`PARAM_${i}`);
                    callArgs.push(_formatPyArg(rawVal, paramTypes[i] || 'int'));
                }
                const expr = `${pyThing}.${pyService}(${callArgs.join(', ')})`;
                return isSensor ? [expr, 0] : `${expr}\n`;
            };
            pyGen.forBlock ? (pyGen.forBlock[blockType] = fn) : (pyGen[blockType] = fn);
        }
    });

    relationships.forEach(r => {
        const fsSvc = svcMap.get(`${r.fs_thing}::${r.fs_name}`);
        const ssSvc = svcMap.get(`${r.ss_thing}::${r.ss_name}`);
        if (!r.ready || !fsSvc || !ssSvc) return;

        const blockType = getRelationshipBlockType(r);
        const fsCall = _buildServiceCallSpec(fsSvc, 'FS_PARAM');
        const ssCall = _buildServiceCallSpec(ssSvc, 'SS_PARAM');

        const blockDef = {
            "type": blockType,
            "colour": 290,
            "previousStatement": null,
            "nextStatement": null,
            "tooltip": r.description || `${r.name}: ${r.fs_thing}.${r.fs_name} -> ${r.ss_thing}.${r.ss_name}`
        };

        if (r.kind === 'condition') {
            const retType = String(fsSvc.return || '').toLowerCase();
            const isEqDefault = (retType === 'string' || retType === 'bool' || retType === 'boolean');
            const opOptions = isEqDefault
                ? [["==", "=="], ["!=", "!="], ["<", "<"], ["<=", "<="], [">=", ">="], [">", ">"]]
                : [["<", "<"], ["<=", "<="], ["==", "=="], ["!=", "!="], [">=", ">="], [">", ">"]];
            const opIdx = fsCall.args.length + 1;
            const valIdx = fsCall.args.length + 2;
            const unitSuffix = fsSvc.unit ? ` ${fsSvc.unit}` : '';
            blockDef.message0 = `🔗 [Condition] ${r.name}`;
            blockDef.message1 = `IF ${fsCall.text} %${opIdx} %${valIdx}${unitSuffix}`;
            blockDef.args1 = [
                ...fsCall.args,
                { "type": "field_dropdown", "name": "REL_OP", "options": opOptions },
                _buildCompareValueField(retType)
            ];
            blockDef.message2 = `THEN ${ssCall.text}`;
            if (ssCall.args.length > 0) blockDef.args2 = ssCall.args;
        } else {
            blockDef.message0 = `🔗 [Order] ${r.name}`;
            blockDef.message1 = `RUN ${fsCall.text}`;
            if (fsCall.args.length > 0) blockDef.args1 = fsCall.args;
            blockDef.message2 = `THEN ${ssCall.text}`;
            if (ssCall.args.length > 0) blockDef.args2 = ssCall.args;
        }

        defineBlock(blockDef);

        if (pyGen) {
            const fn = function(block, generator) {
                const indent = (generator && generator.INDENT) || (pyGen && pyGen.INDENT) || '  ';
                const fsExpr = _readCallArgs(block, fsSvc, 'FS_PARAM');
                const ssExpr = _readCallArgs(block, ssSvc, 'SS_PARAM');
                if (r.kind === 'condition') {
                    const op = block.getFieldValue('REL_OP') || '<';
                    const cmpRaw = block.getFieldValue('REL_VAL');
                    const cmpVal = _formatPyArg(cmpRaw, fsSvc.return || 'float');
                    return `_rel_val = ${fsExpr}\nif _rel_val is not None and _rel_val ${op} ${cmpVal}:\n${indent}${ssExpr}\n`;
                }
                return `if ${fsExpr} is not None:\n${indent}${ssExpr}\n`;
            };
            pyGen.forBlock ? (pyGen.forBlock[blockType] = fn) : (pyGen[blockType] = fn);
        }
    });

    updateToolbox();
}

function defineBlock(def) {
    if (Blockly.common && Blockly.common.defineBlocksWithJsonArray) {
        Blockly.common.defineBlocksWithJsonArray([def]);
    } else if (Blockly.defineBlocksWithJsonArray) {
        Blockly.defineBlocksWithJsonArray([def]);
    } else {
        Blockly.Blocks[def.type] = {
            init: function() { this.jsonInit(def); }
        };
    }
}

function updateToolbox() {
    if (!workspace) return;
    const sensorBlocks = [];
    const actuatorBlocks = [];
    const relationshipBlocks = [];
    const svcSet = new Set(discoveredServices.map(s => `${s.thing}::${s.name}`));

    discoveredServices.forEach(s => {
        const blockType = getServiceBlockType(s);
        if (isSensorService(s)) {
            sensorBlocks.push({ "kind": "block", "type": blockType });
        } else {
            actuatorBlocks.push({ "kind": "block", "type": blockType });
        }
    });

    discoveredRelationships.forEach(r => {
        if (r.ready && svcSet.has(`${r.fs_thing}::${r.fs_name}`) && svcSet.has(`${r.ss_thing}::${r.ss_name}`)) {
            relationshipBlocks.push({ "kind": "block", "type": getRelationshipBlockType(r) });
        }
    });

    workspace.updateToolbox({
        "kind": "categoryToolbox",
        "contents": [
            { "kind": "category", "name": "Sensors", "colour": "210", "contents": sensorBlocks },
            { "kind": "category", "name": "Actuators", "colour": "120", "contents": actuatorBlocks },
            { "kind": "category", "name": "Relationships", "colour": "290", "contents": relationshipBlocks },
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
    });
}

function fetchServices() {
    fetch('/api/services')
        .then(res => res.json())
        .then(data => {
            const tbody = document.getElementById('services-body');
            const services = data.services || [];
            discoveredServices = services;

            if (services.length === 0) {
                tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; color:#777; padding:16px;">Scanning Smart Space for Atlas services... Waiting for Things to announce.</td></tr>';
            } else {
                tbody.innerHTML = services.map(s => {
                    const inputDisplay = (s.params && s.params.length > 0)
                        ? `${s.inputs} (${escapeHtml(s.params.map((p, i) => `${p}:${(s.param_types || [])[i] || '?'}`).join(', '))})`
                        : (s.inputs !== undefined ? s.inputs : 0);
                    const sensorFlag = isSensorService(s);
                    return `
                        <tr>
                            <td><b>${escapeHtml(s.thing)}</b></td>
                            <td>${escapeHtml(s.entity || '--')}</td>
                            <td><b>${escapeHtml(s.name)}</b></td>
                            <td><span style="color: ${sensorFlag ? '#0056b3' : '#28a745'}; font-weight:bold;">${escapeHtml(s.type || 'Actuator')}</span></td>
                            <td>${inputDisplay}</td>
                            <td><code>${escapeHtml(s.return || 'void')}${s.unit ? ` (${escapeHtml(s.unit)})` : ''}</code></td>
                        </tr>
                    `;
                }).join('');
            }

            syncDynamicBlocks(services);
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
    previewEl.textContent = code || "# Drag blocks above to see the generated Python code...";
}

// -------------------------------------------------------------
// 5. DEVICE & STATUS (Generico: guidato solo dai metadati Atlas)
// -------------------------------------------------------------
function fetchTelemetry() {
    fetch('/api/telemetry')
        .then(res => res.json())
        .then(telemetry => renderTelemetry(telemetry))
        .catch(err => console.warn('Device status fetch error:', err));
}

function _formatValueWithUnit(val, unit) {
    if (val === undefined || val === null || val === '') return '--';
    const v = typeof val === 'number'
        ? (Number.isInteger(val) ? String(val) : val.toFixed(1))
        : String(val);
    return unit ? `${v} ${unit}` : v;
}

function _isBinaryMeta(val, cmeta) {
    if (cmeta && cmeta.unit) return false;
    if (cmeta && Array.isArray(cmeta.options) && cmeta.options.length > 0) {
        return cmeta.options.every(o => ['0', '1', 'true', 'false'].includes(String(o.value).toLowerCase()));
    }
    if (cmeta && cmeta.ptype === 'bool') return true;
    return typeof val === 'boolean';
}

function renderTelemetry(telemetry) {
    const container = document.getElementById('telemetry-display');
    if (!container) return;

    const devices = (telemetry && telemetry.devices) ? telemetry.devices : [];
    if (devices.length === 0) {
        container.innerHTML = '<div style="color: #777; font-size: 13px;">Waiting for devices...</div>';
        return;
    }

    container.innerHTML = devices.map(d => {
        const isSensor = d.kind === 'sensor';
        const statusText = d.online === false ? 'Offline' : 'Online';

        let bodyHtml = '';
        if (isSensor && d.readings && Object.keys(d.readings).length > 1) {
            bodyHtml = Object.entries(d.readings).map(([lbl, item]) => `
                <div class="telemetry-card-val">
                    <span style="font-size:12px; color:#666; font-weight:normal;">${escapeHtml(lbl)}:</span>
                    ${escapeHtml(_formatValueWithUnit(item.value, item.unit || ''))}
                </div>
            `).join('');
        } else {
            const valText = isSensor
                ? _formatValueWithUnit(d.value, d.unit || '')
                : (d.value !== undefined && d.value !== null ? String(d.value) : '--');
            bodyHtml = `
                <div class="telemetry-card-val ${isSensor ? '' : 'actuator-val'}">
                    <span style="font-size:12px; color:#666; font-weight:normal;">${escapeHtml(d.label || 'State')}:</span>
                    ${escapeHtml(valText)}
                </div>
            `;
        }

        let channelsHtml = '';
        const chEntries = Object.entries(d.channels || {});
        if (chEntries.length > 0) {
            const cmetaMap = d.channel_meta || {};
            const pills = chEntries.map(([ch, val]) => {
                const cm = cmetaMap[ch] || {};
                if (_isBinaryMeta(val, cm)) {
                    const isOn = typeof val === 'boolean' ? val : Number(val) > 0;
                    return `<span class="channel-pill ${isOn ? 'on' : ''}"><span class="channel-dot"></span>${escapeHtml(ch)}</span>`;
                }
                const disp = _formatValueWithUnit(val, cm.unit || '');
                return `<span class="channel-pill">${escapeHtml(ch)}: <b>${escapeHtml(disp)}</b></span>`;
            }).join('');
            channelsHtml = `<div class="channel-pills">${pills}</div>`;
        }

        return `
            <div class="telemetry-card ${isSensor ? 'sensor' : 'actuator'}">
                <div class="telemetry-card-type">${isSensor ? '📡 Sensor' : '⚙️ Actuator'} • ${statusText}</div>
                <div class="telemetry-card-name">${escapeHtml(d.name || d.entity)}</div>
                ${bodyHtml}
                ${channelsHtml}
                <div class="telemetry-card-meta">${escapeHtml(d.thing)} • ${escapeHtml(d.updated_at || '--')}</div>
            </div>
        `;
    }).join('');
}

// -------------------------------------------------------------
// 6. APP MANAGER LOGIC
// -------------------------------------------------------------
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

function startNewApp() {
    currentApp = { filename: null, name: "New App" };
    if (workspace) workspace.clear();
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
                <tr data-file="${escapeHtml(app.filename)}">
                    <td><strong>${escapeHtml(app.name)}</strong></td>
                    <td><code>${escapeHtml(app.filename)}</code></td>
                    <td style="font-size:12px; color:#555;">${escapeHtml(app.updated_at)}</td>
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
                    try {
                        Blockly.serialization.workspaces.load(data.blockly_state, workspace);
                    } catch (e) {
                        document.getElementById('code-preview').textContent = data.code || '# Waiting for Thing services discovery...';
                        document.getElementById('log-output').textContent = `Notice: Some blocks in "${currentApp.name}" require device services to be discovered first (${e.message}).`;
                        showEditorView();
                        return;
                    }
                }
            }

            showEditorView();
            document.getElementById('log-output').textContent = `Loaded application "${currentApp.name}" (${currentApp.filename}) into editor.`;
        })
        .catch(err => alert(`Error reading application file: ${err.message}`));
}

function saveApp(isFinalize = false) {
    if (!workspace) return;

    let filename = currentApp.filename;
    let name = currentApp.name;

    if (!filename) {
        const inputName = prompt("Enter App Name (extension .iot will be automatically assigned):", "MyIoTApp");
        if (!inputName || inputName.trim() === "") return;

        const clean = inputName.trim();
        filename = clean.endsWith('.iot') ? clean : `${clean}.iot`;
        name = filename.slice(0, -4);
        currentApp.filename = filename;
        currentApp.name = name;
    }

    const payload = {
        name: name,
        filename: filename,
        blockly_state: Blockly.serialization.workspaces.save(workspace),
        code: getGeneratedCode()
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
    .catch(err => alert(`Error saving app: ${err.message}`));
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
            if (!content.filename) content.filename = file.name;
            if (!content.name) content.name = file.name.replace(/\.iot$/i, '');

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
            .catch(err => alert(`Error uploading app to server: ${err.message}`));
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

function stopApp(filename, btnEl) {
    if (btnEl) {
        btnEl.disabled = true;
        btnEl.textContent = 'Stopping...';
    }
    fetch('/api/apps/stop', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename })
    })
    .then(res => res.json())
    .then(data => {
        if (data.error) {
            alert(data.error);
        } else {
            document.getElementById('log-output').textContent = `[Lifecycle] Stopped application "${filename}". Actuators reset.`;
        }
        if (data.telemetry) renderTelemetry(data.telemetry);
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
        fetchTelemetry();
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

                const actionBtn = app.status === 'active'
                    ? `<button class="btn-sm btn-danger" onclick="stopApp('${escapeHtml(app.filename)}', this)">STOP</button>`
                    : `<span style="color:#888; font-size:11px;">--</span>`;

                return `
                    <tr>
                        <td><strong>${escapeHtml(app.name)}</strong></td>
                        <td><code>${escapeHtml(app.filename)}</code></td>
                        <td>${escapeHtml(app.start_time)}</td>
                        <td><span class="badge ${badgeClass}">${escapeHtml(app.status)}</span></td>
                        <td>${actionBtn}</td>
                    </tr>
                `;
            }).join('');
        })
        .catch(err => console.warn('Status panel fetch warning:', err));
}

// -------------------------------------------------------------
// 7. ESECUZIONE LIVE DALL'EDITOR (Run / Stop, senza Start Loop)
// -------------------------------------------------------------
function setEditorRunningUI(running) {
    const runBtn = document.getElementById('btn-run');
    const stopBtn = document.getElementById('btn-stop');
    if (runBtn) runBtn.disabled = running;
    if (stopBtn) stopBtn.disabled = !running;
}

function stopEditorPolling() {
    if (editorPollTimer) {
        clearInterval(editorPollTimer);
        editorPollTimer = null;
    }
}

function pollEditorStatus() {
    fetch('/api/execute/status')
        .then(res => res.json())
        .then(data => {
            if (data.telemetry) renderTelemetry(data.telemetry);
            if (data.logs && data.logs.length > 0) {
                document.getElementById('log-output').textContent = data.logs.join('\n');
            }
            if (data.status !== 'running') {
                stopEditorPolling();
                setEditorRunningUI(false);
            }
        })
        .catch(err => console.warn('Editor poll warning:', err));
}

function runCode() {
    const code = getGeneratedCode();
    if (!code) {
        document.getElementById('log-output').textContent = "[ERROR] Workspace is empty. Drag some blocks into the editor.";
        return;
    }

    stopEditorPolling();
    setEditorRunningUI(true);

    fetch('/api/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code })
    })
    .then(res => res.json())
    .then(data => {
        if (data.telemetry) renderTelemetry(data.telemetry);
        if (data.logs) {
            document.getElementById('log-output').textContent = data.logs.join('\n') || 'Execution finished.';
        }
        if (data.status === 'running') {
            editorPollTimer = setInterval(pollEditorStatus, 450);
        } else {
            setEditorRunningUI(false);
        }
    })
    .catch(err => {
        document.getElementById('log-output').textContent = 'Error: ' + err.message;
        setEditorRunningUI(false);
    });
}

function stopEditorRun() {
    stopEditorPolling();
    const stopBtn = document.getElementById('btn-stop');
    if (stopBtn) stopBtn.disabled = true;

    fetch('/api/execute/stop', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({})
    })
    .then(res => res.json())
    .then(data => {
        if (data.telemetry) renderTelemetry(data.telemetry);
        if (data.logs) {
            document.getElementById('log-output').textContent = data.logs.join('\n');
        }
        setEditorRunningUI(false);
    })
    .catch(err => {
        document.getElementById('log-output').textContent = 'Stop error: ' + err.message;
        setEditorRunningUI(false);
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
    if (str === null || str === undefined) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}
