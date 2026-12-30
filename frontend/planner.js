// Route planner: place search, transport mode, and route comparison on the map.
const Planner = (() => {
  const ROUTE_COLORS = ["#22c55e", "#3b82f6", "#a855f7", "#f97316"];
  const ICONS = { car: "🚗", motorbike: "🏍️", bicycle: "🚲", walk: "🚶" };
  const routeLayer = L.layerGroup();
  const pointLayer = L.layerGroup();

  let mode = "car";
  let from = null;
  let to = null;
  let routes = [];
  let selected = 0;

  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const setStatus = msg => { $("status").textContent = msg; };
  const shortName = p => p.name.split(",").slice(0, 2).join(",").trim();

  async function search(which) {
    const q = $(which + "Input").value.trim();
    if (q.length < 2) return setStatus("Type at least 2 characters.");
    setStatus("Searching places…");
    try {
      const res = await fetch(`/api/geocode?q=${encodeURIComponent(q)}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail);
      const list = $(which + "Suggest");
      list.innerHTML = "";
      setStatus(data.results.length ? "Pick the right place below." : "No places found. Try a more specific name.");
      for (const p of data.results) {
        const li = document.createElement("li");
        li.textContent = p.name;
        li.onclick = () => setPoint(which, p);
        list.appendChild(li);
      }
    } catch (err) {
      setStatus("Search failed: " + err.message);
    }
  }

  function setPoint(which, p) {
    const point = { lat: p.lat, lon: p.lon, name: p.name };
    if (which === "from") from = point; else to = point;
    $(which + "Input").value = shortName(point);
    $(which + "Suggest").innerHTML = "";
    drawPoints();
    if (from && to) compare();
    else setStatus(from ? "Now choose the destination." : "Now choose the start point.");
  }

  function drawPoints() {
    pointLayer.clearLayers();
    const pin = emoji => L.divIcon({ className: "pin", html: emoji, iconSize: [32, 32], iconAnchor: [16, 16] });
    if (from) L.marker([from.lat, from.lon], { icon: pin("📍") })
      .bindTooltip("Start: " + shortName(from)).addTo(pointLayer);
    if (to) L.marker([to.lat, to.lon], { icon: pin("🏁") })
      .bindTooltip("Destination: " + shortName(to)).addTo(pointLayer);
  }

  async function compare() {
    if (!from || !to) return setStatus("Choose a start point and a destination.");
    setStatus(`Finding ${ICONS[mode]} routes…`);
    $("results").innerHTML = "";
    const qs = new URLSearchParams({
      from_lat: from.lat, from_lon: from.lon, to_lat: to.lat, to_lon: to.lon, mode,
    });
    try {
      const res = await fetch("/api/route?" + qs);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail);
      routes = data.routes;
      selected = 0;
      setStatus(`${routes.length} option(s) found via ${data.source}.`);
      renderResults(data);
      drawRoutes(true);
    } catch (err) {
      routes = [];
      routeLayer.clearLayers();
      setStatus("Could not get routes: " + err.message);
    }
  }

  function renderResults(data) {
    const cards = routes.map((r, i) => {
      const badges = r.tags.map(t =>
        `<span class="badge ${t}">${t === "fastest" ? "⚡ Fastest" : "📏 Shortest"}</span>`).join("");
      const timeDelta = r.extra_min_vs_fastest > 0
        ? `<small class="delta">+${r.extra_min_vs_fastest} min vs fastest</small>` : "";
      const kmDelta = r.extra_km_vs_shortest > 0
        ? `<small class="delta">+${r.extra_km_vs_shortest} km vs shortest</small>` : "<small>&nbsp;</small>";
      const main = r.main_road_share_pct == null ? "–" : r.main_road_share_pct + "%";
      const steps = r.steps.slice(0, 60).map(s =>
        `<li>${esc(s.instruction)}${s.name ? ` on <i>${esc(s.name)}</i>` : ""} <small>${(s.distance_m / 1000).toFixed(1)} km</small></li>`
      ).join("");
      return `
        <div class="route-card ${i === selected ? "selected" : ""}" data-i="${i}" style="border-left-color:${ROUTE_COLORS[i % 4]}">
          <div class="route-head"><strong>${ICONS[mode]} Option ${i + 1}</strong> ${badges}</div>
          <div class="stats">
            <div><b>${r.estimated_min} min</b><small>est. with traffic</small>${timeDelta}</div>
            <div><b>${r.distance_km} km</b>${kmDelta}</div>
            <div><b>${main}</b><small>on main roads</small></div>
          </div>
          <p class="roads">${r.roads.length ? r.roads.map(esc).join(" → ") : "Mostly unnamed roads"}</p>
          <details><summary>Turn-by-turn (${r.steps.length} steps)</summary><ol>${steps}</ol></details>
        </div>`;
    }).join("");

    const note = data.note ? `<p class="note">💡 ${esc(data.note)}</p>` : "";
    $("results").innerHTML = `
      <h3>${ICONS[mode]} Route options</h3>
      ${note}
      <p class="hint">Times marked "est." include a rush-hour factor for the departure time. They are not live traffic. Departure: ${esc(data.departure.replace("T", " "))}</p>
      ${cards}`;

    document.querySelectorAll(".route-card").forEach(el =>
      el.addEventListener("click", () => select(+el.dataset.i)));
  }

  function select(i) {
    selected = i;
    document.querySelectorAll(".route-card").forEach((el, j) => el.classList.toggle("selected", j === i));
    drawRoutes(false);
  }

  function drawRoutes(fit) {
    routeLayer.clearLayers();
    // Draw unselected routes first so the selected one sits on top
    const order = routes.map((_, i) => i).sort((a, b) => (a === selected) - (b === selected));
    for (const i of order) {
      const r = routes[i];
      const on = i === selected;
      L.polyline(r.path, {
        color: ROUTE_COLORS[i % 4],
        weight: on ? 7 : 4,
        opacity: on ? 0.95 : 0.45,
        dashArray: on ? null : "6 6",
      })
        .bindTooltip(`Option ${i + 1}: ${r.estimated_min} min, ${r.distance_km} km`)
        .on("click", () => select(i))
        .addTo(routeLayer);
    }
    if (fit && routes.length) {
      map.fitBounds(L.latLngBounds(routes.flatMap(r => r.path)), { padding: [40, 40] });
    }
  }

  function setMode(m) {
    mode = m;
    document.querySelectorAll(".mode").forEach(b => b.classList.toggle("active", b.dataset.mode === m));
    if (from && to) compare();
  }

  function clear() {
    from = null;
    to = null;
    routes = [];
    selected = 0;
    routeLayer.clearLayers();
    pointLayer.clearLayers();
    ["from", "to"].forEach(w => {
      $(w + "Input").value = "";
      $(w + "Suggest").innerHTML = "";
    });
    $("results").innerHTML = "";
    setStatus("");
  }

  function onMapClick(e) {
    if (currentTab !== "planner") return;
    const p = { lat: e.latlng.lat, lon: e.latlng.lng,
      name: `${e.latlng.lat.toFixed(4)}, ${e.latlng.lng.toFixed(4)}` };
    if (!from) setPoint("from", p);
    else if (!to) setPoint("to", p);
    else setStatus("Both points are set. Press Clear to start again.");
  }

  function init() {
    routeLayer.addTo(map);
    pointLayer.addTo(map);
    $("fromBtn").onclick = () => search("from");
    $("toBtn").onclick = () => search("to");
    ["from", "to"].forEach(w =>
      $(w + "Input").addEventListener("keydown", e => { if (e.key === "Enter") search(w); }));
    document.querySelectorAll(".mode").forEach(b => b.onclick = () => setMode(b.dataset.mode));
    $("compare").onclick = compare;
    $("clear").onclick = clear;
    map.on("click", onMapClick);
  }

  return { init };
})();
