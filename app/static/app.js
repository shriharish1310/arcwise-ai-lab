(function () {
  const toast = document.getElementById("toast");
  let toastTimer;

  window.showToast = function (message) {
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("show"), 3200);
  };

  window.escapeHtml = function (value) {
    return String(value ?? "").replace(/[&<>'"]/g, char => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;"
    })[char]);
  };

  window.renderMarkdown = function (value) {
    let safe = window.escapeHtml(value);
    safe = safe.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    safe = safe.replace(/`(.+?)`/g, "<code>$1</code>");
    return safe.split(/\n\n+/).map(block => `<p>${block.replace(/\n/g, "<br>")}</p>`).join("");
  };

  fetch("/api/health")
    .then(response => response.json())
    .then(data => {
      const label = document.getElementById("health-label");
      if (label) label.textContent = data.llm_mode.startsWith("openai") ? "LLM connected" : "Local demo ready";
    })
    .catch(() => {
      const label = document.getElementById("health-label");
      if (label) label.textContent = "API unavailable";
    });
})();

