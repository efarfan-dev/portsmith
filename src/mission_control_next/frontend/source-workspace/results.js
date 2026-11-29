/* Presents completed project results on the older Workspace page. */
// Completed results are a read-only presentation of the same authenticated model.
import * as defaultAPI from "../shared/api-client.js";
import { el, button, clear, details, dialog, link, json, run } from "../shared/ui.js";
import { openEvidence } from "./evidence.js";
import { capturedStages } from "../shared/readable.js";

export function createResults(
  root,
  model,
  { client = defaultAPI, provider = "codex", allowAnother = true } = {},
) {
  let destroyed = false,
    selected = "Overview";
  const project = model.project.project.id,
    revision = model.project.revision.id;
  const verified = model.verification,
    summary = verified.verification,
    comparison = summary.comparison;
  const sourceChanged =
    model.project.revision.tree_sha256 !==
    model.baseline.plan.document.source_tree_sha256;
  const environment = (p) =>
    (p.os === "macos" ? "macOS" : p.os === "linux" ? "Linux" : p.os) +
    " " +
    (p.cpu === "arm64" ? "ARM64" : p.cpu === "x86_64" ? "x86_64" : p.cpu);
  const original = environment(model.baseline.plan.document.platform),
    target = environment(verified.plan.document.platform);
  clear(root);
  root.className = "result-view";
  root.setAttribute(
    "aria-label",
    (provider === "claude" ? "Claude" : "Codex") + " completed results",
  );
  const header = el("header", null, "result-heading");
  header.append(
    el(
      "h1",
      (allowAnother ? "" : provider === "claude" ? "Claude · " : "Codex · ") +
        "Verified for the saved checks",
    ),
    el("p", original + " → " + target, "recorded-environments"),
  );
  const tests = Object.values(summary.suites || {}).reduce(
      (n, s) => n + (s.count || 0),
      0,
    ),
    matches = comparison.checks.filter((c) => c.matched).length;
  header.append(
    el(
      "p",
      (tests ? tests + " existing tests passed · " : "") +
        matches +
        " of " +
        comparison.checks.length +
        " frozen comparisons matched",
      "result-totals",
    ),
    el(
      "p",
      sourceChanged
        ? "An accepted child revision was built and verified. The original source is retained."
        : "No source repair was required. The recorded original source was built and verified.",
      "helper",
    ),
  );
  const actions = el("div", null, "button-row result-downloads");
  function currentArtifact(record) {
    return [model.downloads?.source_id, model.downloads?.report_id].includes(
      record.id,
    );
  }
  const current = model.exports.filter(currentArtifact),
    source = current.filter((r) => r.kind === "source-export").at(-1),
    report = current.filter((r) => r.kind === "pdf-report").at(-1);
  function downloadLink(title, id, kind, cls) {
    const a = link(title, client.downloadURL(id, kind));
    a.className = cls;
    return a;
  }
  actions.append(
    source
      ? downloadLink(
          "Download verified source ZIP",
          source.id,
          "export",
          "primary",
        )
      : button(
          "Download verified source ZIP",
          async (control) => {
            const value = await client.action("prepare-export", {
              project,
              revision,
              verification_plan: verified.plan.id,
            });
            const ready = downloadLink(
              "Download verified source ZIP",
              value.export_id,
              "export",
              "primary",
            );
            control.replaceWith(ready);
            ready.focus({ preventScroll: true });
            location.href = client.downloadURL(value.export_id);
          },
          "primary",
        ),
  );
  actions.append(
    report
      ? downloadLink("Download report", report.id, "report", "secondary")
      : button(
          "Create report",
          async (control) => {
            const value = await client.action("generate-report", {
              project,
              revision,
            });
            const ready = downloadLink(
              "Download report",
              value.export_id,
              "report",
              "secondary",
            );
            control.replaceWith(ready);
            ready.focus({ preventScroll: true });
            location.href = client.downloadURL(value.export_id, "report");
          },
          "secondary",
        ),
  );
  header.append(actions);
  root.append(header);
  const tabs = el("div", null, "view-tabs");
  tabs.setAttribute("role", "tablist");
  tabs.setAttribute("aria-label", "Recorded result views");
  const content = el("section", null, "result-content");
  content.setAttribute("role", "tabpanel");
  content.id = "result-content-" + revision + "-" + provider;
  const controls = [];
  function show(name) {
    selected = name;
    for (const control of controls) {
      const active = control.textContent === name;
      control.setAttribute("aria-selected", String(active));
      control.tabIndex = active ? 0 : -1;
    }
    clear(content);
    content.setAttribute(
      "aria-labelledby",
      controls.find((c) => c.textContent === name).id,
    );
    ({
      Overview: overview,
      Checks: checks,
      Source: sourceFiles,
      History: history,
    })[name]();
  }
  for (const name of ["Overview", "Checks", "Source", "History"]) {
    const control = button(name, () => show(name), "quiet");
    control.id =
      "result-" + provider + "-" + revision + "-" + name.toLowerCase();
    control.setAttribute("role", "tab");
    control.setAttribute("aria-controls", content.id);
    control.onkeydown = (e) => {
      let at = controls.indexOf(control);
      if (e.key === "ArrowRight") at = (at + 1) % 4;
      else if (e.key === "ArrowLeft") at = (at + 3) % 4;
      else if (e.key === "Home") at = 0;
      else if (e.key === "End") at = 3;
      else return;
      e.preventDefault();
      show(controls[at].textContent);
      controls[at].focus();
    };
    controls.push(control);
    tabs.append(control);
  }
  root.append(tabs, content);
  function overview() {
    content.append(
      el("h2", "Recorded outcome"),
      el(
        "p",
        "Verification covers the frozen inputs and suite inventory under the recorded compiler, dependency and sanitizer configuration. It does not establish every input, untested path or universal portability.",
        "helper",
      ),
    );
    const run = verified.result.document.run;
    content.append(
      link("Verification run " + run.id, run.html_url),
      el(
        "p",
        "Revision " +
          revision.slice(0, 8) +
          " · source " +
          model.project.revision.tree_sha256.slice(0, 12),
        "helper mono",
      ),
    );
    const evidenceActions = el("div", null, "button-row");
    for (const [name, saved] of [
      ["Original baseline", model.baseline],
      ["Target analysis", model.analysis],
      ["Target build", model.build],
      ["Verification", verified],
    ])
      if (saved?.result)
        evidenceActions.append(
          button(
            name + " evidence",
            (opener) => openEvidence(saved, opener, client),
            "quiet",
          ),
        );
    content.append(
      el("h2", "Evidence"),
      evidenceActions,
      details(
        "Recorded environment and sanitizer scope",
        json({
          environment: summary.environment,
          dependencies: summary.dependencies,
          sanitizers: summary.sanitizers,
        }),
      ),
    );
    if (allowAnother)
      content.append(
        button(
          "Start another check",
          (opener) => {
            const review = dialog("Create a separate check", {
              returnFocus: opener,
            });
            review.body.append(
              el(
                "p",
                "Copy this exact source into a new project. This completed run, frozen checks and evidence remain unchanged. The new project has no execution approval or results.",
              ),
              button(
                "Create separate check",
                async () => {
                  const value = await client.action("new-attempt", {
                    project,
                    revision,
                  });
                  location.href = "/workspace.html?project=" + value.project.id;
                },
                "primary",
              ),
            );
          },
          "quiet",
        ),
      );
  }
  function checks() {
    content.append(
      el("h2", "Frozen check comparisons"),
      el(
        "p",
        comparison.checks.every((check) => check.expected?.names)
          ? "The same CTest inventory passed on both environments. This comparison checks test names and structured pass results, not exact CTest output or timing."
          : comparison.policy,
        "helper",
      ),
    );
    const table = el("table"),
      head = el("tr");
    for (const name of ["Check", "Original", "Target", "Result"]) {
      const cell = el("th", name);
      cell.scope = "col";
      head.append(cell);
    }
    const thead = el("thead"),
      tbody = el("tbody");
    thead.append(head);
    table.append(thead, tbody);
    for (const check of comparison.checks) {
      for (const name of check.expected?.names || [check.name]) {
        const row = el("tr");
        for (const text of [
          name,
          check.expected?.names
            ? check.expected.passed
              ? "Suite passed"
              : "Suite failed"
            : "Exit " + check.expected?.exit_code,
          check.actual?.names
            ? check.actual.passed
              ? "Suite passed"
              : "Suite failed"
            : "Exit " + check.actual?.exit_code,
          check.matched ? "Matched" : "Did not match",
        ])
          row.append(el("td", text));
        tbody.append(row);
      }
    }
    content.append(table);
    for (const check of comparison.checks)
      content.append(
        details(
          check.name + " · retained inputs and assertions",
          json({
            original: check.expected,
            target: check.actual,
            matched: check.matched,
            fields: check.fields,
          }),
        ),
      );
  }
  function sourceFiles() {
    content.append(
      el(
        "h2",
        sourceChanged ? "Accepted source changes" : "Unchanged original source",
      ),
    );
    if (sourceChanged && model.repair?.proposal?.document.diff)
      content.append(
        details(
          "Accepted source-linked diff",
          el("pre", model.repair.proposal.document.diff, "code"),
        ),
      );
    else
      content.append(
        el(
          "p",
          sourceChanged
            ? "This saved child revision differs from its original. Source and original evidence remain separately retained."
            : "No repair or patch review was needed for this unchanged-source verification.",
          "helper",
        ),
      );
    const label = el("label", "Search source files"),
      search = el("input");
    search.type = "search";
    label.append(search);
    content.append(label);
    const layout = el("div", null, "file-browser"),
      list = el("div", null, "file-list"),
      viewer = el("section", null, "file-preview");
    layout.append(list, viewer);
    content.append(layout);
    function files() {
      clear(list);
      for (const file of model.project.manifest.files.filter((f) =>
        f.path.toLowerCase().includes(search.value.toLowerCase()),
      )) {
        list.append(
          button(
            file.path,
            async () => {
              const response = await fetch(
                client.sourceURL(project, file.path, revision),
              );
              if (!response.ok) throw new Error("Saved source unavailable.");
              const text = await response.text();
              if (destroyed) return;
              clear(viewer).append(
                el("h3", file.path),
                el("p", file.sha256, "helper mono wrap"),
                el("pre", text, "code"),
              );
            },
            "quiet file-entry",
          ),
        );
      }
      if (!list.children.length)
        list.append(el("p", "No source files match this search.", "helper"));
    }
    search.oninput = files;
    files();
    viewer.append(
      el("p", "Choose a saved file. This view cannot change source.", "helper"),
    );
  }
  async function history() {
    content.append(el("h2", "Recorded workflow history"));
    for (const [title, saved] of [
      ["Original results recorded", model.baseline],
      ["Unchanged target checked", model.analysis],
      ["Target version built", model.build],
      ["Frozen results compared", verified],
    ]) {
      if (!saved?.result) continue;
      const d = saved.result.document,
        s = saved.analysis || saved.build || saved.verification || d.summary;
      const item = details(title, capturedStages(s.stages));
      item.append(
        button(
          "Evidence",
          (opener) => openEvidence(saved, opener, client),
          "quiet",
        ),
      );
      content.append(item);
    }
    content.append(
      el(
        "h3",
        sourceChanged ? "Source change reviewed" : "Repair and review skipped",
      ),
      el(
        "p",
        sourceChanged
          ? "The accepted proposal and immutable child revision remain linked to the original."
          : "The unchanged target compiled successfully. No source repair or patch decision was needed.",
      ),
    );
    if (model.repair?.review)
      content.append(
        json({
          decision: model.repair.review.document.decision,
          feedback: model.repair.review.document.feedback,
          review: model.repair.review.id,
        }),
      );
    const older = model.exports.filter((r) => !current.includes(r));
    if (older.length) {
      const list = el("div");
      for (const r of older)
        list.append(
          downloadLink(
            (r.kind === "pdf-report" ? "Report" : "Source ZIP") +
              " · " +
              (r.document.metadata?.verified
                ? "earlier verified artifact"
                : "unverified / partial assessment"),
            r.id,
            r.kind === "pdf-report" ? "report" : "export",
            "history-download",
          ),
        );
      content.append(
        details("Earlier artifacts and partial assessments", list),
      );
    }
    if (!model.project.workflow_branch) {
      const versions = el("section");
      content.append(versions);
      try {
        const rows = await client.get(
          "/api/project-history?project=" + project,
        );
        if (destroyed || selected !== "History") return;
        const previous = rows.filter((r) => r.revision_id !== revision);
        if (previous.length) {
          versions.append(el("h3", "Previous source revisions"));
          for (const r of previous)
            versions.append(
              r.verified
                ? link(
                    r.revision_id.slice(0, 8) + " · " + r.status,
                    "/workspace.html?" +
                      new URLSearchParams({ project, revision: r.revision_id }),
                  )
                : el(
                    "p",
                    r.revision_id.slice(0, 8) + " · " + r.status,
                    "helper",
                  ),
            );
        }
      } catch {
        versions.append(
          el(
            "p",
            "Revision history could not be read. This result remains available.",
            "helper",
          ),
        );
      }
    }
  }
  show("Overview");
  return {
    ready: Promise.resolve(),
    getModel: () => model,
    getStage: () => 6,
    showStep: () => show("History"),
    client,
    provider,
    destroy() {
      destroyed = true;
    },
    reload: async () => model,
  };
}
