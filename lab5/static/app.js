// Atlas IoT Application IDE - Frontend Application Logic
// Integrating Tabler UI, Vis.js Network, Rete.js Visual Editor, and WebSockets
// FDFgroup (Filippo Del Duca, Filippo Gallinella, Daniele Maccagnan) - Fall 2026

let ws = null;
let visNetwork = null;
let visNodes = null;
let visEdges = null;

let reteEditor = null;
let reteComponents = {};
let triggerSocket = null;
let valueSocket = null;

let discoveredServices = [];
let discoveredRelationships = [];
let currentEditingFilename = "proximity_warning.iot";

// ============================================================
// Initialization on DOM Load
// ============================================================
window.addEventListener("DOMContentLoaded", async () => {
    initWebSocket();
    initTablerTabs();
    initVisNetwork();
    await initReteEditor();
    initEditorToolbar();
    initStatusControls();

    // Fetch initial REST data
    fetchInfo();
    fetchThings();
    fetchServices();
    fetchRelationships();
    fetchSavedApps();
    fetchStatus();

    // Check scanning overlay modal
    checkScanningOverlay();
});

// ============================================================
// 1. WebSocket Streaming (/ws/status)
// ============================================================
function initWebSocket() {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws/status`;
    
    appendLogConsole("[WS] Connecting to WebSocket telemetry stream...");
    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
        appendLogConsole("[WS] Connected to Atlas IDE telemetry stream.");
        const badge = document.getElementById("nav-discovery-status");
        if (badge) {
            badge.className = "badge bg-success";
            badge.innerHTML = '<span class="status-dot status-dot-animated me-1"></span> Listening';
        }
    };

    ws.onmessage = (event) => {
        try {
            const msg = JSON.parse(event.data);
            handleWebSocketMessage(msg);
        } catch (e) {
            console.warn("WebSocket parse error:", e);
        }
    };

    ws.onclose = () => {
        appendLogConsole("[WS] Disconnected. Reconnecting in 3 seconds...");
        const badge = document.getElementById("nav-discovery-status");
        if (badge) {
            badge.className = "badge bg-warning";
            badge.innerHTML = '<span class="status-dot me-1"></span> Reconnecting';
        }
        setTimeout(initWebSocket, 3000);
    };

    ws.onerror = (err) => {
        console.warn("WebSocket error:", err);
    };
}

function handleWebSocketMessage(msg) {
    const evt = msg.event;
    const data = msg.data;

    if (evt === "init_state") {
        if (data.discovery) renderDiscovery(data.discovery);
        if (data.status) renderStatus(data.status);
    } else if (evt === "discovery_update") {
        renderDiscovery(data);
        hideScanningOverlay();
    } else if (evt === "app_state_changed" || evt === "status_update") {
        fetchStatus();
    } else if (evt === "apps_changed") {
        fetchSavedApps();
    } else if (evt === "log") {
        if (data && data.message) appendLogConsole(data.message);
    }
}

function appendLogConsole(text) {
    const consoleEl = document.getElementById("live-console-log");
    if (!consoleEl) return;
    const line = document.createElement("div");
    line.textContent = text;
    consoleEl.appendChild(line);
    consoleEl.scrollTop = consoleEl.scrollHeight;
}

// ============================================================
// 2. Tabler Layout & Scanning Overlay Modal
// ============================================================
function initTablerTabs() {
    const tabLinks = document.querySelectorAll('#main-ide-tabs a[data-bs-toggle="tab"]');
    tabLinks.forEach(tab => {
        tab.addEventListener("shown.bs.tab", (e) => {
            const target = e.target.getAttribute("href");
            if (target === "#tab-relationships" && visNetwork) {
                setTimeout(() => visNetwork.fit(), 150);
            }
            if (target === "#tab-apps" && reteEditor) {
                setTimeout(() => reteEditor.view.resize(), 150);
            }
        });
    });

    document.getElementById("btn-dismiss-scanning").addEventListener("click", () => {
        hideScanningOverlay();
    });
}

function checkScanningOverlay() {
    fetch("/api/info")
        .then(r => r.json())
        .then(info => {
            if (!info.first_tweet_received) {
                showScanningOverlay();
                // Auto dismiss after 4 seconds if fallback is ready
                setTimeout(hideScanningOverlay, 4000);
            }
        })
        .catch(() => {});
}

function showScanningOverlay() {
    const modalEl = document.getElementById("modal-scanning-overlay");
    if (modalEl && window.bootstrap) {
        const modal = new bootstrap.Modal(modalEl);
        modal.show();
    }
}

function hideScanningOverlay() {
    const modalEl = document.getElementById("modal-scanning-overlay");
    if (modalEl && window.bootstrap) {
        const modal = bootstrap.Modal.getInstance(modalEl);
        if (modal) modal.hide();
    }
}

// ============================================================
// 3. REST Telemetry Fetchers
// ============================================================
function fetchInfo() {
    fetch("/api/info")
        .then(r => r.json())
        .then(info => {
            document.getElementById("nav-space-id").textContent = info.space_id || "VSS";
            document.getElementById("nav-host-addr").textContent = info.ide_address || `http://localhost:${info.port}`;
            document.getElementById("nav-working-dir").textContent = info.working_dir || "./apps";
        });
}

