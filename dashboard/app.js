const $ = (s) => document.querySelector(s);
let token = sessionStorage.getItem("gamelab-token"),
  registering = false,
  view = "overview",
  state = {
    projects: [],
    campaigns: [],
    models: { models: [] },
    targets: [],
    usage: {},
  },
  selectedRun = null,
  objectUrls = [];
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
}
function append(parent, ...nodes) {
  nodes
    .flat()
    .filter(Boolean)
    .forEach((n) => parent.append(n));
  return parent;
}
function badge(text, kind = "") {
  return el("span", "badge " + kind, text.replaceAll("_", " "));
}
function empty(title, text) {
  return append(el("div", "empty"), el("h3", "", title), el("p", "", text));
}
function notice(text) {
  $("#notice").hidden = !text;
  $("#notice").textContent = text;
}
async function api(path, options = {}) {
  const response = await fetch("/api" + path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...options.headers,
    },
  });
  if (!response.ok) {
    let data;
    try {
      data = await response.json();
    } catch {}
    if (response.status === 401 && path != "/login") {
      sessionStorage.removeItem("gamelab-token");
      token = null;
      showAuth();
    }
    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : JSON.stringify(data?.detail || response.statusText),
    );
  }
  return response.json();
}
function showAuth() {
  $("#auth").hidden = false;
  $("#workspace").hidden = true;
}
async function authenticate(event) {
  event.preventDefault();
  $("#auth-submit").disabled = true;
  $("#auth-error").textContent = "";
  try {
    const result = await api(registering ? "/register" : "/login", {
      method: "POST",
      body: JSON.stringify({
        email: $("#email").value,
        password: $("#password").value,
      }),
    });
    token = result.token;
    sessionStorage.setItem("gamelab-token", token);
    $("#password").value = "";
    await start();
  } catch (e) {
    $("#auth-error").textContent = e.message;
  } finally {
    $("#auth-submit").disabled = false;
  }
}
$("#auth-form").addEventListener("submit", authenticate);
$("#auth-toggle").onclick = () => {
  registering = !registering;
  $("#auth-title").textContent = registering
    ? "Create your workspace"
    : "Welcome back";
  $("#auth-submit").textContent = registering
    ? "Create local account"
    : "Sign in";
  $("#auth-toggle").textContent = registering
    ? "Already have an account? Sign in"
    : "Create a local account";
  $("#password").autocomplete = registering
    ? "new-password"
    : "current-password";
};
$("#logout").onclick = async () => {
  try {
    await api("/logout", { method: "POST" });
  } finally {
    token = null;
    sessionStorage.removeItem("gamelab-token");
    showAuth();
  }
};
const titles = {
  overview: [
    "Quality, in focus.",
    "Real runs. Traceable evidence. Clear release decisions.",
  ],
  campaigns: [
    "Put every build to the test.",
    "Configure, run, and replay autonomous browser testing.",
  ],
  findings: [
    "Findings with a paper trail.",
    "Reproduced assertions and unreviewed observations stay distinct.",
  ],
  knowledge: [
    "A memory for better testing.",
    "Verified evidence informs future tests. Historical claims await review.",
  ],
  models: [
    "The right model for the job.",
    "Interchangeable local providers. Measured performance, when available.",
  ],
  usage: [
    "Know what testing costs.",
    "Measured duration and storage. No charges are enabled.",
  ],
};
document.querySelectorAll("[data-view]").forEach(
  (b) =>
    (b.onclick = () => {
      view = b.dataset.view;
      selectedRun = null;
      render();
    }),
);
function panel(title, subtitle, body, button) {
  const p = el("section", "panel"),
    head = el("div", "panel-head");
  append(
    head,
    append(
      el("div"),
      el("h2", "", title),
      subtitle ? el("p", "", subtitle) : null,
    ),
    button,
  );
  return append(p, head, body);
}
function stat(label, value, note) {
  return append(
    el("div", "stat"),
    el("div", "stat-label", label),
    el("strong", "number", String(value)),
    el("small", "", note),
  );
}
function confirmed() {
  return state.campaigns.flatMap((c) =>
    (c.result?.findings || [])
      .filter((f) => f.status === "confirmed")
      .map((f) => ({ ...f, run: c.id, game: c.spec.game })),
  );
}
function campaignTable(campaigns) {
  if (!campaigns.length)
    return empty(
      "Your first campaign starts here.",
      "Choose a local build and player persona to collect gameplay evidence.",
    );
  const table = el("table"),
    thead = el("thead"),
    head = el("tr");
  ["Game / build", "Persona", "Result", "Evidence"].forEach((t) =>
    head.append(el("th", "", t)),
  );
  thead.append(head);
  table.append(thead);
  const body = el("tbody");
  campaigns.forEach((c) => {
    const tr = el("tr"),
      game = el("td"),
      button = el("button", "row-button");
    append(
      button,
      el("strong", "", c.spec.game),
      el("small", "", c.spec.version),
    );
    button.onclick = () => showRun(c.id);
    game.append(button);
    const status = c.result?.scores?.release_readiness?.status || c.status;
    const final = el("td");
    final.append(
      badge(
        status,
        status.includes("blocked")
          ? "bad"
          : status.includes("passed")
            ? "good"
            : c.status === "failed"
              ? "bad"
              : "warn",
      ),
    );
    const evidence = el(
      "td",
      "",
      c.result?.attempts ? `${c.result.attempts.length} attempts` : "Pending",
    );
    append(tr, game, el("td", "", c.spec.persona), final, evidence);
    body.append(tr);
  });
  table.append(body);
  return append(el("div", "table-wrap"), table);
}
function coverage(result) {
  if (!result?.scores)
    return empty(
      "Coverage comes from execution.",
      "Untested categories are never assigned a score.",
    );
  const container = el("div", "coverage");
  Object.entries(result.scores.categories).forEach(([name, data]) => {
    const row = el("div", "coverage-row"),
      label = el("div", "coverage-label");
    append(
      label,
      el("span", "", name.replaceAll("_", " ")),
      el("b", "", data.score === null ? "Not evaluated" : String(data.score)),
    );
    const track = el("div", "track"),
      bar = el("i");
    bar.style.width = (data.score || 0) + "%";
    track.append(bar);
    append(row, label, track);
    container.append(row);
  });
  container.append(
    el(
      "p",
      "coverage-note",
      "Scores reflect only the executed assertions. Confidence is limited by this campaign’s coverage.",
    ),
  );
  return container;
}
function overview(container) {
  const completed = state.campaigns.filter((c) => c.result?.attempts),
    findings = confirmed();
  append(
    container,
    append(
      el("div", "stats"),
      stat("Registered projects", state.projects.length, "Your game portfolio"),
      stat(
        "Campaigns executed",
        completed.length,
        `${state.campaigns.filter((c) => c.status === "running").length} running now`,
      ),
      stat(
        "Confirmed findings",
        findings.length,
        "Repeated executable assertions",
      ),
      stat(
        "Release gates passed",
        completed.filter(
          (c) =>
            c.result.scores?.release_readiness.status ===
            "passed_configured_checks",
        ).length,
        "Configured checks only",
      ),
    ),
  );
  const grid = el("div", "overview-grid"),
    left = el("div"),
    right = el("div");
  const all = el("button", "text-button", "View all");
  all.onclick = () => {
    view = "campaigns";
    render();
  };
  append(
    left,
    panel(
      "Recent campaigns",
      "Gameplay, assertions, and captured evidence.",
      campaignTable(state.campaigns.slice(0, 5)),
      all,
    ),
  );
  const note = el("div", "scope-note");
  append(
    note,
    el("span", "", "◇"),
    el(
      "div",
      "",
      "This workspace runs approved first-party browser builds. Customer uploads, public deployment, and billing remain disabled until their production controls are verified.",
    ),
  );
  left.append(note);
  const latest = completed[0];
  right.append(
    panel(
      "Test coverage",
      latest
        ? latest.spec.game + " · " + latest.spec.version
        : "Evidence, not assumptions.",
      coverage(latest?.result),
    ),
  );
  const arch = el("section", "panel architecture");
  append(
    arch,
    badge("GameLab-1", "purple"),
    el("h2", "", "A modular testing stack."),
    el(
      "p",
      "",
      "Fast input agents handle the moment. Slower reasoning agents assess the strategy. Every confirmed finding needs a reproducible check.",
    ),
    append(
      el("div", "model-flow"),
      el("span", "", "Observe"),
      el("span", "", "Act"),
      el("span", "", "Verify"),
      el("span", "", "Remember"),
    ),
  );
  right.append(arch);
  append(grid, left, right);
  container.append(grid);
}
async function artifactUrl(run, path) {
  const response = await fetch(
    `/api/campaigns/${run}/artifacts/${path.split("/").map(encodeURIComponent).join("/")}`,
    { headers: { Authorization: "Bearer " + token } },
  );
  if (!response.ok) throw new Error("Artifact unavailable");
  const url = URL.createObjectURL(await response.blob());
  objectUrls.push(url);
  return url;
}
async function download(run, path) {
  try {
    const url = await artifactUrl(run, path),
      a = el("a");
    a.href = url;
    a.download = path.split("/").pop();
    a.click();
  } catch (e) {
    notice(e.message);
  }
}
function findingCard(f) {
  const card = el("article", "finding-card");
  append(
    card,
    append(
      el("div", "meta"),
      badge(f.status, f.status === "confirmed" ? "bad" : "warn"),
      badge(f.severity),
      el("span", "", f.id),
    ),
    el("h3", "", f.title),
    el(
      "p",
      "",
      `${f.game || ""} · ${f.game_version} · ${f.reproduction_frequency.reproduced}/${f.reproduction_frequency.attempted} attempts`,
    ),
  );
  const details = el("details"),
    summary = el("summary", "", "Evidence & reproduction");
  append(
    details,
    summary,
    el(
      "pre",
      "",
      `Expected: ${f.expected_behavior}\nActual: ${f.actual_behavior}\n\n${f.reproduction_steps.join("\n")}\n\nRoot cause: ${f.suggested_root_cause}\n\nNext step: ${f.suggested_corrective_action}`,
    ),
  );
  const gallery = el("div", "artifact-gallery");
  details.append(gallery);
  let loaded = false;
  details.ontoggle = async () => {
    if (details.open && !loaded) {
      loaded = true;
      for (const path of f.evidence.slice(0, 2)) {
        try {
          const img = el("img");
          img.alt = "Captured gameplay evidence for " + f.title;
          img.src = await artifactUrl(f.run, path);
          gallery.append(img);
        } catch (e) {
          gallery.append(el("p", "error", e.message));
        }
      }
    }
  };
  card.append(details);
  return card;
}
async function showRun(id) {
  selectedRun = id;
  view = "campaigns";
  try {
    const run = await api("/campaigns/" + id);
    render();
    const container = $("#content");
    container.replaceChildren();
    const toolbar = el("div", "report-toolbar"),
      back = el("button", "text-button", "Back to campaigns");
    back.onclick = () => {
      selectedRun = null;
      render();
    };
    append(
      toolbar,
      back,
      el("h2", "", run.spec.game + " · " + run.spec.version),
    );
    ["report.json", "report.md"].forEach((path) => {
      const b = el(
        "button",
        "text-button",
        "Download " + path.split(".")[1].toUpperCase(),
      );
      b.disabled = !run.result?.attempts;
      b.onclick = () => download(id, path);
      toolbar.append(b);
    });
    container.append(toolbar);
    if (!run.result?.attempts) {
      container.append(
        empty(
          run.status,
          run.result?.error ||
            "This campaign is queued or running. Refresh the campaign list for progress.",
        ),
      );
      return;
    }
    const result = run.result;
    container.append(
      panel(
        "Release decision",
        result.scores.methodology,
        append(
          el("div", "coverage"),
          badge(result.scores.release_readiness.status, "warn"),
          el(
            "p",
            "coverage-note",
            `Missing coverage: ${result.scores.release_readiness.missing.join(", ") || "None in configured categories"}. Status: ${result.status}.`,
          ),
        ),
      ),
    );
    const grid = el("div", "overview-grid"),
      findings = el("div");
    if (result.findings.length)
      result.findings.forEach((f) =>
        findings.append(findingCard({ ...f, run: id, game: run.spec.game })),
      );
    else
      findings.append(
        empty(
          "No repeated assertion failures.",
          "Review the coverage before drawing conclusions about game quality.",
        ),
      );
    append(
      grid,
      panel("Findings", `${result.findings.length} recorded`, findings),
      panel("Coverage", "Executed checks only.", coverage(result)),
    );
    container.append(grid);
    const evidence = el("div", "coverage"),
      video = result.attempts[0]?.video;
    if (video) {
      const v = el("video");
      v.controls = true;
      v.preload = "metadata";
      v.style.maxWidth = "100%";
      try {
        v.src = await artifactUrl(id, video);
        evidence.append(v);
      } catch (e) {
        evidence.append(el("p", "error", e.message));
      }
    }
    const playback = el("button", "text-button", "Download recorded inputs");
    playback.onclick = () => download(id, "attempt-1/inputs.json");
    evidence.append(playback);
    container.append(
      panel(
        "Gameplay recording",
        "First repeat · real browser inputs",
        evidence,
      ),
    );
  } catch (e) {
    notice(e.message);
  }
}
function render() {
  objectUrls.forEach(URL.revokeObjectURL);
  objectUrls = [];
  const [title, subtitle] = titles[view];
  $("#page-title").textContent = title;
  $("#page-subtitle").textContent = subtitle;
  $("#breadcrumb").textContent =
    view === "overview"
      ? "Overview"
      : view.charAt(0).toUpperCase() + view.slice(1);
  document
    .querySelectorAll("[data-view]")
    .forEach((b) => b.classList.toggle("selected", b.dataset.view === view));
  const container = $("#content");
  container.replaceChildren();
  if (selectedRun) return;
  if (view === "overview") overview(container);
  if (view === "campaigns")
    container.append(
      panel(
        "All campaigns",
        "Select a run to inspect assertions, screenshots, and replay files.",
        campaignTable(state.campaigns),
      ),
    );
  if (view === "findings") {
    const all = state.campaigns.flatMap((c) =>
      (c.result?.findings || []).map((f) => ({
        ...f,
        run: c.id,
        game: c.spec.game,
      })),
    );
    const body = el("div");
    all.forEach((f) => body.append(findingCard(f)));
    container.append(
      panel(
        "Discovered findings",
        "Confirmation applies to the test assertion; root causes require investigation.",
        all.length
          ? body
          : empty(
              "Nothing to triage yet.",
              "Findings appear here after a campaign has produced evidence.",
            ),
      ),
    );
  }
  if (view === "models") {
    const grid = el("div", "model-grid");
    state.models.models.forEach((m) => {
      const card = el("article", "model-card");
      append(
        card,
        badge(m.role, "purple"),
        el("h2", "", m.id),
        el("p", "", m.status.replaceAll("_", " ")),
      );
      const dl = el("dl");
      [
        ["Provider", m.provider],
        [
          "Commercial execution",
          m.commercial_allowed ? "Approved in registry" : "Gated",
        ],
        [
          "Accuracy",
          m.metrics?.accuracy !== undefined
            ? (100 * m.metrics.accuracy).toFixed(0) +
              "% · " +
              m.metrics.cases +
              " cases"
            : "Not measured",
        ],
        [
          "Latency",
          m.metrics?.mean_latency_seconds !== undefined
            ? m.metrics.mean_latency_seconds.toFixed(2) + " s"
            : "Not measured",
        ],
        ["GPU memory", "Not measured"],
      ].forEach(([a, b]) => append(dl, el("dt", "", a), el("dd", "", b)));
      append(
        card,
        dl,
        el(
          "p",
          "coverage-note",
          m.license + (m.metrics?.scope ? " · " + m.metrics.scope : ""),
        ),
      );
      if (m.license_source) {
        const a = el("a", "credit", "Source & terms");
        a.href = m.license_source;
        a.target = "_blank";
        a.rel = "noreferrer";
        card.append(a);
      }
      grid.append(card);
    });
    container.append(grid);
  }
  if (view === "knowledge") loadKnowledge(container);
  if (view === "usage") {
    append(
      container,
      append(
        el("div", "usage-grid"),
        stat(
          "Testing duration",
          (state.usage.wall_seconds / 60 || 0).toFixed(1) + " min",
          "Measured wall-clock time",
        ),
        stat(
          "Evidence stored",
          ((state.usage.evidence_bytes || 0) / 1048576).toFixed(1) + " MB",
          "Captured files before report serialization",
        ),
        stat("Operating cost", "Not configured", "Billing disabled"),
      ),
    );
    container.append(
      panel(
        "Usage transparency",
        "GPU accounting requires active worker telemetry.",
        el(
          "p",
          "cost-note",
          "GPU time and consumption have not been measured for these runs. Local test duration is not billed GPU time. Stripe payments are disabled.",
        ),
      ),
    );
  }
}
async function loadKnowledge(container) {
  const input = el("input", "search");
  input.type = "search";
  input.placeholder = "Search verified knowledge";
  input.setAttribute("aria-label", "Search verified knowledge");
  const list = el("div");
  append(container, input, list);
  const search = async () => {
    try {
      const rows = await api("/knowledge?q=" + encodeURIComponent(input.value));
      list.replaceChildren();
      if (!rows.length)
        list.append(
          empty(
            "Verified knowledge grows with evidence.",
            "Historical candidates stay quarantined until their source evidence is reviewed.",
          ),
        );
      rows.forEach((r) =>
        list.append(
          append(
            el("article", "knowledge-card panel"),
            badge(r.state, "good"),
            el("h3", "", r.title || r.id),
            el("p", "", r.actual_behavior || r.text || ""),
          ),
        ),
      );
    } catch (e) {
      notice(e.message);
    }
  };
  let timer;
  input.oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(search, 250);
  };
  await search();
}
async function refresh() {
  const [projects, campaigns, models, targets, usage] = await Promise.all([
    api("/projects"),
    api("/campaigns"),
    api("/models"),
    api("/targets"),
    api("/usage"),
  ]);
  state = { projects, campaigns, models, targets, usage };
  if (
    !campaigns.some((c) => ["queued", "running"].includes(c.status)) &&
    $("#notice").textContent.startsWith("Campaign queued.")
  )
    notice("");
  if (!selectedRun) render();
}
async function start() {
  try {
    const me = await api("/me");
    $("#identity").textContent = me.email.slice(0, 2).toUpperCase();
    $("#identity").title = me.email;
    $("#auth").hidden = true;
    $("#workspace").hidden = false;
    await refresh();
  } catch (e) {
    showAuth();
    $("#auth-error").textContent = e.message;
  }
}
$("#open-campaign").onclick = () => {
  const projects = $("#project-select");
  projects.replaceChildren();
  projects.append(new Option("Create a new project", ""));
  state.projects.forEach((p) => projects.append(new Option(p.name, p.id)));
  projects.required = false;
  const targets = $("#target-select");
  targets.replaceChildren();
  state.targets.forEach((t) =>
    targets.append(new Option(t.game + " · " + t.version, t.id)),
  );
  $("#campaign-error").textContent = "";
  $("#campaign-dialog").showModal();
};
$("#close-dialog").onclick = () => $("#campaign-dialog").close();
$("#campaign-form").onsubmit = async (event) => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  $("#campaign-error").textContent = "";
  try {
    let project = $("#project-select").value;
    if ($("#project-name").value.trim()) {
      const p = await api("/projects", {
        method: "POST",
        body: JSON.stringify({ name: $("#project-name").value.trim() }),
      });
      project = p.id;
    }
    if (!project)
      throw new Error("Choose a project or enter a new project name.");
    const [width, height] = $("#viewport").value.split(",").map(Number);
    const run = await api("/campaigns", {
      method: "POST",
      body: JSON.stringify({
        project_id: project,
        target_id: $("#target-select").value,
        persona: $("#persona").value,
        seed: Number($("#seed").value),
        steps: Number($("#steps").value),
        width,
        height,
      }),
    });
    $("#campaign-dialog").close();
    view = "campaigns";
    selectedRun = null;
    await refresh();
    notice(
      run.worker_enabled
        ? "Campaign queued. The worker will collect evidence."
        : "Campaign queued. Start the local worker to execute it.",
    );
  } catch (e) {
    $("#campaign-error").textContent = e.message;
  } finally {
    button.disabled = false;
  }
};
setInterval(() => {
  if (
    token &&
    state.campaigns.some((c) => ["queued", "running"].includes(c.status))
  )
    refresh().catch((e) => notice(e.message));
}, 4000);
if (token) start();
else showAuth();
