import { renderPlatformRoute } from "../shared/platform-route.js";
// Page ownership is separate from the one shared workflow renderer.
import * as api from "../shared/api-client.js";
import {
  saveReadingPosition,
  workflowStatus,
  restoreReadingPosition,
} from "../shared/view-tools.js";
import { openExplainer } from "../shared/explainer.js";
import { createWorkflow } from "./workspace.js";
import { createResults } from "./results.js";
import { mountShell, rememberProject } from "../shared/app-shell.js";
import {
  el,
  button,
  clear,
  dialog,
  details,
  json,
  actorInput,
  approvalInput,
  notice,
  link,
  run,
} from "../shared/ui.js";
import { connectClaude } from "../settings/claude-settings.js";
const project = new URLSearchParams(location.search).get("project");
const requestedRevision = new URLSearchParams(location.search).get("revision");
const viewParams = new URLSearchParams(location.search);
const translationJourney = viewParams.get("view") === "translation" && /^[0-9a-f]{32}$/.test(viewParams.get("journey") || "") ? viewParams.get("journey") : null;
if (translationJourney) document.body.classList.add("translation-page");
mountShell();
const host = document.querySelector("#workflow-host"),
  split = document.querySelector("#comparison-host"),
  panels = document.querySelector("#comparison-panels"),
  toggle = document.querySelector("#comparison-control");
const candidateNodes = new Map();
let lastResults = "",
  lastAuthCheck = 0;
let ordinary,
  branches = [],
  currentSession,
  availability,
  selection,
  comparisonTimer,
  context,
  rendering = false;
