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

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = form.text.value.trim();
  if (!text) return;
  const btn = form.querySelector('button[type="submit"]');
  btn.disabled = true;
  btn.textContent = "Processing...";
  try {
    // Try async API (Go) first; fallback to sync (Python /api/check)
    const postRes = await fetch("/api/v1/documents", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const postData = await postRes.json().catch(() => ({}));
    if (postRes.ok && postRes.status === 202 && postData.id) {
      const poll = async () => {
        const r = await fetch(`/api/v1/documents/${postData.id}`);
        const data = await r.json();
        if (data.status === "completed") {
          render({ similarity: data.similarity, ai_generated_suspected: data.ai_generated_suspected, ai_confidence: data.ai_confidence, matches: data.matches || [] });
          btn.disabled = false;
          btn.textContent = "Check";
          return;
        }
        setTimeout(poll, 500);
      };
      poll();
      return;
    }
    // Fallback: sync Python backend /api/check
    {
      const res = await fetch("/api/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      const data = await res.json();
      render(data);
      btn.disabled = false;
      btn.textContent = "Check";
    }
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
