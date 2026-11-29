/* Formats saved records for Workspace evidence and the shared details controls. */
// Human-readable record detail. Code, commands and streams retain exact text.
const titles = {
  argv: "Command",
  stdin: "Standard input",
  stdout: "Standard output",
  stderr: "Standard error",
  sha256: "SHA-256",
  llvm_ir: "LLVM IR",
  cpu: "CPU",
  os: "Operating system",
  exit_code: "Exit code",
  source_tree_sha256: "Source tree SHA-256",
  cleanup_confirmed: "Process cleanup confirmed",
};
export function label(key) {
  return (
    titles[key] ||
    key
      .replaceAll("_", " ")
      .replace(/\b(id|url|ir|cli|api)\b/gi, (v) => v.toUpperCase())
      .replace(/^./, (v) => v.toUpperCase())
  );
}
const node = (tag, text, cls) => {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = String(text);
  if (cls) e.className = cls;
  return e;
};
export function present(value) {
  return (
    value !== null &&
    value !== undefined &&
    (!Array.isArray(value) || value.length > 0) &&
    (typeof value !== "object" ||
      Array.isArray(value) ||
      Object.keys(value).length > 0)
  );
}
export function command(argv) {
  return argv
    .map((v) =>
      /^[a-zA-Z0-9_./:=+\-]+$/.test(v)
        ? v
        : "'" + v.replaceAll("'", "'\\''") + "'",
    )
    .join(" ");
}
export function readable(value, key = "") {
  if (Array.isArray(value)) {
    if (key === "argv" || key === "command")
      return node("pre", command(value), "code");
    const list = node("ul", undefined, "record-list");
    for (const item of value.filter(present)) {
      const li = node("li");
      li.append(readable(item));
      list.append(li);
    }
    return list;
  }
  if (value && typeof value === "object") {
    const list = node("dl", undefined, "record-detail");
    for (const [name, item] of Object.entries(value)) {
      if (!present(item)) continue;
      list.append(node("dt", label(name)));
      const dd = node("dd");
      dd.append(readable(item, name));
      list.append(dd);
    }
    return list;
  }
  if (typeof value === "boolean") return node("span", value ? "Yes" : "No");
  const text =
    value === null || value === undefined
      ? "Not recorded"
      : value === ""
        ? "Empty text"
        : String(value);
  const code =
    ["stdin", "stdout", "stderr", "content", "original", "diff"].includes(
      key,
    ) || text.includes("\n");
  return node(
    code ? "pre" : "span",
    text,
    code
      ? "code"
      : /sha256|revision|record_id/.test(key)
        ? "mono wrap"
        : undefined,
  );
}

export function capturedStages(stages) {
  const host = node("div", undefined, "captured-stages");
  for (const stage of stages || []) {
    const section = node("section", undefined, "captured-command");
    section.append(
      node("h3", label(stage.name || stage.phase || "Execution")),
      node(
        "p",
        "Exit " + stage.exit_code + (stage.reason ? " · " + stage.reason : ""),
        "helper",
      ),
      node("pre", command(stage.argv || []), "code"),
    );
    if (stage.stdin) {
      const input = node("details");
      input.append(
        node("summary", "Standard input"),
        node("pre", stage.stdin, "code"),
      );
      section.append(input);
    }
    for (const stream of ["stdout", "stderr"])
      if (stage[stream]) {
        const d = node("details");
        d.append(
          node("summary", label(stream)),
          node("pre", stage[stream], "code"),
        );
        section.append(d);
      }
    host.append(section);
  }
  return host;
}
