// Change this value when the Flask server runs on another laptop or port.
const API_BASE_URL = (window.SMARTLEARN_API_BASE_URL || "http://127.0.0.1:5000").replace(/\/$/, "");
const USER_KEY = "smartlearnUser";
const QUIZ_KEY = "smartlearnQuiz";
const RESULT_KEY = "smartlearnLatestResult";

document.addEventListener("DOMContentLoaded", () => {
  const page = window.location.pathname.split("/").pop() || "index.html";
  const user = getUser();
  if (page !== "index.html" && !user) {
    window.location.replace("index.html");
    return;
  }
  if (page === "index.html" && user) {
    window.location.replace("dashboard.html");
    return;
  }
  if (page === "index.html") setupAuth();
  document.querySelectorAll("#logout-btn").forEach((button) => button.addEventListener("click", () => {
    localStorage.removeItem(USER_KEY); localStorage.removeItem(QUIZ_KEY); window.location.href = "index.html";
  }));
  if (page === "dashboard.html") setupDashboard(user);
  if (page === "subjects.html") setupSelection();
  if (page === "quiz.html") setupQuiz(user);
  if (page === "results.html") setupResults();
});

function getUser() {
  try { return JSON.parse(localStorage.getItem(USER_KEY) || "null"); }
  catch (_) { return null; }
}

function historyStorageKey(userId) {
  return `smartlearnHistory:${userId}`;
}

function getQuizHistory(userId) {
  const key = historyStorageKey(userId);
  try {
    const saved = localStorage.getItem(key);
    if (saved !== null) {
      const parsed = JSON.parse(saved);
      return Array.isArray(parsed) ? parsed : [];
    }
    // Migrate history from the earlier single-user frontend to this signed-in account.
    const legacy = JSON.parse(localStorage.getItem("smartlearnHistory") || "[]");
    const history = Array.isArray(legacy) ? legacy : [];
    if (history.length) localStorage.setItem(key, JSON.stringify(history));
    localStorage.removeItem("smartlearnHistory");
    return history;
  } catch (_) { return []; }
}

function saveQuizHistory(userId, history) {
  localStorage.setItem(historyStorageKey(userId), JSON.stringify(history));
}

async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers: { "Content-Type": "application/json", ...(options.headers || {}) }
    });
  } catch (_) {
    throw new Error(`Cannot reach SmartLearnAI backend at ${API_BASE_URL}. Start Flask and check the API_BASE_URL setting in js/app.js.`);
  }
  const payload = await response.json().catch(() => ({}));
  if (!response.ok || payload.success === false) throw new Error(payload.message || `Request failed (${response.status}).`);
  return payload;
}

function showMessage(element, message, isError = true) {
  if (!element) return;
  element.textContent = message;
  element.classList.toggle("error-message", isError);
  element.classList.toggle("success-message", !isError);
}

function setupAuth() {
  const form = document.getElementById("auth-form");
  const message = document.getElementById("auth-message");
  let registering = false;
  const toggle = document.getElementById("toggle-auth");
  const openLogin = () => {
    document.getElementById("landing-section").hidden = true;
    document.getElementById("auth-section").hidden = false;
    document.getElementById("email").focus();
  };
  document.querySelectorAll("[data-open-login]").forEach((button) => button.addEventListener("click", openLogin));
  document.getElementById("back-home-btn").addEventListener("click", () => {
    if (registering) toggle.click();
    document.getElementById("auth-section").hidden = true;
    document.getElementById("landing-section").hidden = false;
    showMessage(message, "", false);
    document.querySelector("[data-open-login]").focus();
  });
  toggle.addEventListener("click", (event) => {
    event.preventDefault(); registering = !registering;
    document.getElementById("name-group").hidden = !registering;
    document.getElementById("name").required = registering;
    document.getElementById("password").autocomplete = registering ? "new-password" : "current-password";
    document.getElementById("auth-title").textContent = registering ? "Create Student Account" : "Student Login";
    document.getElementById("auth-btn").textContent = registering ? "Register" : "Log In";
    document.getElementById("toggle-text").textContent = registering ? "Already have an account?" : "Don't have an account?";
    toggle.textContent = registering ? "Log In" : "Register";
    showMessage(message, "", false);
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = document.getElementById("auth-btn");
    button.disabled = true;
    showMessage(message, "Connecting…", false);
    const email = document.getElementById("email").value.trim();
    const password = document.getElementById("password").value;
    try {
      let payload;
      if (registering) {
        payload = await api("/api/register", { method: "POST", body: JSON.stringify({ name: document.getElementById("name").value.trim(), email, password }) });
        showMessage(message, "Registration successful. Signing you in…", false);
        payload = await api("/api/login", { method: "POST", body: JSON.stringify({ email, password }) });
      } else {
        payload = await api("/api/login", { method: "POST", body: JSON.stringify({ email, password }) });
      }
      localStorage.setItem(USER_KEY, JSON.stringify(payload.user));
      window.location.href = "dashboard.html";
    } catch (error) { showMessage(message, error.message); }
    finally { button.disabled = false; }
  });
}

