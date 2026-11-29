/* Shows project memory in the older Workspace and in Workbench consent reviews. */
import * as defaultAPI from "../shared/api-client.js";
import { $ as find, clear, details, dialog, el, json, link, run, button } from "../shared/ui.js";

export function memorySummary(value, api = defaultAPI) {
  const body = el("div");
  body.append(el("p", value.notice, "helper"));
  body.append(
    el(
      "p",
      `${value.items.length} saved items shown · ${value.omitted_items} additional matches omitted by the context limits.`,
      "helper",
    ),
  );
  if (!value.items.length)
    body.append(
      el(
        "p",
        value.matched_items
          ? "Previous evidence was found, but no item fits this context budget. Review the retrieval limits."
          : "No matching previous evidence in this project.",
      ),
    );
  for (const item of value.items) {
    const row = el("article");
    row.append(el("h3", item.title), el("p", item.excerpt));
    if (item.excerpt_truncated)
      row.append(
        el(
          "p",
          "Excerpt shortened; the complete saved evidence remains available.",
          "helper",
        ),
      );
    row.append(
      el(
        "p",
        `Project ${item.project_id} · revision ${item.revision_id}`,
        "helper mono wrap",
      ),
    );
    const actions = el("div", null, "button-row");
    actions.append(
      button("View linked evidence", async (returnFocus) => {
        const value = await api.get(item.record_url);
        const { body } = dialog("Saved memory evidence", { returnFocus });
        body.append(
          el(
            "p",
            `Project ${value.project_id} · revision ${value.revision_id}`,
            "mono wrap",
          ),
          json(value),
        );
      }),
    );
    if (item.details.source_url)
      actions.append(link("Exact saved source", api.scopeURL(item.details.source_url)));
    if (item.details.stream?.url)
      actions.append(
        link("Captured compiler stream", api.scopeURL(item.details.stream.url)),
      );
    for (const url of item.request_context_urls) {
      actions.append(
        button("View preserved request context", async (returnFocus) => {
          const value = await api.get(url);
          const { body } = dialog("Preserved provider context", { returnFocus });
          body.append(
            el("p", value.memory_status),
            el(
              "p",
              `Request ${value.request_id} · payload SHA256 ${value.payload_sha256}`,
              "mono wrap",
            ),
            json(value),
          );
        }),
      );
    }
    row.append(actions);
    body.append(row);
  }
  body.append(details("Retrieval limits and evidence identities", json(value)));
  return body;
}

export function mountMemory(project, getModel, options = {}) {
  const $ = options.$ || find,
    api = options.api || defaultAPI;
  $("#retrieve-memory").onclick = () =>
    run($("#retrieve-memory"), async () => {
      const revision = getModel()?.project.revision.id;
      if (!revision)
        throw new Error("Open the saved project before retrieving its history.");
      const params = new URLSearchParams({ project, revision });
      const query = $("#memory-query").value.trim();
      if (query) params.set("query", query);
      const result = await api.get("/api/memory?" + params);
      const body = clear($("#memory-results"));
      body.append(memorySummary(result, api));
    });
}
