/* Job Application Helper — Sprint 5 frontend.
 * Auth tabs + password recovery, onboarding wizard, discovery
 * dashboard, and profile management. Talks only to the endpoints
 * in ARCHITECTURE.md:
 *   POST /api/auth/forgot-password, POST /api/auth/reset-password
 *   GET  /api/profile, PATCH /api/profile, DELETE /api/account
 *   GET  /api/onboarding, PUT /api/onboarding,
 *   GET  /api/onboarding/role-suggestions
 *   POST /api/discover
 * It reuses the helpers from app.js ($, showError, hideError,
 * errorMessage, apiFetch, saveSearchResult) — plain scripts share
 * one global scope, so those are available here.
 */
"use strict";

/* ---------- auth: tabs, show/hide, forgot/reset ---------- */

let authMode = "signin";

function setAuthMode(mode) {
  authMode = mode;
  $("tab-signin").classList.toggle("active", mode === "signin");
  $("tab-signup").classList.toggle("active", mode === "signup");
  $("tab-signin").setAttribute("aria-selected", String(mode === "signin"));
  $("tab-signup").setAttribute("aria-selected", String(mode === "signup"));
  $("auth-name-wrap").hidden = mode !== "signup";
  $("auth-confirm-wrap").hidden = mode !== "signup";
  $("login-btn").textContent = mode === "signup" ? "Create account" : "Sign in";
  $("signup-btn").hidden = mode === "signup";
  hideError($("auth-error"));
}

function wirePasswordToggle(buttonId, inputId) {
  $(buttonId).addEventListener("click", () => {
    const input = $(inputId);
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    $(buttonId).textContent = show ? "Hide" : "Show";
    $(buttonId).setAttribute("aria-label", show ? "Hide password" : "Show password");
  });
}

function wireSprint5Auth() {
  $("tab-signin").addEventListener("click", () => setAuthMode("signin"));
  $("tab-signup").addEventListener("click", () => setAuthMode("signup"));
  wirePasswordToggle("toggle-password", "auth-password");
  wirePasswordToggle("toggle-confirm", "auth-confirm");

  // Sign-up through the tab's button: the main form submit is sign-in.
  $("login-btn").addEventListener("click", (event) => {
    if (authMode === "signup") {
      event.preventDefault();
      $("signup-btn").click();
    }
  });

  $("forgot-link").addEventListener("click", () => {
    $("auth-form").hidden = true;
    $("forgot-form").hidden = false;
    $("reset-form").hidden = true;
    hideError($("forgot-error"));
    $("forgot-status").hidden = true;
  });
  $("forgot-cancel").addEventListener("click", () => {
    $("forgot-form").hidden = true;
    $("auth-form").hidden = false;
  });
  $("forgot-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    hideError($("forgot-error"));
    $("forgot-status").hidden = true;
    const email = $("forgot-email").value.trim();
    try {
      const res = await apiFetch("/api/auth/forgot-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email }),
      });
      if (!res.ok) throw new Error(await errorMessage(res, "That didn't work — please try again."));
      const data = await res.json();
      const status = $("forgot-status");
      if (data.reset_token) {
        // Dev mode only: the server returned the reset code.
        status.textContent = "Dev mode — your reset code is: " + data.reset_token +
          ". Paste it into the reset form below.";
        $("reset-token").value = data.reset_token;
        $("reset-form").hidden = false;
      } else {
        status.textContent = "If that email is registered, a reset link was created. " +
          "This app has no email service, so the link is only available in dev mode.";
      }
      status.hidden = false;
    } catch (err) {
      showError($("forgot-error"), err.message);
    }
  });
  $("reset-cancel").addEventListener("click", () => {
    $("reset-form").hidden = true;
    $("forgot-form").hidden = true;
    $("auth-form").hidden = false;
  });
  $("reset-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    hideError($("reset-error"));
    $("reset-status").hidden = true;
    const password = $("reset-password").value;
    const confirm = $("reset-confirm").value;
    if (password.length < 8) {
      showError($("reset-error"), "Password must be at least 8 characters.");
      return;
    }
    if (password !== confirm) {
      showError($("reset-error"), "Passwords do not match.");
      return;
    }
    try {
      const res = await apiFetch("/api/auth/reset-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token: $("reset-token").value.trim(),
          password: password,
          confirm_password: confirm,
        }),
      });
      if (!res.ok) throw new Error(await errorMessage(res, "That didn't work — please try again."));
      $("reset-status").textContent = "Password reset. Sign in with your new password.";
      $("reset-status").hidden = false;
      $("reset-form").hidden = true;
      $("auth-form").hidden = false;
    } catch (err) {
      showError($("reset-error"), err.message);
    }
  });

  // A reset link (?reset_token=...) opens the reset form prefilled.
  const params = new URLSearchParams(window.location.search);
  const token = params.get("reset_token");
  if (token) {
    $("auth-form").hidden = true;
    $("reset-form").hidden = false;
    $("reset-token").value = token;
  }
}

