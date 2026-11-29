/* Opens the older Workspace's saved build and analysis evidence. */
import * as defaultAPI from "../shared/api-client.js";
import { el, button, clear, dialog, link, json, details } from "../shared/ui.js";
import { capturedStages } from "../shared/readable.js";
const group = (path) =>
  /\.ll$/.test(path)
    ? "LLVM IR"
    : /compil|context|diagnostic/i.test(path)
      ? "Compiler context"
      : /stdout|stderr|\.log$|logs\.zip$/.test(path)
        ? "Logs and streams"
        : /junit|ctest|comparison|test/i.test(path)
          ? "Checks and receipts"
          : path.startsWith("retained/source/")
            ? "Retained source"
            : "Other retained files";
export async function openEvidence(saved, returnFocus, client = defaultAPI) {
  const { dialog: d, body } = dialog("Execution evidence", { returnFocus });
  d.classList.add("evidence-dialog");
  const doc = saved.result?.document,
    summary =
      saved.analysis || saved.verification || saved.build || doc?.summary;
  body.append(
    el(
      "p",
      `${doc?.run?.id ? "GitHub run " + doc.run.id : "Saved execution"} · revision ${saved.plan.revision_id.slice(0, 8)}`,
      "helper",
    ),
  );
  if (summary) {
    body.append(
      details(
        "Commands, output and exit codes",
        capturedStages(summary.stages),
      ),
      details(
        "Environment, dependencies and sanitizers",
        json({
          environment: summary.environment,
          dependencies: summary.dependencies,
          sanitizers: summary.sanitizers,
        }),
      ),
    );
  }
  const label = el("label", "Search evidence files"),
    search = el("input");
  search.type = "search";
  search.placeholder = "Filename, compiler context or LLVM IR";
  label.append(search);
  body.append(label);
  const layout = el("div", null, "file-browser"),
    filesHost = el("div", null, "file-list"),
    viewer = el("section", null, "file-preview");
  viewer.setAttribute("aria-label", "Selected evidence file");
  layout.append(filesHost, viewer);
  body.append(layout);
  filesHost.append(el("p", "Loading retained files…", "helper"));
  try {
    const files = await client.action("evidence", { plan_id: saved.plan.id });
    async function open(file) {
      clear(viewer).append(
        el("h3", file.path),
        el("p", `${file.bytes.toLocaleString()} bytes`, "helper"),
        link(
          "Download original file",
          client.evidenceURL(saved.plan.id, file.path),
        ),
        details("File identity", el("p", file.sha256, "mono wrap")),
      );
      const text =
        /\.(c|cc|cpp|cxx|h|hpp|ll|json|txt|log|cmake|md|yml|yaml|xml)$|stdout$|stderr$/.test(
          file.path,
        );
      if (!text || file.bytes > 2 * 1048576) {
        viewer.append(
          el(
            "p",
            text
              ? "This file exceeds the 2 MiB reading preview. Download its complete original bytes."
              : "Binary or opaque artifact. Download its original bytes.",
            "helper",
          ),
        );
        return;
      }
      const response = await fetch(
        client.evidenceURL(saved.plan.id, file.path),
      );
      if (!response.ok)
        throw new Error("This retained evidence file could not be read.");
      const raw = await response.text();
      if (file.path.endsWith(".json")) {
        try {
          viewer.append(json(JSON.parse(raw)));
        } catch {
          viewer.append(el("pre", raw, "code"));
        }
      } else viewer.append(el("pre", raw, "code"));
    }
    function render() {
      clear(filesHost);
      const query = search.value.trim().toLowerCase();
      let count = 0;
      for (const name of [
        "Compiler context",
        "LLVM IR",
        "Logs and streams",
        "Checks and receipts",
        "Retained source",
        "Other retained files",
      ]) {
        const matches = files.filter(
          (f) => group(f.path) === name && f.path.toLowerCase().includes(query),
        );
        if (!matches.length) continue;
        filesHost.append(el("h3", `${name} · ${matches.length}`));
        for (const file of matches) {
          const b = button(file.path, () => open(file), "quiet file-entry");
          filesHost.append(b);
          count++;
        }
      }
      if (!count)
        filesHost.append(
          el(
            "p",
            query
              ? "No retained files match this search."
              : "No retained evidence files are available.",
            "helper",
          ),
        );
    }
    search.oninput = render;
    render();
    viewer.append(
      el("p", "Choose a file to read its recorded contents.", "helper"),
    );
  } catch (error) {
    clear(filesHost).append(el("p", error.message, "error"));
  }
}
