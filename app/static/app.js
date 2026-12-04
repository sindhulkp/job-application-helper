/* Job Application Helper — Sprint 1 frontend + Sprint 2 jobs/match/ATS.
 * Talks only to the endpoints defined in ARCHITECTURE.md:
 *   GET  /health
 *   POST /api/auth/signup, POST /api/auth/login, POST /api/auth/logout,
 *   GET  /api/auth/me
 *   POST /api/resumes, GET /api/resumes, GET /api/resumes/{id},
 *   DELETE /api/resumes/{id}
 *   POST /api/jobs, GET /api/jobs, GET /api/jobs/{id},
 *   DELETE /api/jobs/{id}, GET /api/jobs/search
 *   POST /api/match, POST /api/ats
 *   POST /api/tailor, POST /api/cover-letter
 *   GET /api/applications, POST /api/applications,
 *   PATCH /api/applications/{id}, DELETE /api/applications/{id}
 *   POST /api/demo/seed, POST /api/demo/clear
 * All /api calls send credentials (session cookie). All server/user text
 * is inserted via textContent or createElement — never innerHTML — so
 * nothing from the server can inject markup.
 */
"use strict";

const $ = (id) => document.getElementById(id);

/* Lists of my own resumes/jobs, kept so the match form can offer them. */
let cachedResumes = [];
let cachedJobs = [];

const MAX_FILE_BYTES = 5 * 1024 * 1024; // 5 MB, per the API contract

/* ---------- small helpers ---------- */

function showError(el, message) {
  el.textContent = message;
  el.hidden = false;
}

function hideError(el) {
  el.textContent = "";
  el.hidden = true;
}

/** Plain-words message from a JSON {"detail": "..."} error body. */
async function errorMessage(res, fallback) {
  try {
    const body = await res.json();
    if (body && typeof body.detail === "string" && body.detail.trim()) {
      return body.detail;
    }
  } catch (_) {
    /* not JSON — fall through to the fallback */
  }
  return fallback + " (status " + res.status + ")";
}

/** Fetch with the session cookie; 401 anywhere means "show the login view". */
async function apiFetch(url, options) {
  const res = await fetch(url, Object.assign({ credentials: "include" }, options));
  if (res.status === 401) {
    showAuthView();
  }
  return res;
}

/* ---------- views ---------- */

function showAuthView() {
  $("auth-view").hidden = false;
  $("app-view").hidden = true;
}

function showAppView(user) {
  $("auth-view").hidden = true;
  $("app-view").hidden = false;
  $("user-email").textContent = user.email;
}

/* ---------- mode banner ---------- */

async function loadHealth() {
  const banner = $("mode-banner");
  try {
    const res = await fetch("/health");
    if (!res.ok) throw new Error("status " + res.status);
    const data = await res.json();
    if (data.llm === "live") {
      banner.textContent = "Live AI";
      banner.className = "banner banner-live";
    } else if (data.llm === "mock") {
      banner.textContent =
        "Mock mode — no API key is set, so answers come from built-in templates, not live AI.";
      banner.className = "banner banner-mock";
    } else {
      banner.textContent = "Service is up (AI mode unknown)";
      banner.className = "banner banner-loading";
    }
  } catch (err) {
    banner.textContent = "Service status unavailable — the server may not be running yet.";
    banner.className = "banner banner-error";
  }
}

/* ---------- auth ---------- */

async function authRequest(path, email, password, extra) {
  const res = await apiFetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(Object.assign(
      { email: email, password: password }, extra || {}
    )),
  });
  if (!res.ok) {
    throw new Error(await errorMessage(res, "That didn't work — please try again."));
  }
  return res.json();
}

/** Sprint 5 hook: sprint5.js defines this to load onboarding,
 * dashboard roles, and the profile after sign-in. */
function afterLogin(user) {
  if (typeof window.__sprint5AfterLogin === "function") {
    window.__sprint5AfterLogin(user);
  }
}

function wireAuth() {
  const form = $("auth-form");

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    hideError($("auth-error"));
    const email = $("auth-email").value.trim();
    const password = $("auth-password").value;
    try {
      const user = await authRequest("/api/auth/login", email, password);
      showAppView(user);
      afterLogin(user);
      await loadResumes();
      await loadJobs();
      await loadApplications();
    } catch (err) {
      showError($("auth-error"), err.message);
    }
  });

  $("signup-btn").addEventListener("click", async () => {
    hideError($("auth-error"));
    const email = $("auth-email").value.trim();
    const password = $("auth-password").value;
    const fullName = $("auth-name").value.trim();
    const confirm = $("auth-confirm").value;
    if (!fullName) {
      showError($("auth-error"), "Enter your full name to sign up.");
      return;
    }
    if (!email || !password) {
      showError($("auth-error"), "Enter an email and a password to sign up.");
      return;
    }
    if (password.length < 8) {
      showError($("auth-error"), "Password must be at least 8 characters.");
      return;
    }
    if (password !== confirm) {
      showError($("auth-error"), "Passwords do not match.");
      return;
    }
    try {
      const user = await authRequest("/api/auth/signup", email, password, {
        full_name: fullName,
        confirm_password: confirm,
      });
      showAppView(user);
      afterLogin(user);
      await loadResumes();
      await loadJobs();
      await loadApplications();
    } catch (err) {
      showError($("auth-error"), err.message);
    }
  });

  $("logout-btn").addEventListener("click", async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch (_) {
      /* Logging out locally even if the request fails. */
    }
    $("auth-password").value = "";
    showAuthView();
  });
}