function fillSelect(select, values, placeholder) {
  select.replaceChildren();
  const hint = document.createElement("option"); hint.value = ""; hint.textContent = placeholder; select.append(hint);
  values.forEach((value) => { const option = document.createElement("option"); option.value = value; option.textContent = value; select.append(option); });
}

function setupDashboard(user) {
  document.getElementById("nav-username").textContent = user.name;
  document.getElementById("dash-username").textContent = user.name;
  const history = getQuizHistory(user.user_id);
  const attempts = history.filter((result) => Number.isFinite(Number(result.correct_answers))
    && Number.isFinite(Number(result.total_questions)) && Number(result.total_questions) > 0);
  document.getElementById("stat-quizzes").textContent = attempts.length;
  const historyList = document.getElementById("quiz-history");
  if (attempts.length) {
    const average = attempts.reduce((sum, result) => sum + Number(result.percentage_score || 0), 0) / attempts.length;
    document.getElementById("stat-avg").textContent = `${average.toFixed(1)}%`;
    [...attempts].reverse().forEach((result) => {
      const entry = document.createElement("article");
      entry.className = "quiz-history-entry";
      const row = document.createElement("div");
      row.className = "quiz-history-row";
      const label = document.createElement("strong");
      label.textContent = `${result.language || "Quiz"} - ${result.difficulty || ""}`.trim();
      const marks = document.createElement("span");
      marks.className = "history-marks";
      marks.textContent = `${result.correct_answers} / ${result.total_questions} marks`;
      const percentage = document.createElement("span");
      percentage.className = "history-percent";
      percentage.textContent = `${result.percentage_score ?? ""}%`;
      row.append(label, marks, percentage);
      entry.append(row);
      const details = document.createElement("details");
      details.className = "history-review";
      const summary = document.createElement("summary");
      const hasReview = Array.isArray(result.review_items) && result.review_items.length > 0;
      summary.textContent = hasReview ? "Review answers" : "Review unavailable";
      details.append(summary);
      if (hasReview) {
        const review = document.createElement("div");
        review.className = "answer-review history-answer-review";
        renderAnswerReview(review, result.review_items);
        details.append(review);
      } else {
        const unavailable = document.createElement("p");
        unavailable.className = "history-review-unavailable";
        unavailable.textContent = "This quiz was saved before individual answers were recorded, so its answer review cannot be recovered. Take a new quiz to see its answers and explanations here.";
        details.append(unavailable);
      }
      entry.append(details);
      historyList.append(entry);
    });
  } else {
    const empty = document.createElement("p");
    empty.className = "muted history-empty";
    empty.textContent = "Your completed quiz marks will appear here.";
    historyList.append(empty);
  }
  const notesLinks = document.getElementById("notes-links");
  PROGRAMMING_LANGUAGES.forEach((language) => {
    const link = document.createElement("a");
    link.className = "note-link";
    link.href = `${API_BASE_URL}/api/notes?language=${encodeURIComponent(language)}`;
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = `${language} study notes (PDF)`;
    notesLinks.append(link);
  });
  const language = document.getElementById("recommend-language");
  fillSelect(language, PROGRAMMING_LANGUAGES, "Choose a language");
  document.getElementById("recommend-btn").addEventListener("click", async () => {
    const output = document.getElementById("ai-tip");
    if (!language.value) return showMessage(output, "Choose a programming language first.");
    const button = document.getElementById("recommend-btn"); button.disabled = true;
    try {
      const result = await api(`/api/recommend-difficulty?user_id=${encodeURIComponent(user.user_id)}&language=${encodeURIComponent(language.value)}`);
      showMessage(output, `${result.recommended_difficulty}: ${result.explanation}`, false);
    } catch (error) { showMessage(output, error.message); }
    finally { button.disabled = false; }
  });
  document.getElementById("delete-account-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!window.confirm("Permanently delete your SmartLearnAI account and all saved quiz results? This cannot be undone.")) return;
    const button = event.currentTarget.querySelector("button[type='submit']");
    const message = document.getElementById("delete-account-message");
    button.disabled = true;
    showMessage(message, "Verifying account and deleting saved data…", false);
    try {
      const result = await api("/api/account", {
        method: "DELETE",
        body: JSON.stringify({ user_id: user.user_id, email: user.email, password: document.getElementById("delete-password").value })
      });
      localStorage.removeItem(USER_KEY);
      localStorage.removeItem(QUIZ_KEY);
      localStorage.removeItem(RESULT_KEY);
      localStorage.removeItem(historyStorageKey(user.user_id));
      localStorage.removeItem("smartlearnHistory");
      window.alert(`${result.message} You can register again with the same email.`);
      window.location.replace("index.html");
    } catch (error) {
      showMessage(message, error.message);
      button.disabled = false;
    }
  });
}