function fetchThings() {
    fetch("/api/things").then(r => r.json()).then(data => renderThings(data.things || []));
}

function fetchServices() {
    fetch("/api/services").then(r => r.json()).then(data => renderServices(data.services || []));
}

function fetchRelationships() {
    fetch("/api/relationships").then(r => r.json()).then(data => renderRelationships(data.relationships || []));
}

function fetchSavedApps() {
    fetch("/api/apps").then(r => r.json()).then(data => renderSavedApps(data.apps || []));
}

function fetchStatus() {
    fetch("/api/status").then(r => r.json()).then(data => renderStatus(data));
}

function renderDiscovery(discovery) {
    if (discovery.things) renderThings(discovery.things);
    if (discovery.services) renderServices(discovery.services);
    if (discovery.relationships) renderRelationships(discovery.relationships);
}

// ============================================================
// Tab 1: Things Rendering
// ============================================================
function renderThings(things) {
    const countBadge = document.getElementById("badge-count-things");
    if (countBadge) countBadge.textContent = things.length;

    const container = document.getElementById("things-container");
    if (!container) return;

    if (things.length === 0) {
        container.innerHTML = '<div class="col-12 text-center text-muted py-4">No Atlas Things detected yet.</div>';
        return;
    }

    container.innerHTML = things.map(t => `
        <div class="col-md-6 col-lg-4">
            <div class="card">
                <div class="card-header bg-light d-flex justify-content-between align-items-center">
                    <div>
                        <span class="badge bg-blue text-white me-2">IoT Thing</span>
                        <strong class="card-title text-primary">${t.thing_id}</strong>
                    </div>
                    <span class="badge bg-azure-lt">${t.os || "Raspbian"}</span>
                </div>
                <div class="card-body">
                    <h4 class="card-title mb-1">${t.name || t.thing_id}</h4>
                    <p class="text-muted small mb-3">${t.description || "Atlas Smart IoT Device"}</p>
                    <table class="table table-sm table-borderless small mb-0">
                        <tr><td class="text-muted w-50">Owner:</td><td><b>${t.owner || "FDFGROUP"}</b></td></tr>
                        <tr><td class="text-muted">Vendor / Model:</td><td>${t.vendor || ""} ${t.model || ""}</td></tr>
                        <tr><td class="text-muted">Network IP:</td><td><code class="text-primary">${t.ip || "127.0.0.1"}:${t.port || "6668"}</code></td></tr>
                        <tr><td class="text-muted">Network Name:</td><td>${t.network_name || "GL-SFT1200-1bd"}</td></tr>
                    </table>
                </div>
            </div>
        </div>
    `).join('');
}