function node() {
  const value = document
    .querySelector("#workflow-template")
    .content.firstElementChild.cloneNode(true);
  if (translationJourney) {
    const detail = value.querySelector("#translation-prepare").closest("details");
    const panel = el("section", null, "translation-only");
    panel.append(link("Return to workbench", "/journey.html?" + new URLSearchParams({ project, journey: translationJourney })),
                 el("h1", "Translate to English"));
    detail.querySelector("summary").remove();
    panel.append(...Array.from(detail.children));
    detail.remove();
    value.prepend(panel);
  }
  return value;
}
function environment(id, profiles) {
  const p = profiles[id];
  return p
    ? `${p.os === "macos" ? "macOS" : p.os === "linux" ? "Linux" : p.os} · ${p.cpu === "arm64" ? "ARM64" : p.cpu === "x86_64" ? "x86_64" : p.cpu}`
    : "Not chosen";
}
function updateHeader(model, capabilities) {
  rememberProject(project, model.presentation.summary.name);
  document.querySelector("#explainer-button").disabled = false;
  document.querySelector("#selected-project-name").textContent =
    model.presentation.summary.name;
  renderPlatformRoute(document.querySelector("#selected-environments"),
    environment(model.settings.original, capabilities.execution_platforms),
    environment(model.settings.target, capabilities.execution_platforms));
  document.querySelector("#selected-environments").hidden = Boolean(
    model.verified && model.presentation.verified,
  );
}
async function mountOrdinary() {
  if (ordinary) return;
  const capabilities = await api.state();
  const initial = await api.get(
    "/api/workspace?" +
      new URLSearchParams({
        project,
        ...(requestedRevision ? { revision: requestedRevision } : {}),
      }),
  );
  updateHeader(initial, capabilities);
  if (!translationJourney && initial.verified && initial.presentation.verified) {
    host.replaceChildren();
    ordinary = createResults(host, initial);
    context = null;
    document.querySelector("#explainer-button").hidden = true;
    toggle.hidden = true;
    return;
  }
  host.replaceChildren(node());
  ordinary = createWorkflow(host.firstElementChild, {
    project,
    namespace: "ordinary",
    revision: translationJourney ? requestedRevision : null,
    onPromotion: translationJourney ? child => {
      const address = new URL(location.href);
      address.searchParams.set("revision", child.revision.id);
      location.assign(address);
    } : null,
    onModel(model, meta) {
      updateHeader(model, capabilities);
      if (!translationJourney && model.verified && model.presentation.verified)
        setTimeout(() => {
          if (
            selection ||
            ordinary?.getModel()?.project.revision.id !==
              model.project.revision.id
          )
            return;
          ordinary.destroy();
          host.replaceChildren();
          ordinary = createResults(host, model);
          document.querySelector("#explainer-button").hidden = true;
          toggle.hidden = true;
        }, 0);
      if (!context)
        context = { model, client: api, provider: "codex", stage: meta.stage };
    },
    onContext: (value) => (context = value),
  });
  await ordinary.ready;
}
function controlLabel() {
  toggle.disabled = false;
  toggle.textContent = selection ? "Exit comparison" : "Compare providers";
  toggle.title = availability?.claude?.ready
    ? "Claude connected; no model request is started by changing views"
    : "Claude connection required to enable comparison; saved branches remain accessible";
}
async function checkAvailability() {
  availability = await api.get("/api/comparison-status?refresh=true");
  lastAuthCheck = Date.now();
  controlLabel();
  if (selection && !availability.claude.ready) {
    notice(
      "Claude connection is " +
        availability.claude.state +
        ". New Claude requests are blocked; both saved branches remain available. Reconnect in Settings.",
    );
    await exitComparison(false);
  }
  return availability;
}
async function exitComparison(save = true) {
  if (save) await api.action("comparison-mode", { enabled: false });
  try {
    sessionStorage.removeItem("mc-comparison-selection:" + project);
  } catch {}
  selection = null;
  branches.forEach((b) => b.destroy());
  branches = [];
  panels.replaceChildren();
  split.hidden = true;
  document.querySelector("#workspace-columns").hidden = false;
  host.hidden = false;
  await mountOrdinary();
  controlLabel();
}
async function enterComparison(identifier, { history = false } = {}) {
  if (rendering) return;
  rendering = true;
  try {
    const value = await api.get("/api/comparison?id=" + identifier);
    currentSession = value;
    selection = identifier;
    try {
      sessionStorage.setItem("mc-comparison-selection:" + project, identifier);
    } catch {}
    ordinary?.destroy();
    ordinary = null;
    host.replaceChildren();
    host.hidden = true;
    split.hidden = false;
    document.querySelector("#workspace-columns").hidden = true;
    toggle.hidden = false;
    document.querySelector("#explainer-button").hidden = false;
    panels.replaceChildren();
    branches.forEach((b) => b.destroy());
    branches = [];
    document.querySelector("#comparison-description").textContent = history
      ? "Saved branches. Viewing history does not enable provider work."
      : "Same source and frozen checks. Independent candidates, decisions and execution.";
    const capabilities = await api.state();
    updateHeader(value.branches.codex, capabilities);
    for (const provider of ["codex", "claude"]) {
      const root = node();
      panels.append(root);
      const client = api.forBranch(identifier, provider);
      const branchIndex = branches.length;
      const view = value.branches[provider].verified
        ? createResults(root, value.branches[provider], {
            client,
            provider,
            allowAnother: false,
          })
        : createWorkflow(root, {
            project,
            client,
            provider,
            namespace: identifier + "-" + provider,
            onModel(model, meta) {
              if (model.verified && model.presentation.verified)
                setTimeout(() => {
                  if (
                    selection !== identifier ||
                    branches[branchIndex] !== view
                  )
                    return;
                  view.destroy();
                  clear(root);
                  branches[branchIndex] = createResults(root, model, {
                    client,
                    provider,
                    allowAnother: false,
                  });
                }, 0);
            },
            onContext: (value) => (context = value),
          });
      branches.push(view);
    }
    await Promise.all(branches.map((b) => b.ready));
    document.querySelector("#explainer-button").hidden = branches.every(
      (b) => b.getModel()?.verified,
    );
    renderResults(value);
    controlLabel();
  } finally {
    rendering = false;
  }
}
function renderResults(value) {
  const projection = JSON.stringify({
    id: value.session.id,
    summary: value.summary,
    state: value.state,
  });
  if (projection === lastResults) return;
  const box = document.querySelector("#comparison-results"),
    reading = saveReadingPosition(box);
  clear(box);
  lastResults = projection;
  box.className = "comparison-summary";
  box.append(el("h2", "Evidence comparison"), el("p", value.state, "helper"));
  const table = el("table"),
    head = el("tr");
  for (const title of ["Recorded evidence", "Codex", "Claude"])
    head.append(el("th", title));
  table.append(head);
  const source = value.branches;
  const rows = [
    ["Status", (p) => workflowStatus(source[p], p)],
    [
      "Model",
      (p) =>
        source[p].repair?.response?.document.metadata?.model ||
        source[p].comparison?.provider_settings?.model ||
        "No model request recorded",
    ],
    ["Selected revision", (p) => source[p].project.revision.id.slice(0, 8)],
    [
      "Target build",
      (p) =>
        source[p].build?.build?.succeeded === true
          ? "Compiled"
          : source[p].build?.build?.succeeded === false
            ? "Failed"
            : "Not recorded",
    ],
    [
      "Frozen comparison",
      (p) =>
        source[p].verified
          ? "Verified for saved checks"
          : source[p].verification?.verification
            ? "Not verified"
            : "Not run",
    ],
    [
      "Changed files",
      (p) =>
        value.summary[p].changed_files.join(", ") ||
        "No proposed changes recorded",
    ],
    ["Dependencies", (p) => value.summary[p].dependencies],
    ["Model usage", (p) => value.summary[p].usage || "Not recorded"],
    [
      "Provider time",
      (p) =>
        typeof value.summary[p].provider_elapsed_seconds === "number"
          ? value.summary[p].provider_elapsed_seconds.toFixed(2) +
            " seconds (request to response; queue not measured)"
          : "Not recorded; queue time not measured",
    ],
    ["Coverage", (p) => value.summary[p].coverage],
  ];
  const mobile = el("div", null, "comparison-mobile");
  for (const [label, fn] of rows) {
    const group = el("section");
    group.append(el("h3", label));
    const values = el("dl");
    const row = el("tr");
    row.append(el("th", label));
    for (const p of ["codex", "claude"]) {
      let text = fn(p);
      const cell = el("td"),
        description = el("dd");
      if (typeof text === "object" && text !== null) {
        cell.append(json(text));
        description.append(json(text));
      } else {
        cell.textContent = String(text);
        description.textContent = String(text);
      }
      row.append(cell);
      values.append(el("dt", p === "codex" ? "Codex" : "Claude"), description);
    }
    group.append(values);
    mobile.append(group);
    table.append(row);
  }
  box.append(
    table,
    mobile,
    el(
      "p",
      "No automatic winner. Review each patch, its diagnostics and its verification evidence before choosing a candidate. Shared original tool receipts retain their original attribution.",
      "helper",
    ),
  );
  const diffs = el("div", null, "comparison-panels");
  for (const p of ["codex", "claude"]) {
    const signature = JSON.stringify([
      value.session.id,
      source[p].repair,
      value.summary[p].findings,
    ]);
    const retained = candidateNodes.get(p);
    if (retained?.signature === signature) {
      diffs.append(retained.node);
      continue;
    }
    const d = el("div");
    d.dataset.key = "candidate-" + p;
    candidateNodes.set(p, { signature, node: d });
    d.append(el("h3", p === "codex" ? "Codex candidate" : "Claude candidate"));
    const saved = source[p].repair;
    d.append(
      saved?.proposal
        ? details(
            "Source-linked patch",
            el(
              "pre",
              saved.proposal.document.diff || "No patch was proposed.",
              "code",
            ),
          )
        : el("p", "No candidate patch recorded.", "helper"),
    );
    if (saved?.proposal) {
      d.append(
        link(
          "Download candidate patch",
          api
            .forBranch(selection, p)
            .downloadURL(saved.request.id, "repair-diff"),
        ),
        button("Download candidate source ZIP", async () => {
          const client = api.forBranch(selection, p);
          const result = await client.action("prepare-candidate-export", {
            identifier: saved.request.id,
          });
          location.href = client.downloadURL(result.export_id);
        }),
      );
    }
    d.append(
      details(
        "Compiler findings and resolution limits",
        json({
          findings: value.summary[p].findings,
          dependency_inspection: value.summary[p].dependency_details,
          resolution: value.summary[p].finding_resolution,
        }),
      ),
    );
    d.append(
      button("Download original snapshot", async () => {
        const client = api.forBranch(selection, p);
        const result = await client.action("prepare-export", {
          project,
          revision: currentSession.session.document.original_revision,
        });
        location.href = client.downloadURL(result.export_id);
      }),
    );
    [...d.querySelectorAll("button,a")].forEach(
      (node, index) => (node.dataset.key = "comparison-" + p + "-" + index),
    );
    diffs.append(d);
  }
  box.append(diffs);
  restoreReadingPosition(box, reading);
}
async function reviewConditions(returnFocus = toggle) {
  const attempt = crypto.randomUUID().replaceAll("-", "");
  const prepared = await api.action("prepare-comparison", { project, attempt });
  const { dialog: d, body } = dialog("Prepare independent workflows", {
    returnFocus,
  });
  if (!prepared.ready) {
    body.append(
      el("p", prepared.state),
      el("p", prepared.next_action, "helper"),
    );
    return;
  }
  body.append(
    el(
      "p",
      "Both providers begin from the same immutable original, frozen tests, source-change scope and prior evidence. Preparing branches sends no source and launches no work.",
    ),
    el("p", prepared.context.shared_evidence_notice, "helper"),
    details(
      "Original, tools, limits and exact context",
      json(prepared.context),
    ),
  );
  const actor = actorInput(body),
    consent = approvalInput(
      body,
      "Prepare these two independent branches under the reviewed common conditions.",
    );
  const create = button(
    "Prepare both branches",
    async () => {
      await api.action("comparison-mode", { enabled: true });
      const result = await api.action("create-comparison", {
        project,
        attempt,
        approved_hash: prepared.review_sha256,
        actor: actor.value.trim(),
      });
      d.close();
      await enterComparison(result.session.id);
    },
    "primary",
  );
  create.disabled = true;
  actor.oninput = consent.onchange = () =>
    (create.disabled = !actor.value.trim() || !consent.checked);
  body.append(create);
}
async function modeMenu(returnFocus = toggle) {
  const { dialog: d, body } = dialog(
    selection ? "Comparison mode" : "Compare providers",
    { returnFocus },
  );
  body.append(
    el(
      "p",
      "Codex and Claude use the same workflow. Each source-sharing request, patch decision and GitHub execution needs its own review.",
    ),
  );
  const state = el(
    "p",
    "Checking Claude authentication and capability…",
    "helper",
  );
  body.append(state);
  const status = await checkAvailability();
  state.textContent = status.claude.message || status.claude.state;
  if (selection)
    body.append(
      button("Return to ordinary workflow", async () => {
        await exitComparison();
        d.close();
      }),
    );
  else if (status.claude.ready)
    body.append(
      button(
        "Review shared conditions",
        async () => {
          d.close();
          await reviewConditions();
        },
        "primary",
      ),
      el(
        "p",
        "Connected, comparison off. No model request has been made by checking readiness.",
        "helper",
      ),
    );
  else
    body.append(
      button(
        "Connect Claude API account",
        async () => {
          d.close();
          await connectClaude(() => checkAvailability(), toggle);
        },
        "primary",
      ),
    );
  const saved = await api.get("/api/comparisons?project=" + project);
  if (saved.length) {
    body.append(el("h3", "Saved comparisons"));
    for (const record of saved.slice().reverse())
      body.append(
        button(
          `Open ${record.id.slice(0, 8)} · ${record.document.actor}`,
          async () => {
            d.close();
            await enterComparison(record.id, { history: true });
          },
        ),
      );
  }
}
toggle.onclick = () =>
  run(toggle, selection ? () => exitComparison() : modeMenu);
