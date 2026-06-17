const state = { hours: 24, devices: [], readings: [], alerts: [], recommendations: [] };
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed");
  return data;
}

const format = (value, digits = 1) =>
  Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: digits });
const when = (value) =>
  new Date(value).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });

async function refresh() {
  try {
    const [summary, devices, readings, alerts, recommendations] = await Promise.all([
      api(`/api/summary?hours=${state.hours}`),
      api("/api/devices"),
      api(`/api/readings?hours=${state.hours}`),
      api("/api/alerts"),
      api("/api/recommendations"),
    ]);
    Object.assign(state, { devices, readings, alerts, recommendations });
    renderSummary(summary);
    renderDevices();
    renderAlerts();
    renderRecommendations();
    drawChart();
  } catch (error) {
    toast(`Connection error: ${error.message}`, true);
  }
}

function renderSummary(data) {
  $("#currentPower").textContent = format(data.current_power_kw);
  $("#energyUsed").textContent = format(data.energy_kwh);
  $("#energyCost").textContent = format(data.estimated_cost, 2);
  $("#carbonKg").textContent = format(data.carbon_kg);
  $("#deviceOnline").textContent = `${data.online_devices} of ${data.total_devices} devices online`;
  $("#periodLabel").textContent = `Across the last ${data.period_hours} hours`;
  $("#powerFactor").textContent = format(data.average_power_factor, 3);
  $("#openAlertCount").textContent = data.open_alerts;
  $("#alertBadge").textContent = data.open_alerts;
  const score = Math.max(0, Math.min(100, Math.round(data.average_power_factor * 100 - data.open_alerts * 2)));
  $("#efficiencyScore").textContent = score;
  $(".gauge").style.background =
    `conic-gradient(var(--green) 0deg, var(--green) ${score * 3.6}deg, var(--line) ${score * 3.6}deg)`;
}

function deviceRow(device) {
  const load = Math.min(100, (device.power_kw || 0) / device.rated_power * 100);
  return `<tr>
    <td><div class="device-name"><span class="device-symbol">↯</span>${escapeHtml(device.name)}</div></td>
    <td>${escapeHtml(device.location)}</td>
    <td><span class="status">${escapeHtml(device.status)}</span></td>
    <td><strong>${format(device.power_kw)} kW</strong></td>
    <td><span class="load-track"><i style="width:${load}%"></i></span>${format(load, 0)}%</td>
    <td>${format(device.temperature_c)} °C</td>
  </tr>`;
}

function renderDevices() {
  $("#overviewDevices").innerHTML = state.devices.slice(0, 6).map(deviceRow).join("");
  const query = ($("#deviceSearch")?.value || "").toLowerCase();
  const filtered = state.devices.filter((device) =>
    `${device.name} ${device.location} ${device.device_type}`.toLowerCase().includes(query));
  $("#deviceGrid").innerHTML = filtered.map((device) => `
    <article class="device-card">
      <div class="device-card-top"><span class="device-symbol">↯</span><span class="status">${device.status}</span></div>
      <h3>${escapeHtml(device.name)}</h3>
      <p>${escapeHtml(device.location)} · ${escapeHtml(device.device_type)}</p>
      <div class="device-stats">
        <div><span>LIVE DEMAND</span><strong>${format(device.power_kw)} kW</strong></div>
        <div><span>RATED POWER</span><strong>${format(device.rated_power)} kW</strong></div>
        <div><span>POWER FACTOR</span><strong>${format(device.power_factor, 3)}</strong></div>
        <div><span>TEMPERATURE</span><strong>${format(device.temperature_c)} °C</strong></div>
      </div>
      <div class="device-controls">
        <span>SIMULATED CONTROL</span>
        <button class="control-button ${device.status === "online" ? "danger" : ""}"
          data-device-control="${device.id}"
          data-action="${device.status === "online" ? "off" : "on"}">
          Switch ${device.status === "online" ? "OFF" : "ON"}
        </button>
      </div>
    </article>`).join("") || `<div class="empty">No devices match your search.</div>`;
  $$("[data-device-control]").forEach((button) => {
    button.onclick = () => controlDevice(button.dataset.deviceControl, button.dataset.action);
  });
}

function renderAlerts() {
  $("#alertList").innerHTML = state.alerts.map((alert) => `
    <div class="alert-item ${alert.status === "resolved" ? "resolved" : ""}">
      <span class="severity ${alert.severity}"></span>
      <div><h3>${escapeHtml(alert.message)}</h3><p>${escapeHtml(alert.device_name)} · ${when(alert.created_at)} · ${alert.status}</p></div>
      ${alert.status === "open" ? `<button class="resolve" data-alert="${alert.id}">Resolve</button>` : ""}
    </div>`).join("") || `<div class="empty">No alerts. Your system is operating normally.</div>`;
  $$("[data-alert]").forEach((button) => button.onclick = () => resolveAlert(button.dataset.alert));
}

function renderRecommendations() {
  const total = state.recommendations.reduce((sum, item) => sum + item.estimated_savings_kwh_month, 0);
  $("#potentialSavings").textContent = format(total, 0);
  $("#recommendationList").innerHTML = state.recommendations.map((item) => `
    <article class="recommendation">
      <span class="priority ${item.priority}">${item.priority} priority</span>
      <h3>${escapeHtml(item.title)}</h3>
      <p><strong>${escapeHtml(item.device_name)}</strong><br>${escapeHtml(item.description)}</p>
      <div class="saving"><span>Estimated impact </span> ${format(item.estimated_savings_kwh_month, 0)} kWh/month</div>
    </article>`).join("") || `<div class="panel empty">Collecting enough data to build recommendations.</div>`;
}

