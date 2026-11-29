/* Supplies status and decision text for guided-check views in Workbench. */
// Factual summaries shared by the inline decisions and presentation contracts.
export function targetTestScope(executions, originalRequested = false) {
  const originals = executions.filter(r => r.document.label === "Original baseline");
  if (originals.some(r => r.document.passed)) return "Run one bounded target build and the accepted checks, then compare with the recorded original baseline.";
  if (originals.length) return "Run target build/tests only. The retained original run did not produce a usable reference. It will not be repeated implicitly; original comparison will be unavailable.";
  if (originalRequested) return "Run target build/tests only. The original check was requested, but no usable reference was collected. It will not be run implicitly; original comparison will be unavailable.";
  return "Run target build/tests only. The original baseline was skipped and will not be run implicitly; original comparison will be unavailable.";
}