// ============================================================
// Tab 2: Services Rendering
// ============================================================
function renderServices(services) {
    discoveredServices = services;
    const countBadge = document.getElementById("badge-count-services");
    if (countBadge) countBadge.textContent = services.length;

    const tbody = document.getElementById("services-body");
    if (!tbody) return;

    const filterVal = document.querySelector('input[name="svc-filter"]:checked')?.value || "all";
    const filtered = services.filter(s => filterVal === "all" || s.category === filterVal);

    if (filtered.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7" class="text-center py-3 text-muted">No matching services.</td></tr>';
        return;
    }

    tbody.innerHTML = filtered.map(s => {
        const isSensor = s.category === "Sensor";
        const badgeClass = isSensor ? "bg-success-lt" : "bg-primary-lt";
        const badgeText = isSensor ? "Sensor (Report)" : "Actuator (Action)";

        return `
            <tr>
                <td><strong class="font-monospace text-primary">${s.name}</strong></td>
                <td><span class="badge bg-secondary-lt font-monospace">${s.thing_id}</span></td>
                <td><span class="text-muted small">${s.entity_id || "Entity"}</span></td>
                <td><span class="badge ${badgeClass}">${badgeText}</span></td>
                <td><span class="small">${s.app_category || "General"}</span></td>
                <td><code class="text-dark small">${s.api || s.name + '()'}</code></td>
                <td class="text-center">
                    <button class="btn btn-xs btn-outline-primary" onclick="addServiceToCanvas('${s.thing_id}', '${s.name}')">
                        + Add to Canvas
                    </button>
                </td>
            </tr>
        `;
    }).join('');
}

document.querySelectorAll('input[name="svc-filter"]').forEach(r => {
    r.addEventListener("change", () => renderServices(discoveredServices));
});

// ============================================================
// Tab 3: Relationships (Vis.js Interactive Graph)
// ============================================================
function initVisNetwork() {
    const container = document.getElementById("relationships-network");
    if (!container || !window.vis) return;

    visNodes = new vis.DataSet([]);
    visEdges = new vis.DataSet([]);

    const data = { nodes: visNodes, edges: visEdges };
    const options = {
        physics: {
            solver: "forceAtlas2Based",
            forceAtlas2Based: {
                gravitationalConstant: -50,
                centralGravity: 0.01,
                springLength: 120,
                springConstant: 0.08
            },
            stabilization: { iterations: 150 }
        },
        interaction: {
            hover: true,
            zoomView: true,
            dragView: true
        },
        nodes: {
            shape: "box",
            margin: 10,
            font: { face: "monospace", size: 12, color: "#ffffff" },
            borderWidth: 2,
            shadow: true
        },
        edges: {
            arrows: { to: { enabled: true, scaleFactor: 1 } },
            font: { face: "sans-serif", size: 11, align: "middle", background: "#ffffff" },
            smooth: { type: "cubicBezier", roundness: 0.2 }
        }
    };

    visNetwork = new vis.Network(container, data, options);

    document.getElementById("btn-reset-vis").addEventListener("click", () => {
        if (visNetwork) visNetwork.fit({ animation: { duration: 500 } });
    });
}

function renderRelationships(relationships) {
    discoveredRelationships = relationships;
    const countBadge = document.getElementById("badge-count-relationships");
    if (countBadge) countBadge.textContent = relationships.length;

    if (!visNodes || !visEdges) return;

    // Collect all unique service node names
    const nodeSet = new Set();
    relationships.forEach(r => {
        if (r.fs_name) nodeSet.add(r.fs_name);
        if (r.ss_name) nodeSet.add(r.ss_name);
    });

    // Also include all discovered services as nodes
    discoveredServices.forEach(s => nodeSet.add(s.name));

    const nodesArray = Array.from(nodeSet).map(name => {
        const svc = discoveredServices.find(s => s.name === name);
        const isSensor = svc && svc.category === "Sensor";
        return {
            id: name,
            label: `${name}()\n[${isSensor ? "Sensor" : "Actuator"}]`,
            color: {
                background: isSensor ? "#2fb344" : "#206bc4",
                border: isSensor ? "#198754" : "#0d6efd",
                highlight: { background: "#4299e1", border: "#2b6cb0" }
            }
        };
    });

    const edgesArray = relationships.map((r, idx) => {
        const isOrder = (r.category || r.type || "").toLowerCase().includes("order");
        return {
            id: `edge_${idx}`,
            from: r.fs_name,
            to: r.ss_name,
            label: isOrder ? "Order (THEN)" : `IF (${r.condition || "< 10"})`,
            dashes: isOrder,
            color: {
                color: isOrder ? "#206bc4" : "#d63939",
                highlight: isOrder ? "#0d6efd" : "#dc3545"
            },
            width: isOrder ? 2 : 2.5
        };
    });

    visNodes.clear();
    visNodes.add(nodesArray);

    visEdges.clear();
    visEdges.add(edgesArray);

    if (visNetwork) {
        visNetwork.stabilize();
        visNetwork.fit();
    }
}

