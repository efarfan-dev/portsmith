/* Shows the distinct source-sharing approval for model requests in Workspace and Workbench. */
// One source-sharing gate: a real readiness check never grants source consent.
import { el, button } from "./ui.js";
export function sourceConsentGate({
  body,
  actor,
  consent,
  submit,
  client,
  providerName = "Codex",
}) {
  let ready = false;
  const state = el("p", "Checking the selected provider connection…", "helper");
  const update = () =>
    (submit.disabled = !ready || !consent.checked || !actor.value.trim());
  actor.addEventListener("input", update);
  consent.addEventListener("change", update);
  const check = async () => {
    try {
      const value = await client.get(
        "/api/connections?provider=" + providerName.toLowerCase(),
      );
      ready = !!value.connected;
      state.textContent = ready
        ? `${providerName} authentication checked. This does not establish live model integration.`
        : `${providerName}: ${value.message || value.state || "unavailable"}. Check the selected account in Settings.`;
    } catch {
      ready = false;
      state.textContent =
        "Account status is unavailable. Check the selected connection in Settings.";
    }
    update();
  };
  submit.disabled = true;
  body.append(state, button("Check connection again", check, "quiet"), submit);
  check();
}