function drawChart() {
  const canvas = $("#powerChart");
  const rect = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  canvas.width = rect.width * ratio;
  canvas.height = rect.height * ratio;
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  const width = rect.width, height = rect.height;
  const pad = { top: 15, right: 12, bottom: 28, left: 42 };
  const buckets = new Map();
  state.readings.forEach((reading) => {
    const date = new Date(reading.recorded_at);
    const interval = state.hours <= 24 ? 30 : state.hours <= 72 ? 120 : 360;
    date.setMinutes(Math.floor(date.getMinutes() / interval) * interval, 0, 0);
    const key = date.getTime();
    if (!buckets.has(key)) buckets.set(key, 0);
    buckets.set(key, buckets.get(key) + reading.power_kw);
  });
  const points = [...buckets].sort((a, b) => a[0] - b[0]);
  if (points.length < 2) return;
  const max = Math.max(...points.map((p) => p[1])) * 1.15;
  ctx.font = "10px Inter, sans-serif";
  ctx.strokeStyle = "#213a32";
  ctx.fillStyle = "#78968b";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = pad.top + (height - pad.top - pad.bottom) * i / 4;
    ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(width - pad.right, y); ctx.stroke();
    ctx.fillText(`${Math.round(max * (1 - i / 4))}`, 7, y + 3);
  }
  const x = (i) => pad.left + i / (points.length - 1) * (width - pad.left - pad.right);
  const y = (value) => height - pad.bottom - value / max * (height - pad.top - pad.bottom);
  const gradient = ctx.createLinearGradient(0, pad.top, 0, height - pad.bottom);
  gradient.addColorStop(0, "rgba(49,230,159,.30)");
  gradient.addColorStop(1, "rgba(49,230,159,0)");
  ctx.beginPath();
  points.forEach((point, i) => i ? ctx.lineTo(x(i), y(point[1])) : ctx.moveTo(x(i), y(point[1])));
  ctx.lineTo(x(points.length - 1), height - pad.bottom);
  ctx.lineTo(x(0), height - pad.bottom);
  ctx.closePath(); ctx.fillStyle = gradient; ctx.fill();
  ctx.beginPath();
  points.forEach((point, i) => i ? ctx.lineTo(x(i), y(point[1])) : ctx.moveTo(x(i), y(point[1])));
  ctx.strokeStyle = "#31e69f"; ctx.lineWidth = 2; ctx.stroke();
  ctx.fillStyle = "#78968b";
  [0, Math.floor((points.length - 1) / 2), points.length - 1].forEach((i) => {
    const label = new Date(points[i][0]).toLocaleString([], { weekday: state.hours > 24 ? "short" : undefined, hour: "2-digit", minute: "2-digit" });
    const labelWidth = ctx.measureText(label).width;
    ctx.fillText(label, Math.max(pad.left, Math.min(x(i) - labelWidth / 2, width - labelWidth)), height - 7);
  });
}

async function resolveAlert(id) {
  await api(`/api/alerts/${id}/resolve`, { method: "POST" });
  toast("Alert resolved");
  refresh();
}

async function controlDevice(id, action) {
  try {
    const result = await api(`/api/devices/${id}/control`, {
      method: "POST",
      body: JSON.stringify({ action }),
    });
    toast(result.message);
    await refresh();
  } catch (error) {
    toast(error.message, true);
  }
}

async function createDevice(event) {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const payload = Object.fromEntries(form.entries());
  payload.rated_power = Number(payload.rated_power);
  try {
    await api("/api/devices", { method: "POST", body: JSON.stringify(payload) });
    $("#deviceDialog").close();
    event.currentTarget.reset();
    $("#formError").textContent = "";
    toast("Device connected");
    refresh();
  } catch (error) {
    $("#formError").textContent = error.message;
  }
}

function switchView(id) {
  $$(".view").forEach((view) => view.classList.toggle("active", view.id === id));
  $$(".nav-item").forEach((item) => item.classList.toggle("active", item.dataset.view === id));
  const titles = { overview: "Operations overview", devices: "Connected devices", alerts: "Alerts & anomalies", optimization: "Optimization center" };
  $("#pageTitle").textContent = titles[id];
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }[char]));
}

function toast(message, error = false) {
  const element = $("#toast");
  element.textContent = message;
  element.style.background = error ? "#ff8585" : "";
  element.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => element.classList.remove("show"), 2600);
}

$$(".nav-item").forEach((item) => item.onclick = () => switchView(item.dataset.view));
$$("[data-go]").forEach((item) => item.onclick = () => switchView(item.dataset.go));
$("#periodSelect").onchange = (event) => { state.hours = Number(event.target.value); refresh(); };
$("#deviceSearch").oninput = renderDevices;
$("#addDeviceButton").onclick = () => $("#deviceDialog").showModal();
$("#closeDialog").onclick = () => $("#deviceDialog").close();
$("#deviceForm").onsubmit = createDevice;
window.addEventListener("resize", drawChart);
refresh();
setInterval(refresh, 5000);
