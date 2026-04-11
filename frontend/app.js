const form = document.getElementById("form");
const result = document.getElementById("result");
const scoreEl = document.getElementById("score");
const aiBadge = document.getElementById("aiBadge");
const matchesEl = document.getElementById("matches");

function render(data) {
  result.classList.remove("hidden");
  scoreEl.textContent = (data.similarity * 100).toFixed(1) + "%";
  aiBadge.classList.toggle("hidden", !data.ai_generated_suspected);
  const confEl = document.getElementById("aiConf");
  if (confEl) {
    confEl.classList.toggle("hidden", !data.ai_generated_suspected || !data.ai_confidence);
    confEl.textContent = data.ai_confidence ? `(${(data.ai_confidence * 100).toFixed(0)}% conf)` : "";
  }
  matchesEl.innerHTML = (data.matches || []).map(m =>
    `<li><div>${escapeHtml(m.text)}</div><span class="source">${escapeHtml(m.source)}</span> · <span class="score">${(m.score * 100).toFixed(1)}%</span></li>`
  ).join("");
}

function escapeHtml(s) {
  const div = document.createElement("div");
  div.textContent = s;
  return div.innerHTML;
}

function waitViaSSE(docId, btn) {
  const es = new EventSource(`/api/v1/documents/${docId}/events`);
  es.addEventListener("status", (e) => {
    const data = JSON.parse(e.data);
    if (data.status === "completed") {
      es.close();
      render(data);
      btn.disabled = false;
      btn.textContent = "Check";
    } else if (data.status === "failed") {
      es.close();
      alert("Processing failed. Please try again.");
      btn.disabled = false;
      btn.textContent = "Check";
    }
  });
  es.addEventListener("error", () => {
    es.close();
    waitViaPolling(docId, btn);
  });
  es.addEventListener("timeout", () => {
    es.close();
    alert("Processing timed out.");
    btn.disabled = false;
    btn.textContent = "Check";
  });
}

function waitViaPolling(docId, btn) {
  const poll = async () => {
    try {
      const r = await fetch(`/api/v1/documents/${docId}`);
      const data = await r.json();
      if (data.status === "completed") {
        render(data);
        btn.disabled = false;
        btn.textContent = "Check";
        return;
      }
      if (data.status === "failed") {
        alert("Processing failed. Please try again.");
        btn.disabled = false;
        btn.textContent = "Check";
        return;
      }
    } catch (_) { /* retry */ }
    setTimeout(poll, 500);
  };
  poll();
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = form.text.value.trim();
  if (!text) return;
  const btn = form.querySelector('button[type="submit"]');
  btn.disabled = true;
  btn.textContent = "Processing...";
  try {
    const postRes = await fetch("/api/v1/documents", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const postData = await postRes.json().catch(() => ({}));
    if (postRes.ok && postRes.status === 202 && postData.id) {
      if (typeof EventSource !== "undefined") {
        waitViaSSE(postData.id, btn);
      } else {
        waitViaPolling(postData.id, btn);
      }
      return;
    }
    // Fallback: sync Python backend /api/check
    const res = await fetch("/api/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await res.json();
    render(data);
    btn.disabled = false;
    btn.textContent = "Check";
  } catch (err) {
    alert("Error: " + err.message);
    btn.disabled = false;
    btn.textContent = "Check";
  }
});

document.getElementById("mock").addEventListener("click", async () => {
  const res = await fetch("/api/mock");
  const data = await res.json();
  render(data);
});
