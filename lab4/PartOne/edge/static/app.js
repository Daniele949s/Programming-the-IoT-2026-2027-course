// Virtual Smart Space (VSS) - Lab 4 Edge Layer Dashboard & Mini-IDE Controller
// Setup: 3 Discrete LEDs (Red, Yellow, Green) + HC-SR04 Ultrasonic Distance Sensor

let loopIntervalId = null;
const LOOP_INTERVAL_MS = 400;

document.addEventListener('DOMContentLoaded', () => {
  initUI();
  fetchEdgeInfo();
  fetchServices();

  // Polling for device & service discovery (every 2.5 seconds)
  setInterval(() => {
    fetchEdgeInfo();
    fetchServices();
  }, 2500);
});

function initUI() {
  const btnRunOnce = document.getElementById('btn-run-once');
  const btnToggleLoop = document.getElementById('btn-toggle-loop');
  const btnStopLed = document.getElementById('btn-stop-led');
  const btnRefresh = document.getElementById('btn-refresh-services');
  const btnClearLogs = document.getElementById('btn-clear-logs');
  const templateButtons = document.querySelectorAll('.btn-chip');

  btnRunOnce.addEventListener('click', runApplicationOnce);
  btnToggleLoop.addEventListener('click', toggleLoopExecution);
  btnStopLed.addEventListener('click', turnOffAllLeds);
  btnRefresh.addEventListener('click', () => { fetchEdgeInfo(); fetchServices(); });
  btnClearLogs.addEventListener('click', clearTerminal);

  templateButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      const type = btn.getAttribute('data-template');
      loadTemplate(type);
    });
  });
}

// ----------------------------------------------------------------------------
// STEP 3: FETCH AND DISPLAY SERVICE VECTORS
// ----------------------------------------------------------------------------
async function fetchEdgeInfo() {
  try {
    const res = await fetch('/api/edge-info');
    if (!res.ok) return;
    const data = await res.json();
    document.getElementById('edge-ip-display').innerText = `${data.edge_ip}:${data.edge_port}`;
    document.getElementById('device-count').innerText = data.registered_devices;

    const rpiDot = document.getElementById('rpi-status-dot');
    if (data.registered_devices > 0) {
      rpiDot.className = 'status-dot green';
    } else {
      rpiDot.className = 'status-dot';
    }
  } catch (err) {
    console.warn('Edge server polling error:', err);
  }
}

async function fetchServices() {
  try {
    const res = await fetch('/api/services');
    if (!res.ok) return;
    const data = await res.json();
    renderServicesTable(data.services || []);
  } catch (err) {
    console.warn('Services fetch error:', err);
  }
}