// ============================================================
// Tab 4: Apps - Rete.js Visual Node Editor
// ============================================================
class ServiceControl extends Rete.Control {
    constructor(emitter, key, readonly = false) {
        super(key);
        this.emitter = emitter;
        this.key = key;
        this.template = `
            <select :value="value" @change="change($event)" style="width: 100%; font-size: 11px; padding: 3px 5px; border-radius: 4px; border: 1px solid #cbd5e1;">
                <option v-for="s in services" :value="s.name">{{ s.thing_id }}.{{ s.name }}()</option>
            </select>
        `;
        this.scope = {
            value: "Read_Distance",
            services: [],
            change: this.change.bind(this)
        };
    }

    change(e) {
        this.scope.value = e.target.value;
        this.putData(this.key, e.target.value);
        this.emitter.trigger("process");
    }

    mounted() {
        this.scope.services = discoveredServices;
        this.scope.value = this.getData(this.key) || (discoveredServices[0] ? discoveredServices[0].name : "Read_Distance");
    }

    setValue(val) {
        this.scope.value = val;
        this.putData(this.key, val);
    }
}

class ConditionControl extends Rete.Control {
    constructor(emitter, key) {
        super(key);
        this.emitter = emitter;
        this.key = key;
        this.template = `
            <div style="display: flex; gap: 4px; align-items: center; margin-top: 4px;">
                <select :value="op" @change="changeOp($event)" style="width: 55px; font-size: 11px; padding: 2px 4px; border-radius: 3px; border: 1px solid #cbd5e1;">
                    <option value="<">&lt;</option>
                    <option value="<=">&lt;=</option>
                    <option value=">">&gt;</option>
                    <option value=">=">&gt;=</option>
                    <option value="==">==</option>
                    <option value="!=">!=</option>
                </select>
                <input type="number" :value="thresh" @input="changeThresh($event)" style="width: 65px; font-size: 11px; padding: 2px 4px; border-radius: 3px; border: 1px solid #cbd5e1;" step="0.5" />
            </div>
        `;
        this.scope = {
            op: "<",
            thresh: 10,
            changeOp: (e) => { this.scope.op = e.target.value; this.update(); },
            changeThresh: (e) => { this.scope.thresh = parseFloat(e.target.value) || 0; this.update(); }
        };
    }

    update() {
        this.putData("op", this.scope.op);
        this.putData("thresh", this.scope.thresh);
        this.emitter.trigger("process");
    }

    mounted() {
        this.scope.op = this.getData("op") || "<";
        this.scope.thresh = this.getData("thresh") !== undefined ? this.getData("thresh") : 10;
    }
}

