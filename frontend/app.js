const form = document.getElementById("form");
const result = document.getElementById("result");
const scoreEl = document.getElementById("score");
const aiBadge = document.getElementById("aiBadge");
const matchesEl = document.getElementById("matches");
const explanationEl = document.getElementById("explanation");
const breakdownEl = document.getElementById("breakdown");
const topFactorsEl = document.getElementById("topFactors");
const disclaimerEl = document.getElementById("disclaimer");

function pct(v) {
  if (typeof v !== "number" || Number.isNaN(v)) return "--";
  return (v * 100).toFixed(1) + "%";
}

function renderExplanation(explanation) {
  if (!explanation) {
    explanationEl.classList.add("hidden");
    return;
  }
  const breakdown = explanation.score_breakdown || {};
  explanationEl.classList.remove("hidden");
  breakdownEl.innerHTML = [
    `<span class="chip">Semantic: ${pct(breakdown.semantic)}</span>`,
    `<span class="chip">Lexical: ${pct(breakdown.lexical)}</span>`,
    `<span class="chip">AI signal: ${pct(breakdown.ai_risk)}</span>`,
  ].join("");

  topFactorsEl.innerHTML = (explanation.top_factors || [])
    .map((f) => `<li>${escapeHtml(f)}</li>`)
    .join("");
  disclaimerEl.textContent = explanation.disclaimer || "";
}

function renderOverlaps(overlapSentences) {
  const list = (overlapSentences || [])
    .filter((o) => o && o.query_sentence && o.matched_sentence)
    .map((o) => (
      `<li>${escapeHtml(o.query_sentence)} ↔ ${escapeHtml(o.matched_sentence)} ` +
      `<span class="score">(${pct(o.jaccard)})</span></li>`
    ))
    .join("");
  if (!list) return "";
  return `<ul class="overlap-list">${list}</ul>`;
}

function render(data) {
  result.classList.remove("hidden");
  scoreEl.textContent = pct(data.similarity);
  aiBadge.classList.toggle("hidden", !data.ai_generated_suspected);
  const confEl = document.getElementById("aiConf");
  if (confEl) {
    confEl.classList.toggle("hidden", !data.ai_generated_suspected || !data.ai_confidence);
    confEl.textContent = data.ai_confidence ? `(${(data.ai_confidence * 100).toFixed(0)}% conf)` : "";
  }
  renderExplanation(data.explanation);
  matchesEl.innerHTML = (data.matches || []).map(m =>
    `<li>
      <div>${escapeHtml(m.text)}</div>
      <span class="source">${escapeHtml(m.source)}</span> · <span class="score">${pct(m.score)}</span>
      ${Array.isArray(m.reasons) ? `<span class="reason">[${m.reasons.map(escapeHtml).join(", ")}]</span>` : ""}
      ${renderOverlaps(m.overlap_sentences)}
    </li>`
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
