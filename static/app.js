
"use strict";

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => document.querySelectorAll(selector);

const state = {
  currentPage: "dashboard",
  health: null,
  selectedImage: null
};

async function api(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: {
      ...(options.body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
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

  if (!element) return;

  element.textContent = message;
  element.className = `message ${type}`;
}

function showImageMessage(message, type = "") {
  const element = $("#image-message");

  if (!element) return;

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
    settings: "Settings",
    "image-intelligence": "Image Intelligence"
  };

  const heading = $("#page-heading");
  if (heading) heading.textContent = headings[page] || page;

  const sidebar = $("#sidebar");
  if (sidebar) sidebar.classList.remove("open");

  if (page === "history") loadHistory();
  if (page === "dashboard") loadDashboard();
  if (page === "settings") loadHealth();
}

function renderEmpty(container, message) {
  if (!container) return;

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
    makeElement("p", "", item.purpose || "Professional research")
  );

  const date = item.created_at
    ? new Date(item.created_at).toLocaleString()
    : "Date unavailable";

  card.appendChild(makeElement("small", "muted", date));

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

      card.appendChild(makeElement("h3", "", item.title));
      card.appendChild(makeElement("p", "", `Source: ${item.source}`));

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

  if (!section || !container) return;

  section.hidden = false;
  container.replaceChildren();

  container.appendChild(
    makeElement(
      "p",
      "muted",
      `${data.results.length} results found. These are public-source leads, not verified identities.`
    )
  );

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

    card.appendChild(makeElement("h3", "", item.title));
    card.appendChild(makeElement("p", "", item.source));

    card.appendChild(
      makeElement(
        "p",
        "score",
        `Source relevance: ${item.relevance_score}%`
      )
    );

    card.appendChild(
      makeElement("p", "muted", item.confidence_label)
    );

    const link = makeElement("a", "", "Visit original source ↗");
    link.href = item.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";

    card.appendChild(link);
    container.appendChild(card);
  });

  if (data.provider_errors?.length) {
    container.appendChild(
      makeElement(
        "p",
        "notice",
        `Some providers reported errors: ${data.provider_errors.join("; ")}`
      )
    );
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

/* IMAGE INTELLIGENCE */

function initialiseImageIntelligence() {
  const fileInput = $("#image-file");
  const form = $("#image-form");

  if (!fileInput || !form) return;

  fileInput.addEventListener("change", () => {
    const file = fileInput.files?.[0];

    state.selectedImage = null;

    if (!file) {
      const name = $("#image-file-name");
      if (name) name.textContent = "No image selected";
      showImageMessage("");
      return;
    }

    const allowedTypes = [
      "image/jpeg",
      "image/png",
      "image/webp",
      "image/tiff"
    ];

    if (!allowedTypes.includes(file.type)) {
      fileInput.value = "";
      showImageMessage(
        "Unsupported image type. Please choose a JPEG, PNG, WebP or TIFF image.",
        "error"
      );
      return;
    }

    const maxSize = 10 * 1024 * 1024;

    if (file.size > maxSize) {
      fileInput.value = "";
      showImageMessage(
        "The image is too large. Please select an image smaller than 10 MB.",
        "error"
      );
      return;
    }

    state.selectedImage = file;

    const name = $("#image-file-name");

    if (name) {
      name.textContent = `${file.name} (${(file.size / 1024 / 1024).toFixed(2)} MB)`;
    }

    showImageMessage(
      "Image selected. Confirm that you have permission to analyse this image.",
      "success"
    );
  });

  form.addEventListener("submit", submitImageAnalysis);
}

async function submitImageAnalysis(event) {
  event.preventDefault();

  const fileInput = $("#image-file");
  const consent = $("#image-consent");
  const button = $("#image-submit-button");
  const resultsSection = $("#image-results-section");
  const resultsList = $("#image-results-list");

  const file = state.selectedImage;

  if (!file) {
    showImageMessage("Please select an image first.", "error");
    return;
  }

  if (!consent || !consent.checked) {
    showImageMessage(
      "Please confirm that you have permission to analyse this image.",
      "error"
    );
    return;
  }

  const formData = new FormData();
  formData.append("file", file);
  formData.append("consent_confirmed", "true");

  button.disabled = true;
  button.textContent = "Analysing image...";
  showImageMessage("Submitting your image for analysis. Please wait.");

  if (resultsSection) resultsSection.hidden = true;
  if (resultsList) resultsList.replaceChildren();

  try {
    const data = await api("/api/images/analyze", {
      method: "POST",
      body: formData
    });

    renderImageResults(data);

    showImageMessage("Image analysis completed.", "success");

  } catch (error) {
    if (error.message.includes("404")) {
      showImageMessage(
        "The image-analysis backend is not installed yet. The frontend is ready; the next step is to add the backend endpoint.",
        "notice"
      );
    } else {
      showImageMessage(error.message, "error");
    }

  } finally {
    button.disabled = false;
    button.textContent = "Analyse image";
  }
}

function renderImageResults(data) {
  const section = $("#image-results-section");
  const container = $("#image-results-list");

  if (!section || !container) return;

  container.replaceChildren();

  const addResult = (heading, value) => {
    if (value === undefined || value === null || value === "") {
      return;
    }

    const card = makeElement("article", "record-card");
    card.appendChild(makeElement("h3", "", heading));

    if (Array.isArray(value)) {
      if (!value.length) {
        card.appendChild(
          makeElement("p", "muted", "No information found.")
        );
      } else {
        const list = makeElement("ul", "");

        value.forEach(item => {
          list.appendChild(
            makeElement(
              "li",
              "",
              typeof item === "object" ? JSON.stringify(item) : item
            )
          );
        });

        card.appendChild(list);
      }
    } else if (typeof value === "object") {
      const list = makeElement("ul", "");

      Object.entries(value).forEach(([key, item]) => {
        list.appendChild(
          makeElement("li", "", `${key}: ${String(item)}`)
        );
      });

      card.appendChild(list);
    } else {
      card.appendChild(makeElement("p", "", value));
    }

    container.appendChild(card);
  };

  addResult("Image information", data.image_properties);
  addResult("EXIF metadata", data.exif);
  addResult("Text detected (OCR)", data.ocr_text);
  addResult("Objects and scenes", data.objects);
  addResult("Image quality", data.image_quality);

  addResult(
    "Privacy and safety",
    data.privacy_notice ||
      "This tool does not identify people or match faces to identities."
  );

  if (!container.children.length) {
    renderEmpty(container, "The analysis returned no displayable information.");
  }

  section.hidden = false;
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

    const total = $("#total-records");
    if (total) total.textContent = data.items.length;

    if (!container) return;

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

/* LIVE PROVIDER STATUS */

async function loadHealth() {
  const providerElements = {
    tavily: $("#tavily-status"),
    brave: $("#brave-status"),
    google_cse: $("#google-status")
  };

  try {
    const data = await api("/api/health");

    state.health = data;

    const providers = data.providers || {};

    const tavily = Boolean(providers.tavily);
    const brave = Boolean(providers.brave);
    const google = Boolean(providers.google_cse);

    const providerCount = Number(tavily) +
      Number(brave) +
      Number(google);

    const systemStatus = $("#system-status");
    const healthValue = $("#health-value");
    const providerCountElement = $("#provider-count");
    const settingsHealth = $("#settings-health");

    if (systemStatus) systemStatus.textContent = "Connected";
    if (healthValue) healthValue.textContent = "Online";

    if (providerCountElement) {
      providerCountElement.textContent = providerCount;
    }

    if (settingsHealth) {
      settingsHealth.textContent = "Backend connection successful.";
    }

    if (providerElements.tavily) {
      providerElements.tavily.textContent =
        tavily ? "Configured" : "Not configured";
    }

    if (providerElements.brave) {
      providerElements.brave.textContent =
        brave ? "Configured" : "Not configured";
    }

    if (providerElements.google_cse) {
      providerElements.google_cse.textContent =
        google ? "Configured" : "Not configured";
    }

  } catch (error) {
    const systemStatus = $("#system-status");
    const healthValue = $("#health-value");
    const providerCountElement = $("#provider-count");
    const settingsHealth = $("#settings-health");

    if (systemStatus) systemStatus.textContent = "Connection unavailable";
    if (healthValue) healthValue.textContent = "Offline";

    if (providerCountElement) {
      providerCountElement.textContent = "0";
    }

    if (settingsHealth) settingsHealth.textContent = error.message;

    Object.values(providerElements).forEach(element => {
      if (element) element.textContent = "Unavailable";
    });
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

  const toggle = $("#theme-toggle");

  if (toggle) {
    toggle.addEventListener("click", () => {
      document.body.classList.toggle("light-theme");

      const theme = document.body.classList.contains("light-theme")
        ? "light"
        : "dark";

      localStorage.setItem("persona-theme", theme);
    });
  }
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

  const menuToggle = $("#menu-toggle");

  if (menuToggle) {
    menuToggle.addEventListener("click", () => {
      $("#sidebar")?.classList.toggle("open");
    });
  }
}

function initialise() {
  initialiseTheme();
  initialiseNavigation();

  $("#search-form")?.addEventListener("submit", submitResearch);
  $("#clear-history")?.addEventListener("click", clearHistory);

  initialiseImageIntelligence();

  loadHealth();
  loadDashboard();
}

document.addEventListener("DOMContentLoaded", initialise);