async function initReteEditor() {
    const container = document.getElementById("rete-canvas");
    if (!container || !window.Rete) return;

    triggerSocket = new Rete.Socket("Trigger Flow");
    valueSocket = new Rete.Socket("Sensor Value");

    // 1. Service Node Component
    class ServiceComponent extends Rete.Component {
        constructor() {
            super("Service Node");
        }
        builder(node) {
            const inTrigger = new Rete.Input("in", "Trigger In", triggerSocket, true);
            const outTrigger = new Rete.Output("out", "Then Out", triggerSocket, false);
            const outVal = new Rete.Output("val", "Return Value", valueSocket, false);
            const ctrl = new ServiceControl(this.editor, "serviceName");
            return node
                .addInput(inTrigger)
                .addControl(ctrl)
                .addOutput(outTrigger)
                .addOutput(outVal);
        }
        worker(node, inputs, outputs) {
            outputs["out"] = node.data.serviceName;
        }
    }

    // 2. Order Node Component
    class OrderComponent extends Rete.Component {
        constructor() {
            super("Order Relationship");
        }
        builder(node) {
            const in1 = new Rete.Input("prev", "First Service", triggerSocket, true);
            const out = new Rete.Output("next", "Second Service (Run Next)", triggerSocket, false);
            return node.addInput(in1).addOutput(out);
        }
        worker() {}
    }

    // 3. Condition Node Component
    class ConditionComponent extends Rete.Component {
        constructor() {
            super("Condition-Based");
        }
        builder(node) {
            const inTrigger = new Rete.Input("in", "Trigger In", triggerSocket, true);
            const inVal = new Rete.Input("val", "Sensor Value", valueSocket, false);
            const ctrl = new ConditionControl(this.editor, "cond");
            const outDo = new Rete.Output("then", "DO Branch (True)", triggerSocket, false);
            const outElse = new Rete.Output("else", "ELSE DO Branch (False)", triggerSocket, false);
            return node
                .addInput(inTrigger)
                .addInput(inVal)
                .addControl(ctrl)
                .addOutput(outDo)
                .addOutput(outElse);
        }
        worker() {}
    }

    // 4. Sequence Node Component
    class SequenceComponent extends Rete.Component {
        constructor() {
            super("Sequence / Group");
        }
        builder(node) {
            const inTrigger = new Rete.Input("in", "In", triggerSocket, true);
            const step1 = new Rete.Output("s1", "Step 1", triggerSocket, false);
            const step2 = new Rete.Output("s2", "Step 2", triggerSocket, false);
            const step3 = new Rete.Output("s3", "Step 3", triggerSocket, false);
            return node.addInput(inTrigger).addOutput(step1).addOutput(step2).addOutput(step3);
        }
        worker() {}
    }

    reteEditor = new Rete.NodeEditor("atlas@2.0.0", container);
    reteEditor.use(ConnectionPlugin.default);
    reteEditor.use(VueRenderPlugin.default);

    reteComponents = {
        service: new ServiceComponent(),
        order: new OrderComponent(),
        condition: new ConditionComponent(),
        sequence: new SequenceComponent()
    };

    Object.values(reteComponents).forEach(c => reteEditor.register(c));

    // Listen to changes to synchronize rule text
    reteEditor.on("process nodecreated noderemoved connectioncreated connectionremoved", () => {
        syncCanvasToRuleText();
    });

    // Populate initial demo canvas
    await loadInitialAppCanvas();
}

async function loadInitialAppCanvas() {
    try {
        const n1 = await reteComponents.service.createNode({ serviceName: "Boot_Diagnostics" });
        n1.position = [80, 100];
        const n2 = await reteComponents.order.createNode();
        n2.position = [330, 100];
        const n3 = await reteComponents.service.createNode({ serviceName: "Read_Distance" });
        n3.position = [580, 100];

        reteEditor.addNode(n1);
        reteEditor.addNode(n2);
        reteEditor.addNode(n3);

        reteEditor.connect(n1.outputs.get("out"), n2.inputs.get("prev"));
        reteEditor.connect(n2.outputs.get("next"), n3.inputs.get("in"));

        reteEditor.view.resize();
        syncCanvasToRuleText();
    } catch (e) {
        console.warn("Rete initial canvas load:", e);
    }
}