async function checkSession() {
  try {
    const res = await apiFetch("/api/auth/me");
    if (res.ok) {
      const user = await res.json();
      showAppView(user);
      afterLogin(user);
      await loadResumes();
      await loadJobs();
      await loadApplications();
    } else {
      showAuthView();
    }
  } catch (_) {
    showAuthView();
  }
}

/* ---------- resumes ---------- */

function skillsText(parsed) {
  if (!parsed || !Array.isArray(parsed.skills) || parsed.skills.length === 0) {
    return "No skills parsed yet.";
  }
  return "Skills: " + parsed.skills.join(", ");
}

async function loadResumes() {
  const list = $("resume-list");
  list.textContent = "";
  try {
    const res = await apiFetch("/api/resumes");
    if (!res.ok) {
      if (res.status !== 401) {
        showError($("global-error"), await errorMessage(res, "Couldn't load your resumes."));
      }
      return;
    }
    const resumes = await res.json();
    cachedResumes = resumes;
    fillMatchSelects();
    $("resume-list-empty").hidden = resumes.length > 0;
    resumes.forEach((resume) => {
      const item = document.createElement("li");

      const name = document.createElement("div");
      name.className = "resume-name";
      name.textContent = resume.filename || "Resume";
      item.appendChild(name);

      if (resume.demo) {
        const demoTag = document.createElement("span");
        demoTag.className = "demo-tag";
        demoTag.textContent = "Demo data";
        item.appendChild(demoTag);
      }

      const skills = document.createElement("p");
      skills.className = "resume-skills";
      skills.textContent = skillsText(resume.parsed);
      item.appendChild(skills);

      const actions = document.createElement("div");
      actions.className = "resume-actions";

      const viewBtn = document.createElement("button");
      viewBtn.type = "button";
      viewBtn.className = "secondary";
      viewBtn.textContent = "View details";
      viewBtn.addEventListener("click", () => showResumeDetail(resume.id));
      actions.appendChild(viewBtn);

      const deleteBtn = document.createElement("button");
      deleteBtn.type = "button";
      deleteBtn.className = "danger";
      deleteBtn.textContent = "Delete";
      deleteBtn.addEventListener("click", () => deleteResume(resume.id));
      actions.appendChild(deleteBtn);

      item.appendChild(actions);
      list.appendChild(item);
    });
  } catch (_) {
    showError($("global-error"), "Couldn't reach the server. Is it running?");
  }
}

async function showResumeDetail(id) {
  try {
    const res = await apiFetch("/api/resumes/" + encodeURIComponent(id));
    if (!res.ok) {
      if (res.status !== 401) {
        showError($("global-error"), await errorMessage(res, "Couldn't load that resume."));
      }
      return;
    }
    const resume = await res.json();
    const parsed = resume.parsed || {};

    $("detail-filename").textContent = resume.filename || "Resume";
    $("detail-created").textContent = resume.created_at || "";
    $("detail-summary").textContent =
      parsed.summary || "No summary was extracted from this resume.";

    fillStringList($("detail-skills"), parsed.skills, "No skills parsed.");

    const expList = $("detail-experience");
    expList.textContent = "";
    const experience = Array.isArray(parsed.experience) ? parsed.experience : [];
    if (experience.length === 0) {
      const li = document.createElement("li");
      li.textContent = "No experience entries parsed.";
      expList.appendChild(li);
    } else {
      experience.forEach((job) => {
        const li = document.createElement("li");
        const head = [job.title, job.company, job.dates].filter(Boolean).join(" — ");
        const headEl = document.createElement("strong");
        headEl.textContent = head || "Role";
        li.appendChild(headEl);
        const bullets = Array.isArray(job.bullets) ? job.bullets : [];
        if (bullets.length > 0) {
          const sub = document.createElement("ul");
          bullets.forEach((b) => {
            const subLi = document.createElement("li");
            subLi.textContent = b;
            sub.appendChild(subLi);
          });
          li.appendChild(sub);
        }
        expList.appendChild(li);
      });
    }

    fillStringList($("detail-education"), parsed.education, "No education entries parsed.");

    $("resume-detail").hidden = false;
    $("resume-detail").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (_) {
    showError($("global-error"), "Couldn't reach the server. Is it running?");
  }
}

function fillStringList(ul, items, emptyText) {
  ul.textContent = "";
  const list = Array.isArray(items) ? items : [];
  if (list.length === 0) {
    const li = document.createElement("li");
    li.textContent = emptyText;
    ul.appendChild(li);
    return;
  }
  list.forEach((item) => {
    const li = document.createElement("li");
    li.textContent = String(item);
    ul.appendChild(li);
  });
}

async function deleteResume(id) {
  try {
    const res = await apiFetch("/api/resumes/" + encodeURIComponent(id), {
      method: "DELETE",
    });
    if (!res.ok) {
      if (res.status !== 401) {
        showError($("global-error"), await errorMessage(res, "Couldn't delete that resume."));
      }
      return;
    }
    $("resume-detail").hidden = true;
    await loadResumes();
  } catch (_) {
    showError($("global-error"), "Couldn't reach the server. Is it running?");
  }
}

function wireResumeForm() {
  $("resume-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    hideError($("resume-error"));
    const fileInput = $("resume-file");
    const text = $("resume-text").value.trim();
    const file = fileInput.files && fileInput.files[0];

    if (!file && !text) {
      showError($("resume-error"), "Upload a PDF or .txt file, or paste your resume text.");
      return;
    }
    if (file && file.size > MAX_FILE_BYTES) {
      showError($("resume-error"), "That file is over the 5 MB limit. Please use a smaller file.");
      return;
    }

    const formData = new FormData();
    if (file) formData.append("file", file);
    if (text) formData.append("text", text);

    const submitBtn = $("resume-submit");
    submitBtn.disabled = true;
    try {
      const res = await apiFetch("/api/resumes", { method: "POST", body: formData });
      if (!res.ok) {
        if (res.status !== 401) {
          showError(
            $("resume-error"),
            await errorMessage(res, "The resume couldn't be uploaded. Please try again.")
          );
        }
        return;
      }
      fileInput.value = "";
      $("resume-text").value = "";
      await loadResumes();
    } catch (_) {
      showError($("resume-error"), "Couldn't reach the server. Is it running?");
    } finally {
      submitBtn.disabled = false;
    }
  });

  $("detail-close").addEventListener("click", () => {
    $("resume-detail").hidden = true;
  });
}