function setupSelection() {
  const language = document.getElementById("language");
  const difficulty = document.getElementById("difficulty");
  fillSelect(language, PROGRAMMING_LANGUAGES, "Select a language");
  fillSelect(difficulty, DIFFICULTIES, "Select a difficulty");
  try {
    const saved = JSON.parse(localStorage.getItem(QUIZ_KEY) || "null");
    if (saved) { language.value = saved.language; difficulty.value = saved.difficulty; }
  } catch (_) { /* Ignore an incomplete prior quiz selection. */ }
  document.getElementById("start-quiz-btn").addEventListener("click", () => {
    const message = document.getElementById("selection-message");
    if (!language.value || !difficulty.value) return showMessage(message, "Select both a language and a difficulty.");
    const count = Number(document.getElementById("question-count").value);
    if (!Number.isInteger(count) || count < 1 || count > 70) return showMessage(message, "Choose between 1 and 70 questions.");
    localStorage.setItem(QUIZ_KEY, JSON.stringify({ language: language.value, difficulty: difficulty.value, number_of_questions: count }));
    window.location.href = "quiz.html";
  });
}

async function setupQuiz(user) {
  const config = JSON.parse(localStorage.getItem(QUIZ_KEY) || "null");
  const message = document.getElementById("quiz-message");
  if (!config) { window.location.replace("subjects.html"); return; }
  document.getElementById("quiz-subject-title").textContent = `${config.language} · ${config.difficulty}`;
  const next = document.getElementById("next-btn"); next.disabled = true;
  let questions;
  try {
    const response = await api(`/api/questions?language=${encodeURIComponent(config.language)}&difficulty=${encodeURIComponent(config.difficulty)}&number_of_questions=${encodeURIComponent(config.number_of_questions)}`);
    questions = response.questions || [];
    if (!questions.length) throw new Error("No questions are available for that selection.");
  } catch (error) { showMessage(message, error.message); return; }
  const answers = [];
  let index = 0; let selected = null; let submitting = false;
  const render = () => {
    selected = null;
    const question = questions[index];
    document.getElementById("question-progress").textContent = `Question ${index + 1} of ${questions.length}`;
    document.getElementById("question-text").textContent = question.question;
    const container = document.getElementById("options-container"); container.replaceChildren();
    ["a", "b", "c", "d"].forEach((letter) => {
      const option = document.createElement("button"); option.type = "button"; option.className = "option-btn";
      option.textContent = `${letter.toUpperCase()}. ${question[`option_${letter}`] || ""}`;
      option.addEventListener("click", () => {
        container.querySelectorAll(".option-btn").forEach((item) => item.classList.remove("selected"));
        option.classList.add("selected"); selected = letter.toUpperCase(); next.disabled = false;
      });
      container.append(option);
    });
    next.disabled = true; next.textContent = index === questions.length - 1 ? "Submit Quiz" : "Next Question";
  };
  next.addEventListener("click", async () => {
    if (selected === null || submitting) return;
    answers.push({ question_id: questions[index].question_id, selected_option: selected });
    if (index < questions.length - 1) { index++; render(); return; }
    submitting = true; next.disabled = true; showMessage(message, "Submitting answers for server evaluation…", false);
    try {
      const result = await api("/api/submit-quiz", { method: "POST", body: JSON.stringify({ user_id: user.user_id, language: config.language, difficulty: config.difficulty, submitted_answers: answers }) });
      // Fetch answer keys only after the backend has accepted and scored the quiz.
      const checks = await Promise.all(answers.map(async (answer) => {
        try {
          return await api("/api/check-answer", {
            method: "POST",
            body: JSON.stringify(answer)
          });
        } catch (_) { return null; }
      }));
      const reviewItems = questions.map((question, questionIndex) => {
        const check = checks[questionIndex];
        const answer = answers[questionIndex];
        const correctOption = check?.correct_answer || null;
        return {
          question: question.question,
          selected_option: answer.selected_option,
          selected_answer: question[`option_${answer.selected_option.toLowerCase()}`] || "",
          correct_option: correctOption,
          correct_answer: correctOption ? question[`option_${correctOption.toLowerCase()}`] || "" : "",
          explanation: check?.explanation || "",
          is_correct: typeof check?.is_correct === "boolean" ? check.is_correct : null
        };
      });
      const resultData = { ...result, language: config.language, difficulty: config.difficulty, review_items: reviewItems };
      localStorage.setItem(RESULT_KEY, JSON.stringify(resultData));
      const history = getQuizHistory(user.user_id);
      history.push(resultData);
      saveQuizHistory(user.user_id, history);
      window.location.href = "results.html";
    } catch (error) { answers.pop(); submitting = false; showMessage(message, error.message); next.textContent = "Retry Submission"; next.disabled = false; }
  });
  render();
}