function syncCanvasToRuleText() {
    if (!reteEditor) return;
    const nodes = reteEditor.nodes;
    if (nodes.length === 0) return;

    let rules = [];
    const serviceNodes = nodes.filter(n => n.name === "Service Node");

    // Simple rule reconstruction from nodes
    const conditionNodes = nodes.filter(n => n.name === "Condition-Based");
    if (conditionNodes.length > 0) {
        conditionNodes.forEach(cn => {
            const op = cn.data.op || "<";
            const thresh = cn.data.thresh !== undefined ? cn.data.thresh : 10;
            rules.push(`IF RPi_1.Read_Distance() ${op} ${thresh} DO RPi_1.Set_Red_LED(1) ELSE DO RPi_1.Set_Green_LED(1)`);
        });
    } else {
        const orderNodes = nodes.filter(n => n.name === "Order Relationship");
        if (orderNodes.length > 0) {
            rules.push("RUN RPi_1.Boot_Diagnostics() THEN RPi_1.Read_Distance()");
        } else if (serviceNodes.length > 0) {
            serviceNodes.forEach(sn => {
                const sname = sn.data.serviceName || "Read_Distance";
                rules.push(`CALL RPi_1.${sname}()`);
            });
        }
    }

    const preview = document.getElementById("app-code-preview");
    if (preview && rules.length > 0 && !preview.dataset.manualEdit) {
        preview.value = rules.join("\n");
    }
}

// Helper to add a service node from the Services tab
window.addServiceToCanvas = async function(thingId, serviceName) {
    if (!reteEditor) return;
    // Switch to Apps tab
    const appsTabBtn = document.querySelector('#main-ide-tabs a[href="#tab-apps"]');
    if (appsTabBtn) {
        const tab = new bootstrap.Tab(appsTabBtn);
        tab.show();
    }
    const node = await reteComponents.service.createNode({ serviceName: serviceName });
    node.position = [150 + Math.random() * 200, 150 + Math.random() * 150];
    reteEditor.addNode(node);
};

// ============================================================
// Apps Tab Toolbar Actions
// ============================================================
function initEditorToolbar() {
    document.getElementById("btn-add-service-node").addEventListener("click", async () => {
        const node = await reteComponents.service.createNode({ serviceName: discoveredServices[0]?.name || "Read_Distance" });
        node.position = [100 + Math.random() * 150, 80 + Math.random() * 150];
        reteEditor.addNode(node);
    });

    document.getElementById("btn-add-order-node").addEventListener("click", async () => {
        const node = await reteComponents.order.createNode();
        node.position = [280 + Math.random() * 100, 100 + Math.random() * 100];
        reteEditor.addNode(node);
    });

    document.getElementById("btn-add-condition-node").addEventListener("click", async () => {
        const node = await reteComponents.condition.createNode({ op: "<", thresh: 10 });
        node.position = [280 + Math.random() * 100, 140 + Math.random() * 100];
        reteEditor.addNode(node);
    });

    document.getElementById("btn-add-sequence-node").addEventListener("click", async () => {
        const node = await reteComponents.sequence.createNode();
        node.position = [120 + Math.random() * 100, 160 + Math.random() * 100];
        reteEditor.addNode(node);
    });

    document.getElementById("btn-clear-canvas").addEventListener("click", () => {
        if (confirm("Clear all nodes from the canvas?")) {
            reteEditor.clear();
            document.getElementById("app-code-preview").value = "";
        }
    });

    document.getElementById("btn-save-app").addEventListener("click", saveAppFromCanvas);
    document.getElementById("btn-finalize-app").addEventListener("click", finalizeAppFromCanvas);
    document.getElementById("btn-activate-current").addEventListener("click", activateCurrentAppFromCanvas);

    document.getElementById("btn-new-app").addEventListener("click", () => {
        currentEditingFilename = "new_app.iot";
        document.getElementById("app-input-filename").value = "new_app.iot";
        document.getElementById("editor-title-display").innerHTML = "App Canvas: <i>New Application</i>";
        document.getElementById("editor-filename-badge").textContent = "new_app.iot";
        reteEditor.clear();
        document.getElementById("app-code-preview").value = "RUN RPi_1.Boot_Diagnostics() THEN RPi_1.Read_Distance()";
    });
}

function getAppPayloadFromEditor() {
    let rawFilename = document.getElementById("app-input-filename").value.trim() || "app.iot";
    if (!rawFilename.endsWith(".iot")) {
        rawFilename += ".iot";
    }
    document.getElementById("app-input-filename").value = rawFilename;

    const graphData = reteEditor.toJSON();
    const code = document.getElementById("app-code-preview").value.trim();

    return {
        name: rawFilename,
        filename: rawFilename,
        title: rawFilename.replace(".iot", "").replace("_", " ").toUpperCase(),
        type: document.getElementById("app-input-type").value,
        code: code,
        graph: graphData,
        interval_sec: 0.5
    };
}