/* ---------- jobs ---------- */

function jobHeadline(job) {
  const title = job.title || "Untitled job";
  return job.company ? title + " — " + job.company : title;
}

async function loadJobs() {
  const list = $("job-list");
  list.textContent = "";
  try {
    const res = await apiFetch("/api/jobs");
    if (!res.ok) {
      if (res.status !== 401) {
        showError($("global-error"), await errorMessage(res, "Couldn't load your jobs."));
      }
      return;
    }
    const jobs = await res.json();
    cachedJobs = jobs;
    fillMatchSelects();
    $("job-list-empty").hidden = jobs.length > 0;
    jobs.forEach((job) => {
      const item = document.createElement("li");

      const name = document.createElement("div");
      name.className = "job-title";
      name.textContent = jobHeadline(job);
      item.appendChild(name);

      if (job.demo) {
        const demoTag = document.createElement("span");
        demoTag.className = "demo-tag";
        demoTag.textContent = "Demo data";
        item.appendChild(demoTag);
      }

      const meta = document.createElement("p");
      meta.className = "job-meta";
      meta.textContent = (job.extracted && job.extracted.summary) || "";
      item.appendChild(meta);

      const actions = document.createElement("div");
      actions.className = "job-actions";

      const viewBtn = document.createElement("button");
      viewBtn.type = "button";
      viewBtn.className = "secondary";
      viewBtn.textContent = "View details";
      viewBtn.addEventListener("click", () => showJobDetail(job.id));
      actions.appendChild(viewBtn);

      const deleteBtn = document.createElement("button");
      deleteBtn.type = "button";
      deleteBtn.className = "danger";
      deleteBtn.textContent = "Delete";
      deleteBtn.addEventListener("click", () => deleteJob(job.id));
      actions.appendChild(deleteBtn);

      item.appendChild(actions);
      list.appendChild(item);
    });
  } catch (_) {
    showError($("global-error"), "Couldn't reach the server. Is it running?");
  }
}