function renderServicesTable(services) {
  const tbody = document.getElementById('services-table-body');
  if (!services || services.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="5" class="empty-state">
          Waiting for RPi to report its service vectors...
          <br><small>Start <code>sudo ./sensor &lt;EDGE_IP&gt;</code> on the Raspberry Pi</small>
        </td>
      </tr>
    `;
    return;
  }

  tbody.innerHTML = services.map(s => {
    return `
      <tr>
        <td><strong>${escapeHtml(s.rpi_id)}</strong></td>
        <td><code>${escapeHtml(s.name)}()</code></td>
        <td>${s.num_inputs}</td>
        <td><em>${escapeHtml(s.inputs)}</em></td>
        <td>
          <button class="btn-chip" onclick="insertServiceCall('${s.rpi_id}', '${s.name}', '${s.inputs}')" title="Insert into IDE">
            + Use in IDE
          </button>
        </td>
      </tr>
    `;
  }).join('');
}

window.insertServiceCall = function(rpiId, serviceName, inputs) {
  const editor = document.getElementById('ide-editor');
  let snippet = `${rpiId}.${serviceName}()`;
  if (serviceName === 'Set_LEDs' || serviceName === 'Set_LED_Color') {
    snippet = `${rpiId}.${serviceName}(1, 0, 0)`;
  } else if (serviceName.startsWith('Set_') && serviceName.endsWith('_LED')) {
    snippet = `${rpiId}.${serviceName}(1)`;
  }
  editor.value += (editor.value.length > 0 ? '\n' : '') + snippet;
  editor.focus();
};

// ----------------------------------------------------------------------------
// STEP 4 & 5: TEMPLATES & MINI-IDE SCRIPT COMPOSITION
// ----------------------------------------------------------------------------
function loadTemplate(type) {
  const editor = document.getElementById('ide-editor');
  switch (type) {
    case 'proximity-3stage':
      // Condition-based: 3-stage proximity check
      editor.value = "IF RPi_1.Read_Distance() < 5 DO RPi_1.Set_LEDs(1, 0, 0) ELSE DO RPi_1.Set_LEDs(0, 0, 1)";
      break;
    case 'stop-go':
      // Condition-based with granular services: Red on danger, Green on clear
      editor.value = "IF RPi_1.Read_Distance() < 10 DO RPi_1.Set_Red_LED(1) ELSE DO RPi_1.Set_Green_LED(1)";
      break;
    case 'order':
      // Order-based: Sequential execution
      editor.value = "RUN RPi_1.Turn_Off_LEDs() THEN RPi_1.Read_Distance()";
      break;
    case 'test-yellow':
      // Direct call: Yellow warning LED
      editor.value = "CALL RPi_1.Set_Yellow_LED(1)";
      break;
  }
  appendTerminalLog(`[IDE] Loaded preset template: ${type}`, 'info');
}

// ----------------------------------------------------------------------------
// STEP 5 & 6: EXECUTION ENGINE & LIVE DISPLAY
// ----------------------------------------------------------------------------
async function runApplicationOnce() {
  const editor = document.getElementById('ide-editor');
  const code = editor.value.trim();
  if (!code) {
    appendTerminalLog('[ERROR] IDE editor is empty! Enter a rule to run.', 'error');
    return;
  }

  try {
    const res = await fetch('/api/execute', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code })
    });

    const data = await res.json();
    if (!res.ok) {
      appendTerminalLog(`[ERROR] ${data.error || 'Execution failed'}`, 'error');
      return;
    }

    renderExecutionResult(data);

  } catch (err) {
    appendTerminalLog(`[NETWORK ERROR] Could not reach Edge orchestrator: ${err.message}`, 'error');
  }
}

function renderExecutionResult(data) {
  // Update Terminal Logs
  if (data.logs && data.logs.length > 0) {
    data.logs.forEach(line => {
      const isErr = line.includes('[ERROR]');
      const isWarn = line.includes('WARNING');
      const isSuccess = line.includes('SUCCESS') || line.includes('Result') || line.includes('Branch Selected');
      const cls = isErr ? 'error' : (isWarn ? 'warning' : (isSuccess ? 'success' : 'info'));
      appendTerminalLog(line, cls);
    });
  }

  // Update Distance Gauge
  if (data.sensor_value !== null && data.sensor_value !== undefined) {
    const val = parseFloat(data.sensor_value);
    const distDisplay = document.getElementById('distance-val');
    const distBar = document.getElementById('distance-bar');

    if (val >= 0) {
      distDisplay.innerText = val.toFixed(1);
      // Scale 0-40 cm
      const percent = Math.min(Math.max((val / 40.0) * 100, 3), 100);
      distBar.style.width = `${percent}%`;
    } else {
      distDisplay.innerText = 'Out of Range';
      distBar.style.width = '0%';
    }
  }

  // Update 3 Discrete LEDs Indicators
  if (data.led_states) {
    updateDiscreteLeds(data.led_states.red, data.led_states.yellow, data.led_states.green);
  }
}

function updateDiscreteLeds(red, yellow, green) {
  const bulbRed    = document.getElementById('virtual-led-red');
  const bulbYellow = document.getElementById('virtual-led-yellow');
  const bulbGreen  = document.getElementById('virtual-led-green');
  const caption    = document.getElementById('led-caption');

  if (red > 0)    bulbRed.className = 'led-bulb red-bulb on';
  else            bulbRed.className = 'led-bulb red-bulb off';

  if (yellow > 0) bulbYellow.className = 'led-bulb yellow-bulb on';
  else            bulbYellow.className = 'led-bulb yellow-bulb off';

  if (green > 0)  bulbGreen.className = 'led-bulb green-bulb on';
  else            bulbGreen.className = 'led-bulb green-bulb off';

  const activeNames = [];
  if (red > 0) activeNames.push('RED');
  if (yellow > 0) activeNames.push('YELLOW');
  if (green > 0) activeNames.push('GREEN');

  if (activeNames.length > 0) {
    caption.innerText = `ACTIVE: ${activeNames.join(' + ')}`;
  } else {
    caption.innerText = 'ALL LEDs OFF';
  }
}

function toggleLoopExecution() {
  const btn = document.getElementById('btn-toggle-loop');
  const liveIndicator = document.getElementById('live-indicator');

  if (loopIntervalId !== null) {
    clearInterval(loopIntervalId);
    loopIntervalId = null;
    btn.classList.remove('active');
    btn.innerText = '🔄 Start Continuous Loop (400ms)';
    liveIndicator.innerText = 'IDLE';
    liveIndicator.className = 'status-indicator';
    appendTerminalLog('[IDE] Continuous loop stopped.', 'info');
  } else {
    loopIntervalId = setInterval(runApplicationOnce, LOOP_INTERVAL_MS);
    btn.classList.add('active');
    btn.innerText = '⏸ Stop Continuous Loop';
    liveIndicator.innerText = 'LIVE RUNNING';
    liveIndicator.className = 'status-indicator running';
    appendTerminalLog('[IDE] Continuous loop started (every 400ms).', 'info');
    runApplicationOnce();
  }
}

async function turnOffAllLeds() {
  try {
    await fetch('/api/execute', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code: 'CALL RPi_1.Turn_Off_LEDs()' })
    });
    updateDiscreteLeds(0, 0, 0);
    appendTerminalLog('[IDE] All LEDs turned OFF.', 'info');
  } catch (err) {
    console.error('Error turning off LEDs:', err);
  }
}

// ----------------------------------------------------------------------------
// LOGGING & UTILS
// ----------------------------------------------------------------------------
function appendTerminalLog(msg, type = 'info') {
  const terminal = document.getElementById('ide-terminal');
  const now = new Date().toTimeString().split(' ')[0];
  const line = document.createElement('div');
  line.className = `terminal-line ${type}`;
  line.innerText = `[${now}] ${msg}`;
  terminal.appendChild(line);

  while (terminal.childNodes.length > 60) {
    terminal.removeChild(terminal.firstChild);
  }
  terminal.scrollTop = terminal.scrollHeight;
}

function clearTerminal() {
  document.getElementById('ide-terminal').innerHTML = '';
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
