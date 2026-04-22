const tokenEl = document.getElementById("token");
const actorEl = document.getElementById("actor");
const metricsEl = document.getElementById("metrics");
const failedBody = document.getElementById("failedBody");

function getAuthHeaders() {
  const token = localStorage.getItem("adminToken") || "";
  const actor = localStorage.getItem("adminActor") || "";
  return {
    "Content-Type": "application/json",
    "X-Admin-Token": token,
    "X-Admin-Actor": actor,
  };
}

function saveAuth() {
  localStorage.setItem("adminToken", tokenEl.value.trim());
  localStorage.setItem("adminActor", actorEl.value.trim());
}

function renderMetrics(data) {
  const cards = [
    ["Queue depth", data.queue_depth],
    ["Processing", data.processing],
    ["Failed", data.failed],
    ["Completed", data.completed],
    ["Stuck", data.stuck_jobs],
    ["Success rate", `${((data.success_rate || 0) * 100).toFixed(1)}%`],
  ];
  metricsEl.innerHTML = cards.map(([k, v]) => (
    `<div class="metric-card"><div class="k">${k}</div><div class="v">${v}</div></div>`
  )).join("");
}

function renderFailedJobs(items) {
  failedBody.innerHTML = items.map((job) => `
    <tr>
      <td><input type="checkbox" class="job-check" value="${job.id}"></td>
      <td>${job.id}</td>
      <td>${job.doc_id || "-"}</td>
      <td>${job.status || "-"}</td>
      <td>${job.retry_count || 0}</td>
      <td><div class="err-snippet" title="${(job.error || "").replace(/"/g, "&quot;")}">${job.error || "-"}</div></td>
      <td><button class="retry-btn" data-id="${job.id}">Retry</button></td>
    </tr>
  `).join("");

  document.querySelectorAll(".retry-btn").forEach((btn) => {
    btn.addEventListener("click", () => retrySingle(btn.dataset.id));
  });
}

async function api(path, options = {}) {
  const resp = await fetch(path, {
    ...options,
    headers: { ...getAuthHeaders(), ...(options.headers || {}) },
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body.error || `HTTP ${resp.status}`);
  }
  return resp.json();
}

async function loadMetrics() {
  const data = await api("/api/v1/admin/metrics");
  renderMetrics(data);
}

async function loadFailedJobs() {
  const data = await api("/api/v1/admin/failed-jobs?limit=50&offset=0");
  renderFailedJobs(data.items || []);
}

async function retrySingle(id) {
  await api(`/api/v1/admin/failed-jobs/${id}/retry`, { method: "POST" });
  await Promise.all([loadMetrics(), loadFailedJobs()]);
}

async function retrySelected() {
  const ids = Array.from(document.querySelectorAll(".job-check:checked")).map((c) => c.value);
  if (!ids.length) return;
  await api("/api/v1/admin/failed-jobs/retry-bulk", {
    method: "POST",
    body: JSON.stringify({ ids, max_items: 100 }),
  });
  await Promise.all([loadMetrics(), loadFailedJobs()]);
}

async function refreshAll() {
  try {
    await Promise.all([loadMetrics(), loadFailedJobs()]);
  } catch (e) {
    alert(`Admin API error: ${e.message}`);
  }
}

document.getElementById("saveAuth").addEventListener("click", () => {
  saveAuth();
  refreshAll();
});
document.getElementById("refresh").addEventListener("click", refreshAll);
document.getElementById("retrySelected").addEventListener("click", retrySelected);

tokenEl.value = localStorage.getItem("adminToken") || "";
actorEl.value = localStorage.getItem("adminActor") || "admin";
refreshAll();
setInterval(refreshAll, 5000);