async function showJobDetail(id) {
  try {
    const res = await apiFetch("/api/jobs/" + encodeURIComponent(id));
    if (!res.ok) {
      if (res.status !== 401) {
        showError($("global-error"), await errorMessage(res, "Couldn't load that job."));
      }
      return;
    }
    const job = await res.json();
    const extracted = job.extracted || {};

    $("job-detail-title").textContent = job.title || "Untitled job";
    $("job-detail-company").textContent = job.company || "Company not listed";
    if (job.url) {
      $("job-detail-url-wrap").hidden = false;
      $("job-detail-url").href = job.url;
    } else {
      $("job-detail-url-wrap").hidden = true;
    }
    $("job-detail-summary").textContent =
      extracted.summary || "No summary was extracted from this job.";
    fillStringList($("job-detail-requirements"), extracted.requirements, "No requirements extracted.");
    fillStringList($("job-detail-musthaves"), extracted.must_haves, "No must-haves listed.");
    fillStringList($("job-detail-keywords"), extracted.keywords, "No keywords extracted.");
    $("job-detail-description").textContent = job.description || "";

    $("job-detail").hidden = false;
    $("job-detail").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (_) {
    showError($("global-error"), "Couldn't reach the server. Is it running?");
  }
}

async function deleteJob(id) {
  try {
    const res = await apiFetch("/api/jobs/" + encodeURIComponent(id), {
      method: "DELETE",
    });
    if (!res.ok) {
      if (res.status !== 401) {
        showError($("global-error"), await errorMessage(res, "Couldn't delete that job."));
      }
      return;
    }
    $("job-detail").hidden = true;
    await loadJobs();
  } catch (_) {
    showError($("global-error"), "Couldn't reach the server. Is it running?");
  }
}

function wireJobForm() {
  $("job-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    hideError($("job-error"));
    const title = $("job-title").value.trim();
    const company = $("job-company").value.trim();
    const url = $("job-url").value.trim();
    const description = $("job-description").value.trim();
    if (!description && !url) {
      showError($("job-error"), "Paste a job description, or paste a job link to fetch it.");
      return;
    }
    const submitBtn = $("job-submit");
    submitBtn.disabled = true;
    try {
      const res = await apiFetch("/api/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: title || null,
          company: company || null,
          description: description || null,
          url: url || null,
        }),
      });
      if (!res.ok) {
        if (res.status !== 401) {
          showError(
            $("job-error"),
            await errorMessage(res, "That job couldn't be saved. Please try again.")
          );
        }
        return;
      }
      $("job-title").value = "";
      $("job-company").value = "";
      $("job-url").value = "";
      $("job-description").value = "";
      await loadJobs();
    } catch (_) {
      showError($("job-error"), "Couldn't reach the server. Is it running?");
    } finally {
      submitBtn.disabled = false;
    }
  });

  $("job-detail-close").addEventListener("click", () => {
    $("job-detail").hidden = true;
  });
}

/* ---------- job search ---------- */

function sourceStatusText(sources) {
  const parts = Object.keys(sources).map(
    (name) => name + ": " + sources[name]
  );
  return parts.join(" · ");
}

function renderSearchResults(results, sources) {
  const list = $("search-results");
  list.textContent = "";
  const status = $("search-status");
  status.hidden = false;
  status.textContent = sourceStatusText(sources);
  if (results.length === 0) {
    const li = document.createElement("li");
    li.textContent = "No jobs found for that search. Try different keywords or a wider location.";
    list.appendChild(li);
    return;
  }
  const anySample = false;
  const allUnavailable = Object.values(sources).length > 0 &&
    Object.values(sources).every((s) => s === "unavailable");
  if (allUnavailable) {
    const note = document.createElement("p");
    note.className = "hint";
    note.textContent =
      "No job-board API key is set, so no live results are available. " +
      "Set an Adzuna or JSearch key to search live boards, or paste a job link instead.";
    list.appendChild(note);
  }
  results.forEach((job) => {
    const item = document.createElement("li");

    const name = document.createElement("div");
    name.className = "job-title";
    name.textContent = job.title || "Job posting";
    item.appendChild(name);

    const badges = document.createElement("p");
    badges.className = "job-meta";
    const sourceBadge = document.createElement("span");
    sourceBadge.className = "source-badge";
    sourceBadge.textContent = job.source || "Unknown source";
    badges.appendChild(sourceBadge);
    const state = sources[job.source];
    const stateTag = document.createElement("span");
    if (state === "sample") {
      stateTag.className = "sample-tag";
      stateTag.textContent = "Sample data";
    } else if (state === "live") {
      stateTag.className = "live-tag";
      stateTag.textContent = "Live";
    }
    if (stateTag.textContent) badges.appendChild(stateTag);
    item.appendChild(badges);

    const meta = document.createElement("p");
    meta.className = "job-meta";
    meta.textContent = [job.company, job.location, job.salary]
      .filter(Boolean)
      .join(" · ");
    item.appendChild(meta);

    if (job.snippet) {
      const snippet = document.createElement("p");
      snippet.className = "job-snippet";
      snippet.textContent = job.snippet;
      item.appendChild(snippet);
    }

    const actions = document.createElement("div");
    actions.className = "job-actions";

    if (job.url) {
      const linkBtn = document.createElement("button");
      linkBtn.type = "button";
      linkBtn.className = "secondary";
      linkBtn.textContent = "Open posting";
      linkBtn.addEventListener("click", () => window.open(job.url, "_blank", "noopener"));
      actions.appendChild(linkBtn);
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

async function saveSearchResult(job, button) {
  button.disabled = true;
  try {
    const res = await apiFetch("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: job.title || null,
        company: job.company || null,
        description: job.snippet || null,
        url: job.url || null,
      }),
    });
    if (!res.ok) {
      if (res.status !== 401) {
        showError(
          $("search-error"),
          await errorMessage(res, "That job couldn't be saved. Please try again.")
        );
      }
      return;
    }
    button.textContent = "Saved";
    await loadJobs();
  } catch (_) {
    showError($("search-error"), "Couldn't reach the server. Is it running?");
  } finally {
    button.disabled = false;
  }
}

function wireJobSearch() {
  $("job-search-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    hideError($("search-error"));
    const q = $("search-q").value.trim();
    const location = $("search-location").value.trim();
    const source = $("search-source").value;
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (location) params.set("location", location);
    if (source) params.set("source", source);
    const submitBtn = $("job-search-submit");
    submitBtn.disabled = true;
    try {
      const res = await apiFetch("/api/jobs/search?" + params.toString());
      if (!res.ok) {
        if (res.status !== 401) {
          showError(
            $("search-error"),
            await errorMessage(res, "The search didn't work. Please try again.")
          );
        }
        return;
      }
      const data = await res.json();
      renderSearchResults(data.results || [], data.sources || {});
    } catch (_) {
      showError($("search-error"), "Couldn't reach the server. Is it running?");
    } finally {
      submitBtn.disabled = false;
    }
  });
}

