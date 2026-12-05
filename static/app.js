
"use strict";

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => document.querySelectorAll(selector);

const state = {
  currentPage: "dashboard",
  health: null
};

async function api(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {})
    }
  });

  let data;

  try {
    data = await response.json();
  } catch {
    data = {};
  }

  if (!response.ok) {
    throw new Error(data.detail || `Request failed (${response.status})`);
  }

  return data;
}

function escapeText(value) {
  return String(value ?? "");
}

function makeElement(tag, className, text) {
  const element = document.createElement(tag);

  if (className) element.className = className;
  if (text !== undefined) element.textContent = escapeText(text);

  return element;
}

function showMessage(message, type = "") {
  const element = $("#search-message");

  element.textContent = message;
  element.className = `message ${type}`;
}

function navigate(page) {
  const target = document.getElementById(page);

  if (!target) return;

  state.currentPage = page;

  $$(".page").forEach(section => {
    section.classList.toggle("active", section.id === page);
  });

  $$(".nav-link").forEach(button => {
    button.classList.toggle(
      "active",
      button.dataset.page === page
    );
  });

  const headings = {
    dashboard: "Dashboard",
    research: "New Research",
    history: "Research History",
    settings: "Settings"
  };

  $("#page-heading").textContent = headings[page] || page;

  $("#sidebar").classList.remove("open");

  if (page === "history") loadHistory();
  if (page === "dashboard") loadDashboard();
  if (page === "settings") loadHealth();
}

function renderEmpty(container, message) {
  container.replaceChildren(
    makeElement("p", "muted", message)
  );
}

function renderRecord(item, options = {}) {
  const card = makeElement("article", "record-card");

  card.appendChild(
    makeElement("h3", "", item.full_name || "Research record")
  );

  card.appendChild(
    makeElement("p", "", item.organization || "No organisation")
  );

  card.appendChild(
    makeElement(
      "p",
      "",
      item.purpose || "Professional research"
    )
  );

  const date = item.created_at
    ? new Date(item.created_at).toLocaleString()
    : "Date unavailable";

  card.appendChild(
    makeElement("small", "muted", date)
  );

  const actions = makeElement("div", "record-meta");

  const evidenceButton = makeElement(
    "button",
    "text-button",
    "View evidence"
  );

  evidenceButton.type = "button";
  evidenceButton.addEventListener("click", () => {
    loadEvidence(item.id, card);
  });

  actions.appendChild(evidenceButton);

  if (options.allowDelete) {
    const deleteButton = makeElement(
      "button",
      "text-button danger-text",
      "Delete"
    );

    deleteButton.type = "button";

    deleteButton.addEventListener("click", async () => {
      if (!confirm("Delete this research record and its saved evidence?")) {
        return;
      }

      try {
        await api(`/api/history/${item.id}`, {
          method: "DELETE"
        });

        await loadHistory();
        await loadDashboard();
      } catch (error) {
        alert(error.message);
      }
    });

    actions.appendChild(deleteButton);
  }

  card.appendChild(actions);

  return card;
}

async function loadEvidence(searchId, container) {
  try {
    const data = await api(
      `/api/history/${encodeURIComponent(searchId)}/evidence`
    );

    const section = makeElement("div", "record-list");

    section.appendChild(
      makeElement("h3", "", `Saved evidence (${data.items.length})`)
    );

    if (!data.items.length) {
      section.appendChild(
        makeElement("p", "muted", "No evidence was saved.")
      );
    }

    data.items.forEach(item => {
      const card = makeElement("article", "record-card");

      card.appendChild(
        makeElement("h3", "", item.title)
      );

      card.appendChild(
        makeElement("p", "", `Source: ${item.source}`)
      );

      card.appendChild(
        makeElement(
          "p",
          "score",
          `Source relevance: ${item.relevance}% — not identity confidence`
        )
      );

      const link = makeElement("a", "", "Open original source ↗");

      link.href = item.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";

      card.appendChild(link);
      section.appendChild(card);
    });

    container.appendChild(section);

  } catch (error) {
    alert(error.message);
  }
}

function renderSearchResults(data) {
  const section = $("#results-section");
  const container = $("#results-list");

  section.hidden = false;
  container.replaceChildren();

  const summary = makeElement(
    "p",
    "muted",
    `${data.results.length} results found. These are public-source leads, not verified identities.`
  );

  container.appendChild(summary);

  if (!data.results.length) {
    container.appendChild(
      makeElement(
        "p",
        "muted",
        "No results were returned. Check your provider configuration or try again later."
      )
    );

    return;
  }

  data.results.forEach(item => {
    const card = makeElement("article", "record-card");

    card.appendChild(
      makeElement("h3", "", item.title)
    );

    card.appendChild(
      makeElement("p", "", item.source)
    );

    card.appendChild(
      makeElement(
        "p",
        "score",
        `Source relevance: ${item.relevance_score}%`
      )
    );

    card.appendChild(
      makeElement(
        "p",
        "muted",
        item.confidence_label
      )
    );

    const link = makeElement(
      "a",
      "",
      "Visit original source ↗"
    );

    link.href = item.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";

    card.appendChild(link);
    container.appendChild(card);
  });

  if (data.provider_errors?.length) {
    const errors = makeElement(
      "p",
      "notice",
      `Some providers reported errors: ${data.provider_errors.join("; ")}`
    );

    container.appendChild(errors);
  }
}