/* ---------- onboarding ---------- */

let onbLocations = [];
let onbRoles = [];

function renderChipList(ul, items, onRemove) {
  ul.textContent = "";
  items.forEach((item) => {
    const li = document.createElement("li");
    li.className = "chip";
    const text = document.createElement("span");
    text.textContent = item;
    li.appendChild(text);
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "chip-remove";
    remove.textContent = "×";
    remove.setAttribute("aria-label", "Remove " + item);
    remove.addEventListener("click", () => onRemove(item));
    li.appendChild(remove);
    ul.appendChild(li);
  });
}

function renderOnboarding() {
  renderChipList($("onb-locations"), onbLocations, (item) => {
    onbLocations = onbLocations.filter((x) => x !== item);
    renderOnboarding();
  });
  renderChipList($("onb-roles"), onbRoles, (item) => {
    onbRoles = onbRoles.filter((x) => x !== item);
    renderOnboarding();
  });
  const resumeCount = (typeof cachedResumes !== "undefined") ? cachedResumes.length : 0;
  $("onboarding-resume-status").textContent = resumeCount > 0
    ? "Resume on file: " + (cachedResumes[0].filename || "Resume") +
      ". Upload a new one in the Resumes section to replace it."
    : "No resume uploaded yet.";
}

async function loadOnboarding() {
  try {
    const res = await apiFetch("/api/onboarding");
    if (!res.ok) return;
    const data = await res.json();
    onbLocations = data.locations || [];
    onbRoles = data.roles || [];
    (data.work_arrangements || []).forEach((value) => {
      document.querySelectorAll(".onb-arrangement").forEach((box) => {
        if (box.value === value) box.checked = true;
      });
    });
    (data.employment_types || []).forEach((value) => {
      document.querySelectorAll(".onb-employment").forEach((box) => {
        if (box.value === value) box.checked = true;
      });
    });
    renderOnboarding();
    await refreshRoleSuggestions();
    renderDashboardRoles();
    if (data.locations && data.locations.length > 0) {
      $("filter-location").value = data.locations[0];
    }
  } catch (_) {
    /* Onboarding is optional; the dashboard shows its own empty state. */
  }
}

function selectedEmploymentTypes() {
  return Array.from(document.querySelectorAll(".onb-employment:checked"))
    .map((box) => box.value);
}

async function refreshRoleSuggestions() {
  const types = selectedEmploymentTypes();
  const wrap = $("onb-role-suggestions");
  wrap.textContent = "";
  if (types.length === 0) {
    const li = document.createElement("li");
    li.className = "muted";
    li.textContent = "Pick an employment type above to see suggested roles.";
    wrap.appendChild(li);
    return;
  }
  try {
    const params = new URLSearchParams({ employment_types: types.join(",") });
    const res = await apiFetch("/api/onboarding/role-suggestions?" + params.toString());
    if (!res.ok) return;
    const data = await res.json();
    (data.suggestions || []).forEach((role) => {
      const li = document.createElement("li");
      li.className = "chip suggestion";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip-add";
      btn.textContent = "+ " + role;
      btn.addEventListener("click", () => {
        if (!onbRoles.includes(role)) onbRoles.push(role);
        renderOnboarding();
      });
      li.appendChild(btn);
      wrap.appendChild(li);
    });
  } catch (_) {
    /* Suggestions are a nicety; the free-text field still works. */
  }
}

function wireOnboarding() {
  $("onb-location-add").addEventListener("click", () => {
    const value = $("onb-location-input").value.trim();
    if (value && !onbLocations.includes(value)) onbLocations.push(value);
    $("onb-location-input").value = "";
    renderOnboarding();
  });
  $("onb-role-add").addEventListener("click", () => {
    const value = $("onb-role-input").value.trim();
    if (value && !onbRoles.includes(value)) onbRoles.push(value);
    $("onb-role-input").value = "";
    renderOnboarding();
  });
  document.querySelectorAll(".onb-employment").forEach((box) => {
    box.addEventListener("change", refreshRoleSuggestions);
  });
  $("onboarding-save").addEventListener("click", async () => {
    hideError($("onboarding-error"));
    $("onboarding-status").hidden = true;
    const arrangements = Array.from(
      document.querySelectorAll(".onb-arrangement:checked")).map((b) => b.value);
    try {
      const res = await apiFetch("/api/onboarding", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          locations: onbLocations,
          work_arrangements: arrangements,
          employment_types: selectedEmploymentTypes(),
          roles: onbRoles,
          completed: onbRoles.length > 0,
        }),
      });
      if (!res.ok) {
        showError($("onboarding-error"), await errorMessage(res, "Preferences couldn't be saved."));
        return;
      }
      const status = $("onboarding-status");
      status.textContent = "Preferences saved.";
      status.hidden = false;
      renderDashboardRoles();
      await runDashboard();
    } catch (_) {
      showError($("onboarding-error"), "Couldn't reach the server. Is it running?");
    }
  });
}

