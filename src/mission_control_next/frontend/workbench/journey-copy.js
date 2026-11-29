/* Supplies status and decision text for guided-check views in Workbench. */
// Factual summaries shared by the inline decisions and presentation contracts.
export function targetTestScope(executions, originalRequested = false) {
  const originals = executions.filter(r => r.document.label === "Original baseline");
  if (originals.some(r => r.document.passed)) return "Run one bounded target build and the accepted checks, then compare with the recorded original baseline.";
  if (originals.length) return "Run target build/tests only. The retained original run did not produce a usable reference. It will not be repeated implicitly; original comparison will be unavailable.";
  if (originalRequested) return "Run target build/tests only. The original check was requested, but no usable reference was collected. It will not be run implicitly; original comparison will be unavailable.";
  return "Run target build/tests only. The original baseline was skipped and will not be run implicitly; original comparison will be unavailable.";
}
export function baselinePreview(plan) {
  const declarations = plan.inspection.tests.declarations;
  const sources = [...new Set(declarations.map(d => d.path + (d.line ? ":" + d.line : "")))];
  const rows = [];
  if (plan.checks.some(c => c.command[0] === "{ctest}")) rows.push("Complete existing CTest suite from " + (sources.slice(0, 3).join(", ") || "the retained project") + "; no test filters.");
  for (const check of plan.checks.filter(c => c.command[0] !== "{ctest}").slice(0, 3)) {
    const origin = check.name.startsWith("additional_input_") ? "User-added input check" : plan.suggested_checks ? "Suggested smoke check · not an existing assertion" : "Accepted input check";
    const args = check.command.slice(1).map(a => JSON.stringify(a)).join(" ");
    const stdin = check.inputs?.stdin || "";
    rows.push(origin + ": " + (args ? "arguments " + args.slice(0, 160) : "no arguments") + "; " + (stdin ? "standard input " + JSON.stringify(stdin).slice(0, 120) : "empty standard input") + ".");
  }
  if (plan.checks.filter(c => c.command[0] !== "{ctest}").length > 3) rows.push("Additional accepted cases are listed in the check details.");
  return rows;
}
