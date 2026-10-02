/**
 * IoT Metronome Dashboard - Client Logic (Lab 2 Part II)
 */

// Default to the same host if served via HTTP, or localhost:8080 if opened as a file
let defaultHost = window.location.hostname || 'localhost';
let defaultPort = '8080';
let API_BASE = localStorage.getItem('metronome_api_base') || `http://${defaultHost}:${defaultPort}`;

// Periodic polling handle
let pollInterval = null;
let currentBpmValue = 0;
let visualPulseInterval = null;

// Initialize when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    const apiInput = document.getElementById('api-url');
    if (apiInput) {
        apiInput.value = API_BASE;
    }

    // Initial fetch
    fetchAllData();

    // Start auto-refresh polling every 1.5 seconds
    startPolling();
});

// Update the API Base URL from the settings input
function updateApiBase() {
    const apiInput = document.getElementById('api-url');
    if (apiInput && apiInput.value.trim() !== '') {
        let val = apiInput.value.trim();
        // Remove trailing slash if present
        if (val.endsWith('/')) {
            val = val.slice(0, -1);
        }
        API_BASE = val;
        localStorage.setItem('metronome_api_base', API_BASE);
        showToast(`Target URL updated to: ${API_BASE}`);
        fetchAllData();
    }
}

// Fetch all metrics: current BPM, min BPM, max BPM
async function fetchAllData() {
    updateStatus('Connecting...', 'connecting');

    try {
        // Fetch current BPM
        const bpmPromise = fetch(`${API_BASE}/bpm/`, { method: 'GET' })
            .then(res => {
                if (!res.ok) throw new Error(`BPM fetch failed: ${res.status}`);
                return res.json();
            });

        // Fetch min BPM
        const minPromise = fetch(`${API_BASE}/bpm/min`, { method: 'GET' })
            .then(res => {
                if (!res.ok) throw new Error(`Min fetch failed: ${res.status}`);
                return res.json();
            });

        // Fetch max BPM
        const maxPromise = fetch(`${API_BASE}/bpm/max`, { method: 'GET' })
            .then(res => {
                if (!res.ok) throw new Error(`Max fetch failed: ${res.status}`);
                return res.json();
            });

        const [bpmData, minData, maxData] = await Promise.all([bpmPromise, minPromise, maxPromise]);

        // Update DOM elements
        const currentBpmElem = document.getElementById('current-bpm');
        const minBpmElem = document.getElementById('min-bpm');
        const maxBpmElem = document.getElementById('max-bpm');

        if (currentBpmElem && bpmData && typeof bpmData.bpm !== 'undefined') {
            currentBpmValue = bpmData.bpm;
            currentBpmElem.textContent = currentBpmValue;
            updateVisualMetronome(currentBpmValue);
        }

        if (minBpmElem && minData && typeof minData.min !== 'undefined') {
            minBpmElem.textContent = minData.min > 0 ? minData.min : '--';
        }

        if (maxBpmElem && maxData && typeof maxData.max !== 'undefined') {
            maxBpmElem.textContent = maxData.max > 0 ? maxData.max : '--';
        }

        updateStatus('Connected to Raspberry Pi', 'connected');

    } catch (err) {
        console.warn('Error fetching data from metronome:', err);
        updateStatus('Offline / Check connection', 'offline');
    }
}

// Set a new BPM via PUT /bpm/
async function setBpm(val) {
    const inputElem = document.getElementById('input-bpm');
    let bpmToSend = val;

    if (typeof bpmToSend === 'undefined' || bpmToSend === null) {
        if (!inputElem || !inputElem.value) {
            showToast('Please enter a valid BPM value', 'error');
            return;
        }
        bpmToSend = parseInt(inputElem.value, 10);
    }

    if (isNaN(bpmToSend) || bpmToSend <= 0 || bpmToSend > 400) {
        showToast('Please specify a BPM between 1 and 400', 'error');
        return;
    }

    try {
        const response = await fetch(`${API_BASE}/bpm/`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ bpm: bpmToSend })
        });

        if (response.ok) {
            showToast(`BPM set to ${bpmToSend} successfully!`, 'success');
            if (inputElem) inputElem.value = '';
            fetchAllData();
        } else {
            showToast(`Error setting BPM (Status: ${response.status})`, 'error');
        }
    } catch (err) {
        console.error('Error in setBpm:', err);
        showToast('Failed to contact metronome server', 'error');
    }
}

// Reset metric (min or max) via DELETE /bpm/min or DELETE /bpm/max
async function deleteMetric(metric) {
    if (metric !== 'min' && metric !== 'max') return;

    try {
        const response = await fetch(`${API_BASE}/bpm/${metric}`, {
            method: 'DELETE'
        });

        if (response.ok) {
            showToast(`${metric.toUpperCase()} BPM reset to 0`, 'success');
            fetchAllData();
        } else {
            showToast(`Error resetting ${metric} (Status: ${response.status})`, 'error');
        }
    } catch (err) {
        console.error(`Error deleting ${metric}:`, err);
        showToast(`Failed to reset ${metric}`, 'error');
    }
}

// Visual Pulse Indicator (mimics the Raspberry Pi green LED)
function updateVisualMetronome(bpm) {
    const visualLed = document.getElementById('visual-led');
    const visualText = document.getElementById('visual-tempo-name');

    if (visualPulseInterval) {
        clearInterval(visualPulseInterval);
        visualPulseInterval = null;
    }

    if (!visualLed) return;

    if (bpm <= 0) {
        visualLed.classList.remove('active');
        if (visualText) visualText.textContent = 'Standby (0 BPM)';
        return;
    }

    // Classical tempo indications
    if (visualText) {
        if (bpm < 60) visualText.textContent = 'Largo / Adagio';
        else if (bpm < 80) visualText.textContent = 'Andante';
        else if (bpm < 120) visualText.textContent = 'Moderato';
        else if (bpm < 160) visualText.textContent = 'Allegro';
        else visualText.textContent = 'Presto / Vivace';
    }

    const intervalMs = 60000 / bpm;
    const pulseDurationMs = Math.min(60, intervalMs / 2);

    visualPulseInterval = setInterval(() => {
        visualLed.classList.add('active');
        setTimeout(() => {
            visualLed.classList.remove('active');
        }, pulseDurationMs);
    }, intervalMs);
}

// Auto-polling helpers
function startPolling() {
    if (pollInterval) clearInterval(pollInterval);
    pollInterval = setInterval(fetchAllData, 1500);
}

function stopPolling() {
    if (pollInterval) {
        clearInterval(pollInterval);
        pollInterval = null;
    }
}

function togglePolling() {
    const toggle = document.getElementById('auto-refresh-toggle');
    if (toggle && toggle.checked) {
        startPolling();
    } else {
        stopPolling();
    }
}

// Status badge helper
function updateStatus(text, state) {
    const badge = document.getElementById('connection-status');
    if (!badge) return;

    badge.textContent = text;
    badge.className = 'status-badge ' + state;
}

// Toast notification helper
function showToast(message, type = 'info') {
    let toast = document.getElementById('toast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'toast';
        document.body.appendChild(toast);
    }

    toast.textContent = message;
    toast.className = `toast show ${type}`;

    setTimeout(() => {
        toast.className = 'toast';
    }, 3000);
}
