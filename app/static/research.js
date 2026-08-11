(function () {
  const sampleButton = document.getElementById("sample-button");
  const fileInput = document.getElementById("file-input");
  const sourceList = document.getElementById("source-list");
  const form = document.getElementById("research-form");
  const input = document.getElementById("research-input");
  const empty = document.getElementById("answer-empty");
  const result = document.getElementById("answer-result");
  const traceList = document.getElementById("trace-list");
  let sessionId = null;
  let busy = false;

  function renderSession(data) {
    sessionId = data.session_id;
    document.getElementById("document-count").textContent = data.documents.length;
    document.getElementById("source-count").textContent = data.documents.length;
    if (!data.documents.length) {
      sourceList.innerHTML = `<p class="empty-state">No documents indexed yet.</p>`;
      return;
    }
    sourceList.innerHTML = data.documents.map(doc => `
      <div class="source-item"><span>${doc.filename.toLowerCase().endsWith(".pdf") ? "PDF" : "TXT"}</span><div><b title="${escapeHtml(doc.filename)}">${escapeHtml(doc.filename)}</b><small>${doc.chunks} chunks · ${doc.char_count.toLocaleString()} chars</small></div></div>`).join("");
  }

  async function loadDemo(silent = false) {
    sampleButton.disabled = true;
    sampleButton.innerHTML = `<span class="loading-dots">Indexing sample papers</span>`;
    try {
      const response = await fetch("/api/research/demo", { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not load the sample papers");
      renderSession(data);
      input.value = "Compare the methodology, datasets, results, and limitations across these three papers.";
      if (!silent) showToast("Three sample papers indexed");
    } catch (error) { showToast(error.message); }
    finally {
      sampleButton.disabled = false;
      sampleButton.innerHTML = `Reset with sample papers <span>→</span>`;
    }
  }

  async function ensureSession() {
    if (sessionId) return;
    const response = await fetch("/api/research/sessions", { method: "POST" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Could not create a research session");
    renderSession(data);
  }

  async function uploadFiles(files) {
    if (!files.length) return;
    try {
      await ensureSession();
      const body = new FormData();
      body.append("session_id", sessionId);
      Array.from(files).forEach(file => body.append("files", file));
      showToast(`Uploading ${files.length} document${files.length === 1 ? "" : "s"}…`);
      const response = await fetch("/api/research/upload", { method: "POST", body });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Upload failed");
      renderSession(data.session);
      showToast(`${data.uploaded.length} document${data.uploaded.length === 1 ? "" : "s"} indexed`);
    } catch (error) { showToast(error.message); }
    finally { fileInput.value = ""; }
  }

  function showRunningTrace() {
    const names = ["Query planner", "Document retriever", "Evidence verifier", "Response generator"];
    traceList.innerHTML = names.map((name, index) => `<div class="trace-step ${index === 0 ? "running" : "idle"}"><i>${index + 1}</i><div><b>${name}</b><span>${index === 0 ? "Decomposing question…" : "Queued"}</span></div></div>`).join("");
  }

  function renderTrace(trace, supported) {
    traceList.innerHTML = trace.map((step, index) => `<div class="trace-step ${supported || index < 2 ? "complete" : "failed"}"><i>${supported || index < 2 ? "✓" : "!"}</i><div><b>${escapeHtml(step.agent)}</b><span>${escapeHtml(step.detail)}</span></div></div>`).join("");
  }

  function renderAnswer(data) {
    empty.classList.add("hidden");
    result.classList.remove("hidden");
    document.getElementById("answer-copy").innerHTML = renderMarkdown(data.answer);
    document.getElementById("summary-points").innerHTML = data.summary_points.map(item => `<li>${escapeHtml(item)}</li>`).join("") || "<li>No supported findings.</li>";
    document.getElementById("limitations-list").innerHTML = data.limitations.map(item => `<li>${escapeHtml(item)}</li>`).join("");
    document.getElementById("confidence-ring").innerHTML = `<b>${Math.round(data.confidence * 100)}%</b><span>confidence</span>`;
    document.getElementById("evidence-list").innerHTML = data.evidence.map(item => `<article class="evidence-item"><b>${escapeHtml(item.citation)} · ${Math.round(item.relevance * 100)}% match</b><p>${escapeHtml(item.excerpt)}</p><span>VERIFIED SOURCE CHUNK</span></article>`).join("") || `<p class="empty-state">No evidence passed the threshold.</p>`;
    document.getElementById("plan-list").innerHTML = data.plan.map(item => `<li>${escapeHtml(item)}</li>`).join("");
    document.getElementById("guardrail-text").textContent = data.supported ? `Answer released with ${data.evidence.length} supporting chunks via ${data.provider}.` : "Answer restricted because the evidence threshold was not met.";
    renderTrace(data.trace, data.supported);
    result.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function runResearch(query) {
    if (busy || !query.trim()) return;
    if (!sessionId) { showToast("Load or upload source documents first"); return; }
    busy = true;
    const submit = form.querySelector("button[type=submit]");
    submit.disabled = true;
    submit.innerHTML = `<span class="loading-dots">Orchestrating</span>`;
    showRunningTrace();
    try {
      const response = await fetch("/api/research/ask", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ session_id: sessionId, query })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Research request failed");
      renderAnswer(data);
    } catch (error) { showToast(error.message); }
    finally { busy = false; submit.disabled = false; submit.innerHTML = `Run research <span>↗</span>`; }
  }

  sampleButton.addEventListener("click", () => loadDemo(false));
  fileInput.addEventListener("change", () => uploadFiles(fileInput.files));
  form.addEventListener("submit", event => { event.preventDefault(); runResearch(input.value); });
  document.getElementById("toggle-evidence").addEventListener("click", event => {
    const evidence = document.getElementById("evidence-list");
    evidence.classList.toggle("hidden");
    event.currentTarget.textContent = evidence.classList.contains("hidden") ? "Show chunks" : "Hide chunks";
  });

  loadDemo(true);
})();