function setupResults() {
  let result;
  try { result = JSON.parse(localStorage.getItem(RESULT_KEY) || "null"); } catch (_) { result = null; }
  if (!result || typeof result.correct_answers !== "number") {
    showMessage(document.getElementById("result-message"), "No submitted quiz result was found. Complete a quiz first.");
    document.getElementById("result-summary").hidden = true; return;
  }
  document.getElementById("result-title").textContent = `${result.language} · ${result.difficulty} Results`;
  document.getElementById("final-score").textContent = `${result.correct_answers} / ${result.total_questions}`;
  document.getElementById("correct-count").textContent = result.correct_answers;
  document.getElementById("incorrect-count").textContent = result.incorrect_answers;
  document.getElementById("percentage-score").textContent = `${result.percentage_score}%`;
  document.getElementById("result-message").textContent = result.message || "Quiz submitted successfully.";

  const reviewItems = Array.isArray(result.review_items) ? result.review_items : [];
  if (!reviewItems.length) return;
  const section = document.getElementById("answer-review-section");
  const container = document.getElementById("answer-review");
  section.hidden = false;
  renderAnswerReview(container, reviewItems);
}

function renderAnswerReview(container, reviewItems) {
  container.replaceChildren();
  reviewItems.forEach((item, index) => {
    const card = document.createElement("article");
    card.className = `answer-review-item ${item.is_correct === true ? "correct" : item.is_correct === false ? "incorrect" : "unavailable"}`;
    const heading = document.createElement("h3");
    heading.textContent = `Question ${index + 1}`;
    const question = document.createElement("p");
    question.className = "review-question";
    question.textContent = item.question;
    card.append(heading, question);

    if (item.is_correct === null || !item.correct_option) {
      const unavailable = document.createElement("p");
      unavailable.className = "review-note";
      unavailable.textContent = "Answer details could not be loaded for this question.";
      card.append(unavailable);
    } else if (item.is_correct) {
      const correct = document.createElement("p");
      correct.className = "review-correct";
      correct.textContent = `Your answer: ${item.selected_option}. ${item.selected_answer} (Correct)`;
      card.append(correct);
    } else {
      const selected = document.createElement("p");
      selected.className = "review-selected";
      selected.textContent = `Your answer: ${item.selected_option}. ${item.selected_answer}`;
      const correct = document.createElement("p");
      correct.className = "review-correct";
      correct.textContent = `Correct answer: ${item.correct_option}. ${item.correct_answer}`;
      card.append(selected, correct);
    }

    if (item.explanation) {
      const explanation = document.createElement("p");
      explanation.className = "review-explanation";
      explanation.textContent = `Explanation: ${item.explanation}`;
      card.append(explanation);
    }
    container.append(card);
  });
}
