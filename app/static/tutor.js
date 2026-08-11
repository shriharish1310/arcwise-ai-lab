(function () {
  const form = document.getElementById("chat-form");
  const input = document.getElementById("chat-input");
  const stream = document.getElementById("chat-stream");
  const mode = document.getElementById("mode-select");
  const quizButton = document.getElementById("quiz-button");
  const quizCard = document.getElementById("quiz-card");
  let sessionId = sessionStorage.getItem("arcwiseTutorSession");
  let busy = false;

  function scrollToBottom() {
    stream.scrollTo({ top: stream.scrollHeight, behavior: "smooth" });
  }

  function addUserMessage(content) {
    const node = document.createElement("div");
    node.className = "user-message";
    node.innerHTML = `<p class="message-label">YOU</p><div class="message-body">${renderMarkdown(content)}</div>`;
    stream.appendChild(node);
    scrollToBottom();
  }

  function addThinking() {
    const node = document.createElement("div");
    node.id = "thinking-message";
    node.className = "assistant-message";
    node.innerHTML = `<span class="assistant-avatar">A</span><div><p class="message-label">ARCWISE TUTOR</p><div class="message-body"><span class="loading-dots">Updating learner state</span></div></div>`;
    stream.appendChild(node);
    scrollToBottom();
  }

  function addAssistantMessage(data) {
    document.getElementById("thinking-message")?.remove();
    const node = document.createElement("div");
    node.className = "assistant-message";
    const takeaways = data.key_takeaways.length
      ? `<div class="takeaways"><small>KEY TAKEAWAYS</small><ul>${data.key_takeaways.map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ul></div>` : "";
    const guardrail = data.guardrail_note ? `<div class="followup">Guardrail: ${escapeHtml(data.guardrail_note)}</div>` : "";
    node.innerHTML = `
      <span class="assistant-avatar">A</span>
      <div>
        <p class="message-label">ARCWISE TUTOR <i>${escapeHtml(data.provider)}</i></p>
        <div class="message-body">
          ${renderMarkdown(data.answer)}
          ${takeaways}
          <div class="followup">${escapeHtml(data.follow_up_question)}</div>
          ${guardrail}
        </div>
        <div class="answer-meta"><span>${Math.round(data.confidence * 100)}% confidence</span><span>·</span><span>${data.grounded ? "grounded" : "limited"}</span><span>Was this useful?</span><button data-feedback="true" title="Helpful">↑</button><button data-feedback="false" title="Not helpful">↓</button></div>
      </div>`;
    node.querySelectorAll("[data-feedback]").forEach(button => button.addEventListener("click", () => sendFeedback(button.dataset.feedback === "true", button)));
    stream.appendChild(node);
    scrollToBottom();
  }

  function renderTags(targetId, values, emptyText) {
    const target = document.getElementById(targetId);
    target.innerHTML = values.length
      ? values.map(value => `<span>${escapeHtml(value)}</span>`).join("")
      : `<span class="empty-tag">${escapeHtml(emptyText)}</span>`;
  }

  function updateProfile(data) {
    const state = data.learner_state;
    document.getElementById("mastery-value").textContent = `${state.mastery_score}%`;
    document.getElementById("mastery-bar").style.width = `${state.mastery_score}%`;
    document.getElementById("topic-label").textContent = `${state.topic} · ${state.turns} adaptive turn${state.turns === 1 ? "" : "s"}`;
    document.getElementById("memory-update").textContent = data.memory_update || "Feedback incorporated into learner profile";
    renderTags("understands-list", state.understands, "No concepts confirmed yet");
    renderTags("confused-list", state.confused_about, "Review queue is clear");
    renderTags("mistakes-list", state.previous_mistakes, "No feedback recorded");
    document.getElementById("provider-label").textContent = data.provider;
  }

  async function sendMessage(message) {
    if (busy || !message.trim()) return;
    busy = true;
    addUserMessage(message);
    addThinking();
    input.value = "";
    try {
      const response = await fetch("/api/tutor/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, session_id: sessionId, mode: mode.value })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Tutor request failed");
      sessionId = data.session_id;
      sessionStorage.setItem("arcwiseTutorSession", sessionId);
      addAssistantMessage(data);
      updateProfile(data);
      quizButton.disabled = false;
    } catch (error) {
      document.getElementById("thinking-message")?.remove();
      showToast(error.message);
    } finally {
      busy = false;
      input.focus();
    }
  }

  async function sendFeedback(helpful, button) {
    if (!sessionId) return;
    try {
      const response = await fetch(`/api/tutor/sessions/${sessionId}/feedback`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ helpful })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not save feedback");
      updateProfile({ learner_state: data.learner_state, memory_update: helpful ? "Helpful response reinforced mastery" : "Added recent concepts to the review queue", provider: document.getElementById("provider-label").textContent });
      button.parentElement.querySelectorAll("button").forEach(item => item.disabled = true);
      button.textContent = helpful ? "✓ useful" : "✓ noted";
    } catch (error) { showToast(error.message); }
  }

  async function showQuiz() {
    if (!sessionId) return;
    try {
      const response = await fetch("/api/tutor/quiz", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ session_id: sessionId })
      });
      const quiz = await response.json();
      if (!response.ok) throw new Error(quiz.detail || "Quiz generation failed");
      quizCard.classList.remove("hidden");
      quizCard.innerHTML = `<header><b>CHECKPOINT · ${escapeHtml(quiz.concept.toUpperCase())}</b><button aria-label="Close quiz">×</button></header><p>${escapeHtml(quiz.question)}</p><div class="quiz-options">${quiz.options.map((option, index) => `<button data-index="${index}">${escapeHtml(option)}</button>`).join("")}</div><p class="quiz-explanation hidden"></p>`;
      quizCard.querySelector("header button").addEventListener("click", () => quizCard.classList.add("hidden"));
      quizCard.querySelectorAll(".quiz-options button").forEach(option => option.addEventListener("click", () => {
        const chosen = Number(option.dataset.index);
        option.classList.add(chosen === quiz.correct_index ? "correct" : "wrong");
        quizCard.querySelectorAll(".quiz-options button")[quiz.correct_index].classList.add("correct");
        quizCard.querySelectorAll(".quiz-options button").forEach(item => item.disabled = true);
        const explanation = quizCard.querySelector(".quiz-explanation");
        explanation.textContent = `${chosen === quiz.correct_index ? "Correct." : "Not quite."} ${quiz.explanation}`;
        explanation.classList.remove("hidden");
        sendFeedback(chosen === quiz.correct_index, option);
      }));
    } catch (error) { showToast(error.message); }
  }

  form.addEventListener("submit", event => { event.preventDefault(); sendMessage(input.value); });
  input.addEventListener("keydown", event => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); form.requestSubmit(); } });
  document.querySelectorAll("[data-prompt]").forEach(button => button.addEventListener("click", () => sendMessage(button.dataset.prompt)));
  quizButton.addEventListener("click", showQuiz);
  mode.addEventListener("change", () => showToast(`Explanation mode set to ${mode.options[mode.selectedIndex].text}`));
})();