/* ---------- dashboard ---------- */

let dashboardRoles = [];
let dashboardRole = null;

function renderDashboardRoles() {
  dashboardRoles = onbRoles.slice();
  const tabs = $("dashboard-role-tabs");
  tabs.textContent = "";
  if (dashboardRoles.length === 0) {
    $("dashboard-needs").hidden = false;
    return;
  }
  $("dashboard-needs").hidden = true;
  if (!dashboardRole || !dashboardRoles.includes(dashboardRole)) {
    dashboardRole = dashboardRoles[0];
  }
  dashboardRoles.forEach((role) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "role-tab" + (role === dashboardRole ? " active" : "");
    btn.setAttribute("role", "tab");
    btn.setAttribute("aria-selected", String(role === dashboardRole));
    btn.textContent = role;
    btn.addEventListener("click", () => {
      dashboardRole = role;
      renderDashboardRoles();
      runDashboard();
    });
    tabs.appendChild(btn);
  });
}

function matchBadgeClass(category) {
  if (!category) return "match-low";
  if (category.indexOf("Excellent") === 0) return "match-excellent";
  if (category.indexOf("Strong") === 0) return "match-strong";
  if (category.indexOf("Good") === 0) return "match-good";
  if (category.indexOf("Moderate") === 0) return "match-moderate";
  return "match-low";
}

function renderDashboardResults(data) {
  const list = $("dashboard-results");
  list.textContent = "";
  const status = $("dashboard-status");
  status.hidden = false;
  status.textContent = (data.results || []).length + " job(s) for “" +
    (data.searched_role || dashboardRole || "") + "” · " +
    (data.total_found || 0) + " found before verification · " +
    (data.verification ? data.verification.kept + " kept after verification" : "");

  const sourceList = $("dashboard-source-status");
  sourceList.textContent = "";
  Object.keys(data.sources || {}).forEach((name) => {
    const info = data.sources[name];
    const li = document.createElement("li");
    const badge = document.createElement("span");
    badge.className = "source-badge";
    badge.textContent = name + ": " + info.status;
    li.appendChild(badge);
    const detail = document.createElement("span");
    detail.className = "muted";
    detail.textContent = info.detail || "";
    li.appendChild(detail);
    sourceList.appendChild(li);
  });

  $("dashboard-empty").hidden = (data.results || []).length > 0;
  (data.results || []).forEach((job) => {
    const item = document.createElement("li");
    item.className = "job-card";

    const head = document.createElement("div");
    head.className = "job-card-head";
    const title = document.createElement("span");
    title.className = "job-title";
    title.textContent = job.title || "Job posting";
    head.appendChild(title);
    const badge = document.createElement("span");
    badge.className = "match-badge " + matchBadgeClass(job.match_category);
    badge.textContent = (job.match_score ?? "") + "% · " + (job.match_category || "");
    head.appendChild(badge);
    item.appendChild(head);

    const meta = document.createElement("p");
    meta.className = "job-meta";
    meta.textContent = [job.company, job.location, job.employment_type,
      job.work_arrangement, job.salary].filter(Boolean).join(" · ");
    item.appendChild(meta);

    const sourceLine = document.createElement("p");
    sourceLine.className = "job-meta";
    const sourceBadge = document.createElement("span");
    sourceBadge.className = "source-badge";
    sourceBadge.textContent = job.source || "Unknown source";
    sourceLine.appendChild(sourceBadge);
    if (job.posted_at) {
      const posted = document.createElement("span");
      posted.textContent = "Posted " + String(job.posted_at).slice(0, 10);
      sourceLine.appendChild(posted);
    }
    item.appendChild(sourceLine);

    if (job.snippet) {
      const snippet = document.createElement("p");
      snippet.className = "job-snippet";
      snippet.textContent = job.snippet.slice(0, 400);
      item.appendChild(snippet);
    }

    if (job.match) {
      const breakdown = document.createElement("details");
      breakdown.className = "inspect";
      const summary = document.createElement("summary");
      summary.textContent = "Why this score";
      breakdown.appendChild(summary);
      const parts = document.createElement("p");
      const c = job.match.components || {};
      parts.textContent = "Skills " + (c.skills ?? "") + "% · Experience " +
        (c.experience ?? "") + "% · Responsibilities " +
        (c.responsibilities ?? "") + "% · Education " +
        (c.education ?? "") + "% · Preferred " + (c.preferred ?? "") + "%.";
      breakdown.appendChild(parts);
      if (job.match.explanation) {
        const expl = document.createElement("p");
        expl.className = "muted";
        expl.textContent = job.match.explanation;
        breakdown.appendChild(expl);
      }
      item.appendChild(breakdown);
    }

    if ((job.matching_skills || []).length > 0) {
      const match = document.createElement("p");
      match.className = "job-meta";
      match.textContent = "Matching skills: " + job.matching_skills.join(", ");
      item.appendChild(match);
    }
    if ((job.missing_skills || []).length > 0) {
      const missing = document.createElement("p");
      missing.className = "job-meta";
      missing.textContent = "Missing skills: " + job.missing_skills.join(", ");
      item.appendChild(missing);
    }

    const actions = document.createElement("div");
    actions.className = "job-actions";
    if (job.apply_url) {
      const apply = document.createElement("a");
      apply.className = "apply-button";
      apply.href = job.apply_url;
      apply.target = "_blank";
      apply.rel = "noopener";
      apply.textContent = "Apply now";
      actions.appendChild(apply);
    }
    const saveBtn = document.createElement("button");
    saveBtn.type = "button";
    saveBtn.textContent = "Save as a job";
    saveBtn.addEventListener("click", () => saveSearchResult(job, saveBtn));
    actions.appendChild(saveBtn);
    item.appendChild(actions);

    list.appendChild(item);
  });
}