async function submitResearch(event) {
  event.preventDefault();

  const form = $("#search-form");
  const button = $("#search-button");

  const categories = Array.from(
    form.querySelectorAll('input[name="categories"]:checked')
  ).map(input => input.value);

  if (!categories.length) {
    showMessage("Select at least one research category.", "error");
    return;
  }

  if (!$("#consent").checked) {
    showMessage("Please confirm your research authorisation.", "error");
    return;
  }

  const payload = {
    full_name: $("#full-name").value.trim(),
    organization: $("#organization").value.trim(),
    purpose: $("#purpose").value.trim(),
    consent_confirmed: true,
    categories
  };

  button.disabled = true;
  button.textContent = "Searching public sources...";
  showMessage("Your research request is being processed.");

  $("#results-section").hidden = true;

  try {
    const data = await api("/api/search", {
      method: "POST",
      body: JSON.stringify(payload)
    });

    renderSearchResults(data);

    showMessage(
      `Research completed. ${data.results.length} source(s) returned.`,
      "success"
    );

    await loadDashboard();

  } catch (error) {
    showMessage(error.message, "error");

  } finally {
    button.disabled = false;
    button.textContent = "⌕ Run professional research";
  }
}

async function loadHistory() {
  const container = $("#history-list");

  renderEmpty(container, "Loading research history...");

  try {
    const data = await api("/api/history");

    container.replaceChildren();

    if (!data.items.length) {
      renderEmpty(container, "No research records are available yet.");
      return;
    }

    data.items.forEach(item => {
      container.appendChild(
        renderRecord(item, { allowDelete: true })
      );
    });

  } catch (error) {
    renderEmpty(container, error.message);
  }
}

async function loadDashboard() {
  const container = $("#recent-list");

  try {
    const data = await api("/api/history");

    $("#total-records").textContent = data.items.length;

    container.replaceChildren();

    if (!data.items.length) {
      renderEmpty(container, "Your recent research will appear here.");
      return;
    }

    data.items.slice(0, 5).forEach(item => {
      container.appendChild(renderRecord(item));
    });

  } catch (error) {
    renderEmpty(container, error.message);
  }
}

async function loadHealth() {
  try {
    const data = await api("/api/health");

    state.health = data;

    const brave = Boolean(data.providers?.brave);
    const google = Boolean(data.providers?.google_cse);

    const providerCount = Number(brave) + Number(google);

    $("#system-status").textContent = "Connected";
    $("#health-value").textContent = "Online";
    $("#provider-count").textContent = providerCount;

    $("#settings-health").textContent =
      "Backend connection successful.";

    $("#brave-status").textContent =
      brave ? "Configured" : "Not configured";

    $("#google-status").textContent =
      google ? "Configured" : "Not configured";

  } catch (error) {
    $("#system-status").textContent = "Connection unavailable";
    $("#health-value").textContent = "Offline";
    $("#provider-count").textContent = "0";
    $("#settings-health").textContent = error.message;
    $("#brave-status").textContent = "Unavailable";
    $("#google-status").textContent = "Unavailable";
  }
}

async function clearHistory() {
  if (!confirm("Permanently delete all research history and saved evidence?")) {
    return;
  }

  try {
    await api("/api/history", {
      method: "DELETE"
    });

    await loadHistory();
    await loadDashboard();

    alert("Research history cleared.");

  } catch (error) {
    alert(error.message);
  }
}

function initialiseTheme() {
  const saved = localStorage.getItem("persona-theme");

  if (saved === "light") {
    document.body.classList.add("light-theme");
  }

  $("#theme-toggle").addEventListener("click", () => {
    document.body.classList.toggle("light-theme");

    const theme = document.body.classList.contains("light-theme")
      ? "light"
      : "dark";

    localStorage.setItem("persona-theme", theme);
  });
}

function initialiseNavigation() {
  $$(".nav-link").forEach(button => {
    button.addEventListener("click", () => {
      navigate(button.dataset.page);
    });
  });

  $$("[data-goto]").forEach(button => {
    button.addEventListener("click", () => {
      navigate(button.dataset.goto);
    });
  });

  $("#menu-toggle").addEventListener("click", () => {
    $("#sidebar").classList.toggle("open");
  });
}

function initialise() {
  initialiseTheme();
  initialiseNavigation();

  $("#search-form").addEventListener("submit", submitResearch);
  $("#clear-history").addEventListener("click", clearHistory);

  loadHealth();
  loadDashboard();
}

document.addEventListener("DOMContentLoaded", initialise);