/* ---------- match & ATS ---------- */

function fillSelect(select, items, labelFn, emptyText) {
  const value = select.value;
  select.textContent = "";
  if (items.length === 0) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = emptyText;
    select.appendChild(opt);
  } else {
    items.forEach((item) => {
      const opt = document.createElement("option");
      opt.value = String(item.id);
      opt.textContent = labelFn(item);
      select.appendChild(opt);
    });
  }
  if (value) select.value = value;
}

function fillMatchSelects() {
  const resumeSelect = $("match-resume");
  const jobSelect = $("match-job");
  const resumeValue = resumeSelect.value;
  const jobValue = jobSelect.value;

  fillSelect(
    resumeSelect,
    cachedResumes,
    (resume) => resume.filename || "Resume " + resume.id,
    "No resumes yet — upload one above"
  );
  fillSelect(
    jobSelect,
    cachedJobs,
    (job) => jobHeadline(job),
    "No jobs yet — add one above"
  );

  if (resumeValue) resumeSelect.value = resumeValue;
  if (jobValue) jobSelect.value = jobValue;

  /* The tracker form offers the same jobs and resumes. */
  fillSelectWithBlank(
    $("tracker-job"),
    cachedJobs,
    (job) => jobHeadline(job),
    "No job — standalone application"
  );
  fillSelectWithBlank(
    $("tracker-resume"),
    cachedResumes,
    (resume) => resume.filename || "Resume " + resume.id,
    "No resume linked"
  );

  /* The tailored CV and cover letter forms offer the same pair. */
  fillSelect(
    $("tailor-resume"),
    cachedResumes,
    (resume) => resume.filename || "Resume " + resume.id,
    "No resumes yet — upload one above"
  );
  fillSelect(
    $("tailor-job"),
    cachedJobs,
    (job) => jobHeadline(job),
    "No jobs yet — add one above"
  );
  fillSelect(
    $("cover-resume"),
    cachedResumes,
    (resume) => resume.filename || "Resume " + resume.id,
    "No resumes yet — upload one above"
  );
  fillSelect(
    $("cover-job"),
    cachedJobs,
    (job) => jobHeadline(job),
    "No jobs yet — add one above"
  );
}

function fillSelectWithBlank(select, items, labelFn, blankText) {
  const value = select.value;
  select.textContent = "";
  const blank = document.createElement("option");
  blank.value = "";
  blank.textContent = blankText;
  select.appendChild(blank);
  items.forEach((item) => {
    const opt = document.createElement("option");
    opt.value = String(item.id);
    opt.textContent = labelFn(item);
    select.appendChild(opt);
  });
  if (value) select.value = value;
}

function selectedPair() {
  const resumeId = parseInt($("match-resume").value, 10);
  const jobId = parseInt($("match-job").value, 10);
  if (!resumeId || !jobId) {
    showError(
      $("match-error"),
      "Pick a resume and a job first — upload a resume and save a job above if you haven't yet."
    );
    return null;
  }
  return { resume_id: resumeId, job_id: jobId };
}

function pairInputsText(pair) {
  const resume = cachedResumes.find((r) => r.id === pair.resume_id);
  const job = cachedJobs.find((j) => j.id === pair.job_id);
  return {
    resume: resume
      ? { filename: resume.filename, skills: resume.parsed.skills || [] }
      : { resume_id: pair.resume_id },
    job: job
      ? {
          title: job.title,
          company: job.company,
          requirements: (job.extracted && job.extracted.requirements) || [],
          must_haves: (job.extracted && job.extracted.must_haves) || [],
          keywords: (job.extracted && job.extracted.keywords) || [],
        }
      : { job_id: pair.job_id },
  };
}