async function runDashboard() {
  hideError($("dashboard-error"));
  $("dashboard-loading").hidden = false;
  const minMatch = $("filter-min-match").value
    ? parseFloat($("filter-min-match").value) : null;
  try {
    const res = await apiFetch("/api/discover", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        role: dashboardRole,
        location: $("filter-location").value.trim() || null,
        employment_type: $("filter-employment").value || null,
        work_arrangement: $("filter-arrangement").value || null,
        min_match: minMatch,
        source: $("filter-source").value || null,
        posted_after: $("filter-posted-after").value || null,
        sort: $("filter-sort").value || "match",
      }),
    });
    if (!res.ok) {
      if (res.status !== 401) {
        showError($("dashboard-error"), await errorMessage(res, "The job search didn't run."));
      }
      return;
    }
    renderDashboardResults(await res.json());
  } catch (_) {
    showError($("dashboard-error"), "Couldn't reach the server. Is it running?");
  } finally {
    $("dashboard-loading").hidden = true;
  }
}

function wireDashboard() {
  $("dashboard-filters").addEventListener("submit", async (event) => {
    event.preventDefault();
    await runDashboard();
  });
}

/* ---------- profile ---------- */

async function loadProfile() {
  try {
    const res = await apiFetch("/api/profile");
    if (!res.ok) return;
    const data = await res.json();
    $("profile-name").value = data.full_name || "";
    $("profile-email").value = data.email || "";
  } catch (_) {
    /* Profile is optional; the form stays usable. */
  }
}

function wireProfile() {
  $("profile-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    hideError($("profile-error"));
    $("profile-status").hidden = true;
    try {
      const res = await apiFetch("/api/profile", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          full_name: $("profile-name").value.trim(),
          email: $("profile-email").value.trim(),
        }),
      });
      if (!res.ok) {
        showError($("profile-error"), await errorMessage(res, "Profile couldn't be saved."));
        return;
      }
      const data = await res.json();
      $("user-email").textContent = data.email;
      const status = $("profile-status");
      status.textContent = "Profile saved.";
      status.hidden = false;
    } catch (_) {
      showError($("profile-error"), "Couldn't reach the server. Is it running?");
    }
  });
  $("account-delete").addEventListener("click", () => {
    $("account-delete-confirm").hidden = false;
  });
  $("account-delete-confirm").addEventListener("click", async () => {
    hideError($("account-error"));
    try {
      const res = await apiFetch("/api/account", { method: "DELETE" });
      if (!res.ok) {
        showError($("account-error"), await errorMessage(res, "Account couldn't be deleted."));
        return;
      }
      showAuthView();
    } catch (_) {
      showError($("account-error"), "Couldn't reach the server. Is it running?");
    }
  });
}

/* ---------- boot ---------- */

window.__sprint5AfterLogin = async function (user) {
  await loadOnboarding();
  await loadProfile();
  renderOnboarding();
  if (dashboardRoles.length > 0) {
    await runDashboard();
  }
};

document.addEventListener("DOMContentLoaded", () => {
  wireSprint5Auth();
  wireOnboarding();
  wireDashboard();
  wireProfile();
});
