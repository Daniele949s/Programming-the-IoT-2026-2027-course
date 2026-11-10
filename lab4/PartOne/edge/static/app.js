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

// Run code in the IDE
function runCode() {
    const code = document.getElementById('code-editor').value.trim();
    if (!code) return;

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
