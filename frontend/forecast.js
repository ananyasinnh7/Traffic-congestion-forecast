// City forecast: demo corridors with the trained model's 1 to 6 hour predictions.
const COLORS = { free: "#22c55e", moderate: "#facc15", heavy: "#f97316", severe: "#ef4444" };

const Forecast = (() => {
  const $ = id => document.getElementById(id);
  const layer = L.layerGroup();
  const lines = {};
  let data = null;
  let selectedId = null;
  let chart = null;
  let fitted = false;
  let active = false;

  const levelOf = v => (v < 30 ? "free" : v < 60 ? "moderate" : v < 80 ? "heavy" : "severe");
  const fmtTime = iso => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const valueAt = (seg, h) => (h === 0 ? seg.current : seg.forecast[h - 1].congestion);

  async function load() {
    try {
      const res = await fetch("/api/forecast?hours=6");
      if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
      data = await res.json();
      $("updated").textContent = "Updated " + new Date(data.now).toLocaleTimeString();
      if (!selectedId) selectedId = data.segments[0].id;
      render();
      if (!fitted) {
        const bounds = L.featureGroup(Object.values(lines)).getBounds();
        map.fitBounds(bounds.pad(0.15));
        fitted = true;
      }
    } catch (err) {
      $("updated").textContent = "Error: " + err.message;
    }
  }

  function render() {
    updateHorizonLabel();
    drawLines();
    renderList();
    drawChart();
  }

  function updateHorizonLabel() {
    const h = +$("horizon").value;
    $("hLabel").textContent = h === 0
      ? "Now"
      : `+${h}h (${fmtTime(data.segments[0].forecast[h - 1].time)})`;
  }

  function drawLines() {
    const h = +$("horizon").value;
    for (const seg of data.segments) {
      const color = COLORS[levelOf(valueAt(seg, h))];
      if (!lines[seg.id]) {
        lines[seg.id] = L.polyline(seg.path, { color, weight: 9, opacity: 0.9 })
          .bindTooltip(seg.name)
          .addTo(layer)
          .on("click", () => { selectedId = seg.id; render(); });
      } else {
        lines[seg.id].setStyle({ color });
      }
    }
  }

  function renderList() {
    const h = +$("horizon").value;
    const ul = $("segList");
    ul.innerHTML = "";
    const sorted = [...data.segments].sort((a, b) => valueAt(b, h) - valueAt(a, h));
    for (const seg of sorted) {
      const v = valueAt(seg, h);
      const lvl = levelOf(v);
      const li = document.createElement("li");
      li.className = "seg" + (seg.id === selectedId ? " active" : "");
      li.innerHTML = `
        <span class="dot" style="background:${COLORS[lvl]}"></span>
        <span class="name">${seg.name}</span>
        <span class="val">${Math.round(v)} <small>${lvl}</small></span>`;
      li.onclick = () => { selectedId = seg.id; render(); };
      ul.appendChild(li);
    }
  }

  function drawChart() {
    const seg = data.segments.find(s => s.id === selectedId);
    $("chartTitle").textContent = seg.name;

    const hist = seg.history;
    const fc = seg.forecast;
    const labels = [...hist.map(p => fmtTime(p.time)), ...fc.map(p => fmtTime(p.time))];
    const observed = [...hist.map(p => p.congestion), ...fc.map(() => null)];
    // The forecast line starts at the last observed point so the two lines join
    const predicted = [
      ...hist.map((p, i) => (i === hist.length - 1 ? p.congestion : null)),
      ...fc.map(p => p.congestion),
    ];

    if (chart) chart.destroy();
    chart = new Chart($("chart"), {
      type: "line",
      data: {
        labels,
        datasets: [
          { label: "Observed", data: observed, borderColor: "#2563eb", pointRadius: 0, tension: 0.3 },
          { label: "Forecast", data: predicted, borderColor: "#ef4444", borderDash: [6, 4], pointRadius: 3, tension: 0.3 },
        ],
      },
      options: {
        responsive: true,
        scales: { y: { min: 0, max: 100, title: { display: true, text: "Congestion (0-100)" } } },
        plugins: { legend: { position: "bottom" } },
      },
    });
  }

  async function loadMetrics() {
    const el = $("metrics");
    try {
      const res = await fetch("/api/metrics");
      if (!res.ok) throw new Error("no metrics");
      const m = await res.json();
      const gain = Math.round((1 - m.overall.model_mae / m.overall.baseline_mae) * 100);
      const rows = Object.entries(m.by_horizon).map(([h, v]) =>
        `<tr><td>+${h}h</td><td>${v.model_mae}</td><td>${v.baseline_mae}</td></tr>`).join("");
      el.innerHTML = `
        <h3>Model accuracy (held-out test period)</h3>
        <p>Mean absolute error: <strong>${m.overall.model_mae}</strong> points,
           vs <strong>${m.overall.baseline_mae}</strong> for the baseline (${gain}% lower error).</p>
        <table>
          <thead><tr><th>Horizon</th><th>Model MAE</th><th>Baseline MAE</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
        <p class="note">${m.note}</p>`;
    } catch {
      el.innerHTML = "<h3>Model accuracy</h3><p>No metrics yet. Run <code>python -m backend.train</code>.</p>";
    }
  }

  function activate() {
    active = true;
    layer.addTo(map);
    load();
  }

  function deactivate() {
    active = false;
    map.removeLayer(layer);
  }

  function refresh() {
    if (active) load();
  }

  function init() {
    $("horizon").addEventListener("input", () => { if (data) render(); });
    loadMetrics();
  }

  return { init, activate, deactivate, refresh };
})();