async function runMatch(event) {
  event.preventDefault();
  hideError($("match-error"));
  const pair = selectedPair();
  if (!pair) return;
  const btn = $("match-run");
  btn.disabled = true;
  try {
    const res = await apiFetch("/api/match", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(pair),
    });
    if (!res.ok) {
      if (res.status !== 401) {
        showError(
          $("match-error"),
          await errorMessage(res, "The match didn't run. Please try again.")
        );
      }
      return;
    }
    const result = await res.json();
    $("match-score").textContent = String(result.score) +
      (result.category ? " — " + result.category : "");
    // Sprint 5: show the weighted breakdown + explanation, if present.
    let breakdown = $("match-result").querySelector(".match-breakdown");
    if (!breakdown) {
      breakdown = document.createElement("div");
      breakdown.className = "match-breakdown";
      $("match-result").insertBefore(
        breakdown, $("match-result").querySelector("h4"));
    }
    breakdown.textContent = "";
    if (result.components) {
      const parts = document.createElement("p");
      parts.className = "muted";
      parts.textContent =
        "Skills " + result.components.skills + "% (40%) · " +
        "Experience " + result.components.experience + "% (25%) · " +
        "Responsibilities " + result.components.responsibilities + "% (20%) · " +
        "Education " + result.components.education + "% (10%) · " +
        "Preferred " + result.components.preferred + "% (5%).";
      breakdown.appendChild(parts);
    }
    if (result.explanation) {
      const expl = document.createElement("p");
      expl.className = "muted";
      expl.textContent = result.explanation + " " + (result.score_note || "");
      breakdown.appendChild(expl);
    }
    fillStringList($("match-strengths"), result.strengths, "No clear strengths found for this job.");
    fillStringList($("match-gaps"), result.gaps, "No gaps found — your resume covers this job well.");

    const evidenceList = $("match-evidence");
    evidenceList.textContent = "";
    const evidence = Array.isArray(result.evidence) ? result.evidence : [];
    if (evidence.length === 0) {
      const li = document.createElement("li");
      li.textContent = "No resume lines matched the job requirements.";
      evidenceList.appendChild(li);
    } else {
      evidence.forEach((item) => {
        const li = document.createElement("li");
        const req = document.createElement("strong");
        req.textContent = item.requirement || "Requirement";
        li.appendChild(req);
        (item.resume_lines || []).forEach((line) => {
          const quote = document.createElement("blockquote");
          quote.textContent = "“" + line + "”";
          li.appendChild(quote);
        });
        evidenceList.appendChild(li);
      });
    }

    $("match-inputs").textContent = JSON.stringify(pairInputsText(pair), null, 2);
    $("match-output").textContent = JSON.stringify(result, null, 2);
    $("match-result").hidden = false;
    $("match-result").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (_) {
    showError($("match-error"), "Couldn't reach the server. Is it running?");
  } finally {
    btn.disabled = false;
  }
}

async function runAts() {
  hideError($("match-error"));
  const pair = selectedPair();
  if (!pair) return;
  const btn = $("ats-run");
  btn.disabled = true;
  try {
    const res = await apiFetch("/api/ats", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(pair),
    });
    if (!res.ok) {
      if (res.status !== 401) {
        showError(
          $("match-error"),
          await errorMessage(res, "The ATS tips didn't run. Please try again.")
        );
      }
      return;
    }
    const result = await res.json();
    const tipsList = $("ats-tips");
    tipsList.textContent = "";
    const tips = Array.isArray(result.tips) ? result.tips : [];
    if (tips.length === 0) {
      const li = document.createElement("li");
      li.textContent = "No ATS tips for this pair.";
      tipsList.appendChild(li);
    } else {
      tips.forEach((tip) => {
        const li = document.createElement("li");
        const title = document.createElement("strong");
        title.textContent = tip.title || "Tip";
        li.appendChild(title);
        if (tip.detail) {
          const detail = document.createElement("p");
          detail.textContent = tip.detail;
          li.appendChild(detail);
        }
        tipsList.appendChild(li);
      });
    }
    $("ats-inputs").textContent = JSON.stringify(pairInputsText(pair), null, 2);
    $("ats-output").textContent = JSON.stringify(result, null, 2);
    $("ats-result").hidden = false;
    $("ats-result").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (_) {
    showError($("match-error"), "Couldn't reach the server. Is it running?");
  } finally {
    btn.disabled = false;
  }
}

function wireMatch() {
  $("match-form").addEventListener("submit", runMatch);
  $("ats-run").addEventListener("click", runAts);
}

/* ---------- tailored CV & cover letter ---------- */

function selectedPairFor(resumeSelectId, jobSelectId, errorEl) {
  const resumeId = parseInt($(resumeSelectId).value, 10);
  const jobId = parseInt($(jobSelectId).value, 10);
  if (!resumeId || !jobId) {
    showError(
      errorEl,
      "Pick a resume and a job first — upload a resume and save a job above if you haven't yet."
    );
    return null;
  }
  return { resume_id: resumeId, job_id: jobId };
}

