// App shell: map, base map styles, page theme, and tab switching.
let currentTab = "planner";
const DEFAULT_VIEW = [24.5854, 73.7125]; // Udaipur. Change to your city if you like.

const map = L.map("map").setView(DEFAULT_VIEW, 12);

const BASE_LAYERS = {
  street: L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: "&copy; OpenStreetMap contributors",
  }),
  satellite: L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 19, attribution: "Imagery &copy; Esri, Maxar, Earthstar Geographics",
  }),
  light: L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
    maxZoom: 19, subdomains: "abcd", attribution: "&copy; OpenStreetMap &copy; CARTO",
  }),
  dark: L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
    maxZoom: 19, subdomains: "abcd", attribution: "&copy; OpenStreetMap &copy; CARTO",
  }),
};
let baseLayer = BASE_LAYERS.street.addTo(map);

function setBaseLayer(name) {
  map.removeLayer(baseLayer);
  baseLayer = BASE_LAYERS[name].addTo(map);
  baseLayer.bringToBack();
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.getElementById("theme").textContent = theme === "dark" ? "☀️" : "🌙";
}

function showTab(name) {
  currentTab = name;
  document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
  document.getElementById("planner").classList.toggle("hidden", name !== "planner");
  document.getElementById("forecast").classList.toggle("hidden", name !== "forecast");
  if (name === "forecast") Forecast.activate();
  else Forecast.deactivate();
}

document.getElementById("layer").onchange = e => setBaseLayer(e.target.value);
document.getElementById("theme").onclick = () =>
  setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
document.querySelectorAll(".tab").forEach(b => b.onclick = () => showTab(b.dataset.tab));

// Start the map at the user's location if they allow it
if (navigator.geolocation) {
  navigator.geolocation.getCurrentPosition(
    p => map.setView([p.coords.latitude, p.coords.longitude], 13),
    () => {},
    { timeout: 5000 },
  );
}

Planner.init();
Forecast.init();
showTab("planner");

// Refresh the forecast every 5 minutes while it is on screen
setInterval(() => { if (currentTab === "forecast") Forecast.refresh(); }, 5 * 60 * 1000);
