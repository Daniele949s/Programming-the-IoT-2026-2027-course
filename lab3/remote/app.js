let brokerUrl = "ws://192.168.8.225:9001";
let topicBase = "metronome/fdfgroup/";

let client = mqtt.connect(brokerUrl);
let currentMode = "play";

// Handle connection
client.on("connect", () => {
    console.log("Connected to MQTT Broker via WebSocket");
    client.subscribe(topicBase + "state/#", { qos: 1 });
    client.subscribe(topicBase + "status", { qos: 1 });
    client.subscribe(topicBase + "event/beat", { qos: 0 });
});

// Handle new messages
client.on("message", (topic, message) => {
    let data = JSON.parse(message.toString());

    if (topic === topicBase + "status") {
        let badge = document.getElementById("device-status");
        if (data.status === "online") {
            badge.innerText = "Online";
            badge.className = "status-badge connected";
        } else {
            badge.innerText = "Offline";
            badge.className = "status-badge offline";
        }
    } else if (topic === topicBase + "event/beat") {
        let led = document.getElementById("beat-indicator");
        if (led) {
            led.classList.add("active");
            setTimeout(() => {
                led.classList.remove("active");
            }, 70);
        }
    } else if (topic === topicBase + "state/bpm") {
        document.getElementById("current-bpm").innerText = data.bpm;
    } else if (topic === topicBase + "state/min") {
        document.getElementById("min-bpm").innerText = data.min;
    } else if (topic === topicBase + "state/max") {
        document.getElementById("max-bpm").innerText = data.max;
    } else if (topic === topicBase + "state/mode") {
        currentMode = data.mode;
        document.getElementById("current-mode").innerText = data.mode.toUpperCase();
    }
});

// Send new BPM value
function setBpm() {
    let input = document.getElementById("input-bpm");
    let bpm = parseInt(input.value);
    if (!bpm || isNaN(bpm)) return;

    let payload = JSON.stringify({ bpm: bpm });
    client.publish(topicBase + "cmd/set_bpm", payload, { qos: 1 });

    input.value = "";
}

// Switch mode (Learn / Play)
function switchMode() {
    let nextMode = currentMode === "learn" ? "play" : "learn";
    let payload = JSON.stringify({ mode: nextMode });
    client.publish(topicBase + "cmd/set_mode", payload, { qos: 1 });
}

// Reset min/max
function resetMetric(metric) {
    let payload = JSON.stringify({ reset: true });
    client.publish(topicBase + "cmd/reset_" + metric, payload, { qos: 1 });
}

function doTap() {
    let payload = JSON.stringify({ tap: true });
    client.publish(topicBase + "cmd/tap", payload, { qos: 1 });
}

function setMin() {
    let input = document.getElementById("min-bpm").innerText.trim();
    let bpm = parseInt(input.value);
    if (!bpm || isNaN(bpm)) return;

    let payload = JSON.stringify({ bpm: bpm });
    client.publish(topicBase + "cmd/set_bpm", payload, { qos: 1 });

    input.value = "";
}


function setMax() {
    let input = document.getElementById("max-bpm").innerText.trim();
    let bpm = parseInt(input.value);
    if (!bpm || isNaN(bpm)) return;

    let payload = JSON.stringify({ bpm: bpm });
    client.publish(topicBase + "cmd/set_bpm", payload, { qos: 1 });

}