async function runTailor(event) {
  event.preventDefault();
  hideError($("tailor-error"));
  const pair = selectedPairFor("tailor-resume", "tailor-job", $("tailor-error"));
  if (!pair) return;
  const btn = $("tailor-run");
  btn.disabled = true;
  try {
    const res = await apiFetch("/api/tailor", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(pair),
    });
    if (!res.ok) {
      if (res.status !== 401) {
        showError(
          $("tailor-error"),
          await errorMessage(res, "The tailored CV didn't generate. Please try again.")
        );
      }
      return;
    }
    const result = await res.json();
    $("tailor-cv").textContent = result.tailored_cv || "";

    const changesList = $("tailor-changes");
    changesList.textContent = "";
    const changes = Array.isArray(result.changes) ? result.changes : [];
    if (changes.length === 0) {
      const li = document.createElement("li");
      li.textContent = "No changes were needed for this job.";
      changesList.appendChild(li);
    } else {
      changes.forEach((change) => {
        const li = document.createElement("li");
        const what = document.createElement("strong");
        what.textContent = change.what || "Change";
        li.appendChild(what);
        if (change.why) {
          const why = document.createElement("p");
          why.textContent = change.why;
          li.appendChild(why);
        }
        changesList.appendChild(li);
      });
    }

    $("tailor-inputs").textContent = JSON.stringify(pairInputsText(pair), null, 2);
    $("tailor-output").textContent = JSON.stringify(result, null, 2);
    $("tailor-result").hidden = false;
    $("tailor-result").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (_) {
    showError($("tailor-error"), "Couldn't reach the server. Is it running?");
  } finally {
    btn.disabled = false;
  }
}

async function runCover(event) {
  event.preventDefault();
  hideError($("cover-error"));
  const pair = selectedPairFor("cover-resume", "cover-job", $("cover-error"));
  if (!pair) return;
  const btn = $("cover-run");
  btn.disabled = true;
  try {
    const res = await apiFetch("/api/cover-letter", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(
        Object.assign({}, pair, { tone: $("cover-tone").value || "professional" })
      ),
    });
    if (!res.ok) {
      if (res.status !== 401) {
        showError(
          $("cover-error"),
          await errorMessage(res, "The cover letter didn't generate. Please try again.")
        );
      }
      return;
    }
    const result = await res.json();
    $("cover-letter").textContent = result.letter || "";
    $("cover-inputs").textContent = JSON.stringify(
      Object.assign({}, pairInputsText(pair), { tone: $("cover-tone").value }),
      null,
      2
    );
    $("cover-output").textContent = JSON.stringify(result, null, 2);
    $("cover-result").hidden = false;
    $("cover-result").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (_) {
    showError($("cover-error"), "Couldn't reach the server. Is it running?");
  } finally {
    btn.disabled = false;
  }
}

function wireDocuments() {
  $("tailor-form").addEventListener("submit", runTailor);
  $("cover-form").addEventListener("submit", runCover);
}

/* ---------- tracker ---------- */

let editingApplicationId = null;

function statusLabel(status) {
  switch (status) {
    case "applied": return "Applied";
    case "interviewing": return "Interviewing";
    case "offer": return "Offer";
    case "rejected": return "Rejected";
    default: return status || "Unknown";
  }
}

async function loadApplications() {
  const list = $("tracker-list");
  list.textContent = "";
  hideError($("tracker-list-error"));
  const status = $("tracker-filter").value;
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  try {
    const res = await apiFetch("/api/applications?" + params.toString());
    if (!res.ok) {
      if (res.status !== 401) {
        showError(
          $("tracker-list-error"),
          await errorMessage(res, "Couldn't load your applications.")
        );
      }
      return;
    }
    const applications = await res.json();
    $("tracker-list-empty").hidden = applications.length > 0;
    applications.forEach((application) => {
      const item = document.createElement("li");

      const head = document.createElement("div");
      head.className = "application-head";
      const title = document.createElement("span");
      title.className = "job-title";
      title.textContent = application.job_title || "Standalone application";
      head.appendChild(title);
      const statusTag = document.createElement("span");
      statusTag.className = "status-tag status-" + application.status;
      statusTag.textContent = statusLabel(application.status);
      head.appendChild(statusTag);
      if (application.demo) {
        const demoTag = document.createElement("span");
        demoTag.className = "demo-tag";
        demoTag.textContent = "Demo data";
        head.appendChild(demoTag);
      }
      item.appendChild(head);

      if (application.deadline) {
        const deadline = document.createElement("p");
        deadline.className = "job-meta";
        deadline.textContent = "Deadline: " + application.deadline;
        item.appendChild(deadline);
      }
      if (application.notes) {
        const notes = document.createElement("p");
        notes.className = "application-notes";
        notes.textContent = application.notes;
        item.appendChild(notes);
      }

      const actions = document.createElement("div");
      actions.className = "job-actions";

      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "secondary";
      editBtn.textContent = "Edit";
      editBtn.addEventListener("click", () => showTrackerEdit(application));
      actions.appendChild(editBtn);

      const deleteBtn = document.createElement("button");
      deleteBtn.type = "button";
      deleteBtn.className = "danger";
      deleteBtn.textContent = "Delete";
      deleteBtn.addEventListener("click", () => deleteApplication(application.id));
      actions.appendChild(deleteBtn);

      item.appendChild(actions);
      list.appendChild(item);
    });
  } catch (_) {
    showError($("tracker-list-error"), "Couldn't reach the server. Is it running?");
  }
}