function saveAppFromCanvas() {
    const payload = getAppPayloadFromEditor();
    fetch("/api/apps", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
    })
    .then(r => r.json())
    .then(data => {
        currentEditingFilename = payload.name;
        document.getElementById("editor-title-display").innerHTML = `App Canvas: <b>${payload.name}</b> (Saved)`;
        document.getElementById("editor-filename-badge").textContent = payload.name;
        fetchSavedApps();
    })
    .catch(err => alert("Save failed: " + err));
}

function finalizeAppFromCanvas() {
    // Validate: ensure editor has nodes or code
    if (reteEditor.nodes.length === 0 && !document.getElementById("app-code-preview").value.trim()) {
        alert("Cannot finalize an empty application canvas. Add nodes or rules first.");
        return;
    }
    const payload = getAppPayloadFromEditor();
    fetch("/api/apps", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
    })
    .then(r => r.json())
    .then(data => {
        alert(`Application '${payload.name}' successfully validated, finalized, and saved to working directory.`);
        fetchSavedApps();
    });
}

function activateCurrentAppFromCanvas() {
    const payload = getAppPayloadFromEditor();
    saveAppFromCanvas();
    fetch(`/api/apps/${payload.name}/activate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
    })
    .then(r => r.json())
    .then(() => fetchStatus());
}

// ============================================================
// Saved Apps List & UPLOAD / DELETE
// ============================================================
function renderSavedApps(apps) {
    const countBadge = document.getElementById("badge-count-apps");
    if (countBadge) countBadge.textContent = apps.length;

    const list = document.getElementById("saved-apps-list");
    if (!list) return;

    if (apps.length === 0) {
        list.innerHTML = '<div class="text-center py-3 text-muted">No saved apps found.</div>';
        return;
    }

    list.innerHTML = apps.map(app => `
        <div class="saved-app-card ${currentEditingFilename === app.filename ? 'active' : ''}" 
             ondblclick="loadApp('${app.filename}')">
            <div class="d-flex justify-content-between align-items-center mb-1">
                <strong class="font-monospace text-primary small">${app.filename}</strong>
                <span class="badge bg-secondary-lt" style="font-size: 10px;">${app.type || 'app'}</span>
            </div>
            <div class="text-muted text-truncate mb-2" style="font-size: 11px;">${app.title || app.description || 'IoT App'}</div>
            <div class="d-flex gap-1 justify-content-end">
                <button class="btn btn-xs btn-outline-primary" onclick="loadApp('${app.filename}')">Edit</button>
                <button class="btn btn-xs btn-success" onclick="activateAppByName('${app.filename}')">Run</button>
                <button class="btn btn-xs btn-outline-danger" onclick="deleteAppByName('${app.filename}')">&times;</button>
            </div>
        </div>
    `).join('');
}

window.loadApp = function(filename) {
    fetch(`/api/apps/${filename}`)
        .then(r => r.json())
        .then(async (app) => {
            currentEditingFilename = app.filename || filename;
            document.getElementById("app-input-filename").value = currentEditingFilename;
            document.getElementById("editor-title-display").innerHTML = `App Canvas: <b>${currentEditingFilename}</b>`;
            document.getElementById("editor-filename-badge").textContent = currentEditingFilename;
            document.getElementById("app-input-type").value = app.type || "sequential";
            document.getElementById("app-code-preview").value = app.code || "";

            // Deserialization: if graph json exists, load into Rete
            if (app.graph && app.graph.nodes && Object.keys(app.graph.nodes).length > 0) {
                await reteEditor.fromJSON(app.graph);
            } else {
                // Synthesize nodes from code
                reteEditor.clear();
                if ((app.code || "").includes("THEN")) {
                    const n1 = await reteComponents.service.createNode({ serviceName: "Boot_Diagnostics" });
                    n1.position = [80, 100];
                    const n2 = await reteComponents.order.createNode();
                    n2.position = [330, 100];
                    const n3 = await reteComponents.service.createNode({ serviceName: "Read_Distance" });
                    n3.position = [580, 100];
                    reteEditor.addNode(n1);
                    reteEditor.addNode(n2);
                    reteEditor.addNode(n3);
                    reteEditor.connect(n1.outputs.get("out"), n2.inputs.get("prev"));
                    reteEditor.connect(n2.outputs.get("next"), n3.inputs.get("in"));
                } else if ((app.code || "").includes("IF")) {
                    const n1 = await reteComponents.service.createNode({ serviceName: "Read_Distance" });
                    n1.position = [80, 100];
                    const n2 = await reteComponents.condition.createNode({ op: "<", thresh: 10 });
                    n2.position = [330, 100];
                    const n3 = await reteComponents.service.createNode({ serviceName: "Set_Red_LED" });
                    n3.position = [600, 70];
                    const n4 = await reteComponents.service.createNode({ serviceName: "Set_Green_LED" });
                    n4.position = [600, 200];
                    reteEditor.addNode(n1);
                    reteEditor.addNode(n2);
                    reteEditor.addNode(n3);
                    reteEditor.addNode(n4);
                    reteEditor.connect(n1.outputs.get("out"), n2.inputs.get("in"));
                    reteEditor.connect(n2.outputs.get("then"), n3.inputs.get("in"));
                    reteEditor.connect(n2.outputs.get("else"), n4.inputs.get("in"));
                }
            }
            reteEditor.view.resize();
            fetchSavedApps();
        });
};

window.activateAppByName = function(filename) {
    fetch(`/api/apps/${filename}/activate`, { method: "POST" })
        .then(r => r.json())
        .then(() => fetchStatus());
};

window.deleteAppByName = function(filename) {
    if (!confirm(`Permanently delete '${filename}' from the Atlas working directory?`)) return;
    fetch(`/api/apps/${filename}`, { method: "DELETE" })
        .then(r => r.json())
        .then(() => {
            fetchSavedApps();
            fetchStatus();
        });
};

// ============================================================
// Fixed Bottom Status Panel Controls
// ============================================================
function initStatusControls() {
    document.getElementById("btn-clear-console").addEventListener("click", () => {
        document.getElementById("live-console-log").innerHTML = "";
    });

    document.getElementById("btn-emergency-turn-off").addEventListener("click", () => {
        fetch("/api/turn_off", { method: "POST" })
            .then(r => r.json())
            .then(() => fetchStatus());
    });
}

function renderStatus(statusData) {
    const tbody = document.getElementById("status-apps-body");
    if (!tbody) return;

    const apps = statusData.apps || [];
    if (apps.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="text-muted small py-1">No applications active. Activate an app from the Apps tab.</td></tr>';
        return;
    }

    tbody.innerHTML = apps.map(app => {
        let badgeClass = "bg-secondary";
        if (app.status === "active") badgeClass = "bg-success";
        else if (app.status === "stopped") badgeClass = "bg-danger";
        else if (app.status === "completed") badgeClass = "bg-primary";

        const canStop = app.status === "active";

        return `
            <tr>
                <td><strong class="font-monospace small text-primary">${app.name}</strong></td>
                <td><span class="small">${app.start_time || "-"}</span></td>
                <td><span class="small">${app.end_time || "-"}</span></td>
                <td><span class="badge ${badgeClass} text-uppercase" style="font-size: 10px;">${app.status}</span></td>
                <td class="text-end">
                    ${canStop ? `
                        <button class="btn btn-xs btn-danger" onclick="stopAppByName('${app.name}')">STOP</button>
                    ` : `
                        <button class="btn btn-xs btn-outline-success" onclick="activateAppByName('${app.name}')">Restart</button>
                    `}
                </td>
            </tr>
        `;
    }).join('');
}

window.stopAppByName = function(name) {
    fetch(`/api/apps/${name}/stop`, { method: "POST" })
        .then(r => r.json())
        .then(() => fetchStatus());
};
