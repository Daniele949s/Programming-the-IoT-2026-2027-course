let url = "http://192.168.8.225:8080";

async function fetchAll() {
    try {
        const resBpm = await fetch(`${url}/bpm/`);
        const dataBpm = await resBpm.json();
        document.getElementById("current-bpm").innerText = dataBpm.bpm;

        const resMin = await fetch(`${url}/bpm/min`);
        const dataMin = await resMin.json();
        document.getElementById("min-bpm").innerText = dataMin.min;

        const resMax = await fetch(`${url}/bpm/max`);
        const dataMax = await resMax.json();
        document.getElementById("max-bpm").innerText = dataMax.max;
    } catch (e) {
        console.error(e);
    }
}

async function setBpm() {
    const input = document.getElementById("input-bpm");
    const bpm = parseInt(input.value);
    if (!bpm || isNaN(bpm)) return;

    await fetch(`${url}/bpm/`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bpm: bpm })
    });

    input.value = "";
    fetchAll();
}

async function deleteMetric(metric) {
    await fetch(`${url}/bpm/${metric}`, {
        method: "DELETE"
    });
    fetchAll();
}

window.onload = () => {
    fetchAll();
};
