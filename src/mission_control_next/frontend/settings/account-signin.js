/* Tracks the pending provider sign-in shown on Settings. */
import * as api from "../shared/api-client.js";
import { button, el, link } from "../shared/ui.js";

const clients = {
  codex: ["OpenAI", "Codex CLI", "https://developers.openai.com/codex/cli/"],
  github: ["GitHub", "GitHub CLI", "https://cli.github.com/"],
  claude: ["Anthropic", "Claude Code", "https://code.claude.com/docs/en/quickstart"],
};

export function savedAttempt(provider, id) {
  const key = "mc-signin-" + provider;
  try {
    if (id === undefined) return sessionStorage.getItem(key);
    if (id) sessionStorage.setItem(key, id);
    else sessionStorage.removeItem(key);
  } catch { /* The current attempt also works without browser storage. */ }
}

function externalLink(label, url) {
  const anchor = link(label, url);
  anchor.target = "_blank";
  anchor.rel = "noopener noreferrer";
  return anchor;
}

export function signIn({ provider, row, change, currentIdentity, connected, apiKey, resume }) {
  const steps = el("div", null, "connection-steps");
  steps.id = provider + "-signin";
  row.append(steps);
  const actions = row.querySelector(".connection-actions");
  actions.hidden = true;
  const [service, client, installURL] = clients[provider];

  function show(text, error = false) {
    const message = el("p", text, "helper");
    message.setAttribute("role", error ? "alert" : "status");
    message.tabIndex = -1;
    const controls = el("div", null, "signin-actions");
    const moveFocus = row.contains(document.activeElement) || document.activeElement === document.body;
    steps.replaceChildren(message, controls);
    if (moveFocus && !resume) message.focus({preventScroll: true});
    return { message, controls };
  }

  function close() {
    savedAttempt(provider, null);
    steps.remove();
    row.querySelector(".connection-actions").hidden = false;
    row.querySelector(".account-trigger")?.focus({preventScroll: true});
  }

  function choices(controls) {
    if (apiKey) controls.append(button("Use an API key", () => {
      close();
      apiKey(row.querySelector(".account-trigger"));
    }, "quiet"));
    controls.append(button("Cancel", close, "quiet"));
  }

  async function finish() {
    close();
    await connected();
  }

  function retry(message) {
    savedAttempt(provider, null);
    const view = show(message, true);
    view.controls.append(button("Try again", start, "primary"));
    choices(view.controls);
  }

  async function start() {
    const view = show("Opening " + service + " sign-in…");
    try {
      const attempt = await api.action("provider-login", {provider, change});
      if (!view.message.isConnected) return;
      savedAttempt(provider, attempt.id);
      observe(attempt.id);
    } catch (error) {
      if (view.message.isConnected) retry(error.message);
    }
  }

  function observe(id) {
    const {message, controls} = show("Waiting for " + service + " to confirm your sign-in.");
    const prompt = el("div", null, "signin-device");
    prompt.hidden = true;
    steps.insertBefore(prompt, controls);
    let timer, stopping = false, lastPrompt = "";
    async function stop(restart) {
      if (stopping) return;
      stopping = true;
      clearTimeout(timer);
      prompt.replaceChildren();
      prompt.hidden = true;
      lastPrompt = "";
      controls.replaceChildren();
      message.textContent = restart ? "Starting a new sign-in…" : "Canceling sign-in…";
      try {
        const state = await api.action("provider-login-cancel", {provider, identifier: id});
        if (!message.isConnected) return;
        if (state.state === "connected") return await finish();
        savedAttempt(provider, null);
        if (restart) await start();
        else close();
      } catch {
        if (message.isConnected) {
          message.textContent = "Could not cancel sign-in. Check again or retry.";
          pendingActions();
          controls.prepend(button("Check again", () => { pendingActions(); return poll(); }, "primary"));
        }
      } finally { stopping = false; }
    }
    function pendingActions() {
      controls.replaceChildren(button("Start over", () => stop(true)), button("Cancel", () => stop(false), "quiet"));
    }
    pendingActions();
    async function poll() {
      if (!message.isConnected || stopping) return;
      try {
        const state = await api.action("provider-login-status", {provider, identifier: id});
        if (!message.isConnected || stopping) return;
        if (state.state === "connected") return await finish();
        if (state.state !== "connecting") return retry(state.message || "Sign-in ended before the account was connected.");
        message.textContent = "Finish signing in with " + service + ". This page updates automatically.";
        if (state.verification_url && state.verification_url !== lastPrompt) {
          lastPrompt = state.verification_url;
          prompt.hidden = false;
          prompt.append(externalLink("Open " + service + " sign-in", lastPrompt));
          if (state.device_code) {
            prompt.append(el("code", state.device_code));
            if (navigator.clipboard) prompt.append(button("Copy code", async (opener) => {
              try { await navigator.clipboard.writeText(state.device_code); opener.textContent = "Copied"; }
              catch { message.textContent = "Select the code and copy it into GitHub."; }
            }, "quiet"));
          }
        }
        timer = setTimeout(poll, 1500);
      } catch {
        if (!message.isConnected || stopping) return;
        message.textContent = "Could not check sign-in. Check again or start a fresh attempt.";
        pendingActions();
        controls.prepend(button("Check again", () => { pendingActions(); return poll(); }, "primary"));
      }
    }
    poll();
  }

  async function findAccount() {
    const {message, controls} = show("Looking for a signed-in " + client + " account on this computer…");
    controls.append(button("Sign in with " + service, start, "secondary"));
    choices(controls);
    let account;
    try {
      account = await api.action("provider-local-account", {provider});
    } catch {
      if (message.isConnected) message.textContent = "Could not check the local account. You can still sign in with " + service + ".";
      return;
    }
    if (!message.isConnected) return;
    if (!account.installed) {
      message.textContent = client + " is missing, so install it to sign in with " + service + ".";
      controls.replaceChildren(externalLink("Get " + client, installURL), button("Check again", findAccount));
      choices(controls);
      return;
    }
    if (!account.identity || (change && account.identity === currentIdentity)) return start();
    message.textContent = "Signed in on this computer";
    controls.prepend(button("Continue as " + account.identity, async () => {
      const pending = show("Connecting your account…");
      try {
        await api.action("provider-use-local", {provider, expected_identity: account.identity});
        if (pending.message.isConnected) await finish();
      } catch (error) {
        if (!pending.message.isConnected) return;
        const view = show(error.message, true);
        view.controls.append(button("Try again", findAccount, "primary"), button("Sign in with " + service, start));
        choices(view.controls);
      }
    }, "primary"));
  }
  if (resume) observe(resume);
  else findAccount();
}