document.querySelector("#comparison-details").onclick = () => {
  if (!currentSession) return;
  const { body } = dialog("Shared comparison conditions", {
    returnFocus: document.querySelector("#comparison-details"),
  });
  body.append(
    el("p", currentSession.session.document.context.shared_evidence_notice),
    details(
      "Frozen source, checks, tools and provider differences",
      json(currentSession.session.document.context),
    ),
  );
};
document.querySelector("#explainer-button").onclick = () =>
  run(document.querySelector("#explainer-button"), () =>
    openExplainer(
      selection ? branches : [ordinary],
      context,
      document.querySelector("#explainer-button"),
    ),
  );

async function start() {
  if (!project) {
    location.href = "/";
    return;
  }
  try {
    localStorage.setItem("mc-recent-project", project);
  } catch {}
  await mountOrdinary();
  if (translationJourney || ordinary.getModel()?.verified) return;
  await checkAvailability();
  try {
    const selected = sessionStorage.getItem(
      "mc-comparison-selection:" + project,
    );
    if (selected && availability.enabled) await enterComparison(selected);
    else if (availability.enabled)
      await api.action("comparison-mode", { enabled: false });
  } catch {}
  comparisonTimer = setInterval(async () => {
    if (document.hidden || document.querySelector("dialog[open]")) return;
    try {
      if (selection && Date.now() - lastAuthCheck > 60000)
        await checkAvailability();
      if (selection) {
        const value = await api.get("/api/comparison?id=" + selection);
        currentSession = value;
        renderResults(value);
      }
    } catch (error) {
      notice(
        "Saved comparison progress is temporarily unavailable. " +
          error.message,
        true,
      );
    }
  }, 7000);
}
addEventListener(
  "pagehide",
  () => {
    clearInterval(comparisonTimer);
    ordinary?.destroy();
    branches.forEach((b) => b.destroy());
  },
  { once: true },
);
start().catch((error) => notice(error.message, true));
