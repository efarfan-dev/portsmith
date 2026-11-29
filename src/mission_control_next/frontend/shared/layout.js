/* Keeps the older Workspace layout module URL available for existing clients. */
// Stable legacy module URL. Page controllers now own layout; no old listeners run.
export function composition(model) {
  if (
    !model ||
    (!model.baseline &&
      !model.analysis &&
      !model.build &&
      !model.repair &&
      !model.running_plan)
  )
    return "setup";
  if (
    model.presentation?.verified ||
    ["waiting", "failed", "unknown"].includes(model.presentation?.status)
  )
    return "decision";
  return "work";
}
export function mountLayout() {
  return {
    update() {},
    openExplainer() {
      document.querySelector("#explainer-button")?.click();
    },
  };
}