async function deleteApplication(id) {
  try {
    const res = await apiFetch("/api/applications/" + encodeURIComponent(id), {
      method: "DELETE",
    });
    if (!res.ok) {
      if (res.status !== 401) {
        showError(
          $("tracker-list-error"),
          await errorMessage(res, "Couldn't delete that application.")
        );
      }
      return;
    }
    if (editingApplicationId === id) {
      $("tracker-edit").hidden = true;
      editingApplicationId = null;
    }
    await loadApplications();
  } catch (_) {
    showError($("tracker-list-error"), "Couldn't reach the server. Is it running?");
  }
}

function showTrackerEdit(application) {
  editingApplicationId = application.id;
  $("tracker-edit-status").value = application.status || "applied";
  $("tracker-edit-deadline").value = application.deadline || "";
  $("tracker-edit-notes").value = application.notes || "";
  hideError($("tracker-edit-error"));
  $("tracker-edit").hidden = false;
  $("tracker-edit").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function wireTracker() {
  $("tracker-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    hideError($("tracker-error"));
    const jobId = $("tracker-job").value ? parseInt($("tracker-job").value, 10) : null;
    const resumeId = $("tracker-resume").value
      ? parseInt($("tracker-resume").value, 10)
      : null;
    const submitBtn = $("tracker-submit");
    submitBtn.disabled = true;
    try {
      const res = await apiFetch("/api/applications", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          job_id: jobId,
          resume_id: resumeId,
          status: $("tracker-status").value,
          deadline: $("tracker-deadline").value || null,
          notes: $("tracker-notes").value.trim() || null,
        }),
      });
      if (!res.ok) {
        if (res.status !== 401) {
          showError(
            $("tracker-error"),
            await errorMessage(res, "That application couldn't be added. Please try again.")
          );
        }
        return;
      }
      $("tracker-deadline").value = "";
      $("tracker-notes").value = "";
      await loadApplications();
    } catch (_) {
      showError($("tracker-error"), "Couldn't reach the server. Is it running?");
    } finally {
      submitBtn.disabled = false;
    }
  });

  $("tracker-filter").addEventListener("change", loadApplications);

  $("tracker-edit-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!editingApplicationId) return;
    hideError($("tracker-edit-error"));
    const saveBtn = $("tracker-edit-save");
    saveBtn.disabled = true;
    try {
      const res = await apiFetch(
        "/api/applications/" + encodeURIComponent(editingApplicationId),
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            status: $("tracker-edit-status").value,
            deadline: $("tracker-edit-deadline").value || null,
            notes: $("tracker-edit-notes").value.trim() || null,
          }),
        }
      );
      if (!res.ok) {
        if (res.status !== 401) {
          showError(
            $("tracker-edit-error"),
            await errorMessage(res, "Those changes couldn't be saved. Please try again.")
          );
        }
        return;
      }
      $("tracker-edit").hidden = true;
      editingApplicationId = null;
      await loadApplications();
    } catch (_) {
      showError($("tracker-edit-error"), "Couldn't reach the server. Is it running?");
    } finally {
      saveBtn.disabled = false;
    }
  });

  $("tracker-edit-cancel").addEventListener("click", () => {
    $("tracker-edit").hidden = true;
    editingApplicationId = null;
  });
}

/* ---------- demo data ---------- */

function showDemoStatus(message) {
  const el = $("demo-status");
  el.textContent = message;
  el.hidden = false;
}

async function wireDemoButton(buttonId, path, doneMessage) {
  $(buttonId).addEventListener("click", async () => {
    hideError($("demo-error"));
    const btn = $(buttonId);
    btn.disabled = true;
    try {
      const res = await apiFetch(path, { method: "POST" });
      if (!res.ok) {
        if (res.status !== 401) {
          showError(
            $("demo-error"),
            await errorMessage(res, "That didn't work — please try again.")
          );
        }
        return;
      }
      const data = await res.json();
      showDemoStatus(doneMessage(data));
      await loadResumes();
      await loadJobs();
      await loadApplications();
    } catch (_) {
      showError($("demo-error"), "Couldn't reach the server. Is it running?");
    } finally {
      btn.disabled = false;
    }
  });
}

function wireDemo() {
  wireDemoButton("demo-seed-btn", "/api/demo/seed", (data) => {
    if (data.seeded) {
      return (
        "Demo data loaded: 1 demo resume and " +
        (data.jobs || []).length +
        " demo jobs. They are labelled “Demo data” in the lists above."
      );
    }
    return "Demo data is already loaded for this account.";
  });
  wireDemoButton("demo-clear-btn", "/api/demo/clear", (data) => {
    const removed = data.removed || {};
    const total =
      (removed.resumes || 0) + (removed.jobs || 0) + (removed.applications || 0);
    if (total === 0) return "There was no demo data to remove.";
    return "Removed " + total + " demo row(s) from your account.";
  });
}

/* ---------- boot ---------- */

document.addEventListener("DOMContentLoaded", () => {
  loadHealth();
  wireAuth();
  wireResumeForm();
  wireJobForm();
  wireJobSearch();
  wireMatch();
  wireDocuments();
  wireTracker();
  wireDemo();
  checkSession();
});
