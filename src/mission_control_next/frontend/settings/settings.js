/* Renders the Settings page's account, model, and repository controls. */
import { savedAttempt, signIn } from "./account-signin.js";
import { openAccountUsage } from "../workbench/run-usage.js";
import { providerMark } from "../shared/provider-marks.js";
import * as api from "../shared/api-client.js";
import {
  el,
  button,
  clear,
  details,
  dialog,
  approvalInput,
  notice,
  run,
} from "../shared/ui.js";

export function mountSettings() {
  const opener = document.querySelector("#settings-button");
  if (opener)
    opener.onclick = () => {
      location.href = "/settings.html";
    };
}
const labels = {
  selected: "Selected",
  connected: "Connected",
  disconnected: "Not connected",
  signed_out: "Sign-in required",
  expired: "Expired",
  changed: "Account changed",
  unavailable: "Status unavailable",
  offline: "Offline",
  rate_limited: "Rate limited",
  checking: "Checking…",
  client_changed: "Client changed",
};
export async function mountSettingsPage() {
  const host = document.querySelector("#connection-settings");
  let config,
    statuses = {};
  const names = { codex: "Codex", github: "GitHub", claude: "Claude" };
  const signals = document.querySelector(".connection-signals");
  const links = new Map();
  const descriptions = {
    codex: "Test suggestions, repair proposals and explanations.",
    github: "Builds and tests in your private execution repository.",
    claude:
      "Optional independent comparison. Connecting leaves comparison off.",
  };
  const state = (provider) => statuses[provider] || config[provider];
  const switcher = document.querySelector(".inspector-switch");
  const access = document.querySelector(".inspector-access");
  const accounts = {codex:["Model account","Project source and memory","Suggests checks, proposes repairs, and answers questions about the selected evidence."],
    claude:["Comparison account","Project source for comparison","Provides an independent model response when a comparison run is enabled."],
    github:["Execution account","Selected private repository","Connects the Workbench to the repository used for builds and tests."],
    actions:["Execution worker","Approved build and test commands","Runs the reviewed commands in the selected GitHub repository."]};
  let selected = "codex", tab = "connection";
  function fromHash() {
    const account = Object.keys(accounts).find(id => location.hash === "#" + (id === "actions" ? "repository-settings" : id + "-connection"));
    if (account) selected = account;
  }
  fromHash();
  function inspect() {
    for (const [id, item] of links) {
      const current = id === selected;
      if (current) item.setAttribute("aria-current","true"); else item.removeAttribute("aria-current");
      const content = document.getElementById(id === "actions" ? "repository-settings" : id + "-connection");
      if (content) content.hidden = !current || tab === "access";
    }
    switcher.hidden = false;
    for (const b of switcher.children) b.setAttribute("aria-pressed",String(b.dataset.inspect === tab));
    access.hidden = tab !== "access";
    if (!access.hidden) {
      const [role, scope, use] = accounts[selected];
      const heading = el("div",null,"connection-title");
      heading.append(providerMark(selected === "actions" ? "github-actions" : selected),el("h2",names[selected] || "GitHub Actions"));
      const facts = el("dl");
      for (const [label, value] of [["Account role",role],["Scope",scope],["Use",use]]) {
        const row = el("div"); row.append(el("dt",label),el("dd",value)); facts.append(row);
      }
      access.replaceChildren(heading,facts);
    }
  }
  switcher.onclick = event => {
    const b = event.target.closest("button[data-inspect]");
    if (b) { tab = b.dataset.inspect; inspect(); }
  };
  window.addEventListener("hashchange",()=>{fromHash();tab="connection";inspect();});
  function showSignal(provider, status) {
    let item = links.get(provider);
    if (!item) {
      item = el("a");
      item.href = "#" + (provider === "actions" ? "repository-settings" : provider + "-connection");
      const text = el("span");
      text.append(el("strong",names[provider] || "GitHub Actions"),el("small",accounts[provider][0]));
      item.append(providerMark(provider === "actions" ? "github-actions" : provider),text,el("i"));
      item.onclick = event => {
        event.preventDefault(); selected = provider; tab = "connection";
        history.replaceState(history.state,"",item.href); inspect();
      };
      links.set(provider,item);
      // Keep model accounts together, followed by execution services.
      signals.replaceChildren(...["codex","claude","github","actions"].map(id=>links.get(id)).filter(Boolean));
    }
    item.dataset.state = status;
    item.lastElementChild.title = labels[status] || status;
    item.setAttribute("aria-label",(names[provider] || "GitHub Actions") + " · " + (labels[status] || status));
  }
  async function load() {
    const next=(await api.get("/api/settings")).selections;
    for (const provider of Object.keys(statuses)) {
      if (JSON.stringify(config?.[provider])!==JSON.stringify(next[provider])) delete statuses[provider];
    }
    config=next;
    if (!host.querySelector(".connection-row[id]")) host.replaceChildren();
    for (const provider of Object.keys(names)) {
      let row = document.getElementById(provider + "-connection");
      if (!row) {
        row = el("section", null, "connection-row");
        row.id = provider + "-connection";
        row.tabIndex = -1;
        host.append(row);
      }
      render(provider);
      const attempt = savedAttempt(provider);
      if (attempt && !row.querySelector(".connection-steps")) signin(provider, attempt);
    }
    renderRepository();
    showSignal("actions", config.repository ? "Configured" : "Not configured");
    signals.hidden = false;
    inspect();
  }
  async function check(provider, explicit=false) {
    const row=document.getElementById(provider+"-connection");
    const previous=state(provider);
    if (previous.state==="checking") return;
    const binding=config[provider];
    statuses[provider]={...previous,state:"checking"};
    showSignal(provider, "checking");
    const status=row.querySelector(".connection-status");
    status.textContent=labels.checking;
    status.classList.remove("success","error");
    row.querySelector(".check-connection")?.setAttribute("aria-disabled","true");
    let result;
    try {
      result=await api.get("/api/connections?provider="+provider);
    } catch {
      result={...binding,state:"unavailable",connected:false,ready:false,
        message:"Could not check this connection. Your selection is retained."};
    }
    if (binding!==config[provider] && JSON.stringify(binding)!==JSON.stringify(config[provider])) return;
    statuses[provider]=result;
    render(provider);
    if (provider==="github" && Boolean(previous.connected)!==Boolean(result.connected)) renderRepository();
    if (explicit) {
      const time=new Date().toLocaleTimeString(undefined,{hour:"numeric",minute:"2-digit",second:"2-digit"});
      row.querySelector(".check-feedback").textContent="Checked at "+time+".";
    }
  }
  async function disconnect(provider) {
    await api.action("disconnect", { provider });
    delete statuses[provider];
    await load();
    const row = document.getElementById(provider + "-connection");
    row.querySelector(".check-feedback").textContent = names[provider] + " disconnected.";
    row.querySelector(".account-trigger")?.focus();
  }

  function apiKey(opener) {
    const view = dialog("Connect an Anthropic API account", { layout: "compact", returnFocus: opener });
    const keyLabel = el("label", "API key"), key = el("input");
    key.type = "password"; key.autocomplete = "off"; key.spellcheck = false;
    keyLabel.append(key);
    const modelLabel = el("label", "Model"), model = el("input");
    model.value = "claude-sonnet-5-5"; modelLabel.append(model);
    const site = el("a", "Create an Anthropic API key");
    site.href = "https://platform.claude.com/settings/keys"; site.target="_blank"; site.rel="noreferrer";
    view.body.append(el("p", "Anthropic bills this API account. Your system credential store keeps the key."), site, keyLabel, modelLabel,
      button("Validate and connect", async () => {
        await api.action("claude-api-select", {api_key:key.value, model:model.value.trim(), actor:"Local account owner"});
        key.value = "";
        view.dialog.close();
        document.querySelector("#claude-connection .connection-steps")?.remove();
        delete statuses.claude;
        await load();
        await check("claude");
      }, "primary"));
    key.focus();
  }

  function signin(provider, resume) {
    const row = document.getElementById(provider + "-connection");
    if (row.querySelector(".connection-steps")) return;
    signIn({
      provider, row, resume, change: !!config[provider]?.selected, currentIdentity: config[provider]?.identity,
      apiKey: provider === "claude" ? apiKey : null,
      connected: async () => {
        delete statuses[provider];
        await load();
        await check(provider);
        if (state(provider).connected) row.querySelector(".check-feedback").textContent = names[provider] + " connected.";
      },
    });
  }
  function render(provider) {
    const row = document.querySelector("#" + provider + "-connection"),
      steps = row.querySelector(".connection-steps"),
      value = state(provider);
    showSignal(provider, value.state);
    const focused=row.contains(document.activeElement) ? document.activeElement : null;
    const controlName=focused?.dataset.control;
    const text = el("div", null, "connection-copy"),
      title = el("div", null, "connection-title");
    title.append(
      providerMark(provider),
      el("h2", names[provider]),
      el(
        "span",
        labels[value.state] || "Status unavailable",
        "connection-status " +
          (value.connected
            ? "success"
            : value.state === "expired" || value.state === "changed"
              ? "error"
              : ""),
      ),
    );
    title.querySelector(".connection-status").setAttribute("role","status");
    const facts = el("dl", null, "inspector-facts");
    for (const [label, detail] of [
      ["Account", value.identity || (value.selected ? "Account selected" : "No account selected")],
      ["Model", value.model],
      ["Sign-in method", value.authentication],
    ]) {
      if (!detail) continue;
      const group = el("div");
      group.append(el("dt", label), el("dd", detail, label === "Account" ? "account-identity" : ""));
      facts.append(group);
    }
    text.append(title, facts);
    text.append(el("p", descriptions[provider], "connection-role"));
    if (value.inference_verified) text.append(el("p", "Live proposal verified", "helper"));
    if (
      [
        "unavailable",
        "client_changed",
        "expired",
        "changed",
        "signed_out",
        "offline",
        "rate_limited",
      ].includes(value.state)
    )
      text.append(el("p", value.message, "connection-message"));
    const actions = el("div", null, "button-row connection-actions");
    if (value.selected) {
      const checkButton=el("button","Check connection","secondary check-connection");
      checkButton.type="button";
      checkButton.dataset.control="check";
      checkButton.setAttribute("aria-label","Check "+names[provider]+" connection");
      checkButton.setAttribute("aria-disabled",String(value.state==="checking"));
      checkButton.onclick=()=>check(provider,true);
      actions.append(checkButton);
      if (provider==="codex" || provider==="claude") {
        const usage=button("Account usage",opener=>openAccountUsage(provider,opener),"quiet");
        usage.dataset.control="usage";
        actions.append(usage);
      }
    }
    const accountLabel=value.selected
      ? ["expired","signed_out"].includes(value.state) ? "Reconnect" : "Change account"
      : "Sign in to "+names[provider];
    const change=button(accountLabel,()=>signin(provider),(value.selected ? "quiet" : "primary")+" account-trigger");
    change.dataset.control="account";
    actions.append(change);
    if (provider === "claude" && !value.selected) actions.append(button("Use an API key", apiKey, "quiet"));
    actions.hidden = Boolean(steps);
    if (value.selected) {
      const remove=button("Disconnect",()=>disconnect(provider),"quiet disconnect");
      remove.dataset.control="disconnect";
      actions.append(remove);
    }
    const feedback=row.querySelector(".check-feedback") || el("p",null,"check-feedback helper");
    feedback.setAttribute("role","status");
    text.append(feedback);
    row.replaceChildren(text,actions);
    if (steps) row.append(steps);
    if (focused?.isConnected) focused.focus({preventScroll:true});
    else if (controlName) row.querySelector('[data-control="'+controlName+'"]')?.focus({preventScroll:true});
  }
  function renderRepository() {
    const host = clear(document.querySelector("#repository-settings")),
      repo = config.repository,
      githubReady = state("github").connected;
    const heading = el("div", null, "section-heading");
    const title = el("div", null, "connection-title");
    title.append(providerMark("github-actions"), el("h2", "GitHub Actions"));
    heading.append(title);
    const form = el("form", null, "repository-form");
    form.hidden = !!repo || !githubReady;
    const chooseRepository = button(
      repo ? "Change repository" : "Choose repository",
      async () => {
        form.hidden = !form.hidden;
        chooseRepository.setAttribute("aria-expanded",String(!form.hidden));
        if (!form.hidden) {
          input.focus();
          if (!names.length) await loadPage();
        }
      },
      "quiet",
    );
    form.id="repository-picker";
    chooseRepository.setAttribute("aria-controls",form.id);
    chooseRepository.setAttribute("aria-expanded",String(!form.hidden));
    chooseRepository.disabled = !githubReady;
    heading.append(chooseRepository);
    host.append(
      heading,
      el("p", "Execution repository", "repository-label"),
      el("p", repo?.full_name || "No repository selected", "repository-name"),
      el(
        "p",
        repo
          ? (repo.private
              ? "Private repository"
              : "Repository privacy needs review") +
              (repo.worker_installed
                ? " · Worker version saved"
                : " · Worker setup required")
          : githubReady
            ? "Choose an existing private repository."
            : config.github.selected
              ? "Check the GitHub connection before choosing a repository."
              : "Connect GitHub before choosing a repository.",
        "helper",
      ),
    );
    const searchLabel = el("label", "Find a private repository"), input = el("input");
    input.type = "search";
    input.placeholder = "Search owner or name";
    searchLabel.append(input);
    const choices = el("select");
    choices.setAttribute("aria-label", "Eligible repositories");
    const names = [];
    let page = 1;
    const more = button("Load more repositories", loadPage, "quiet");
    const save = el("button", "Use selected repository", "secondary");
    save.type = "submit";
    const feedback=el("p",null,"repository-feedback helper");
    feedback.setAttribute("role","status");
    save.disabled=true;
    let loading=false;
    function filter() {
      const selected=choices.value;
      const matches=names.filter(n=>n.toLowerCase().includes(input.value.trim().toLowerCase()));
      choices.replaceChildren(new Option("Choose a private repository",""),...matches.map(n=>new Option(n,n)));
      choices.value=matches.includes(selected) ? selected : "";
      choices.disabled=!matches.length;
      save.disabled=!choices.value;
      if (loading) feedback.textContent="Loading repositories…";
      else if (!matches.length) feedback.textContent=input.value.trim() ? "No matching repositories in the loaded list." : "No eligible private repositories found.";
      else feedback.textContent=matches.length+" "+(matches.length===1 ? "repository" : "repositories")+" shown.";
    }
    async function loadPage() {
      if (loading) return;
      loading=true;
      feedback.textContent="Loading repositories…";
      choices.disabled=!names.length;
      try {
        const found=await api.action("github-repositories",{page});
        for (const name of found.repositories) if (!names.includes(name)) names.push(name);
        page++;
        more.hidden=!found.more;
        more.textContent="Load more repositories";
        loading=false;
        filter();
      } catch (error) {
        loading=false;
        feedback.textContent=error.message;
        more.textContent="Retry loading repositories";
        more.hidden=false;
      }
    }
    choices.onchange=()=>{save.disabled=!choices.value;};
    input.oninput=filter;
    more.hidden=true;
    const create = button("Create private repository…", (opener) => {
      const view = dialog("Create a private GitHub repository", { layout: "compact", returnFocus: opener });
      const owner = config.github.identity, title = el("label", "Repository name"), field = el("input");
      field.maxLength = 80;
      title.append(field);
      view.body.append(el("p", "Owner · " + owner), title, button("Create private repository", async () => {
        const result = await api.action("github-create-private", {name: field.value.trim(), expected_owner: owner});
        if (!names.includes(result.repository)) names.unshift(result.repository);
        input.value = result.repository;
        filter(); choices.value=result.repository; save.disabled=false;
        view.dialog.close(); choices.focus();
      }, "primary"));
    }, "quiet");
    form.append(searchLabel,choices,feedback,more,save,create);
    form.onsubmit = (event) => {
      event.preventDefault();
      if (save.disabled || !choices.value) return;
      run(save,async () => {
        const selected=choices.value;
        await api.action("github-repository",{repository:selected});
        await load();
        notice("Execution repository updated to "+selected+".");
      });
    };
    if (!form.hidden) loadPage().catch(error => notice(error.message,true));
    host.append(form);
    const status = el(
      "p",
      "GitHub work runs only when you explicitly choose it.",
      "helper",
    );
    host.append(status);
    if (repo) {
      const actions = el("div",null,"button-row connection-actions");
      actions.append(button("Check repository",async () => {
        status.textContent = "Checking repository and worker access…";
        const result = await api.action("preflight");
        status.textContent = result.ready ? "Repository and worker access checked." : result.state;
      }), button(repo.worker_installed ? "Review worker update" : "Review worker setup",
        opener => workerReview(repo,opener),"quiet worker-review"));
      host.append(actions);
    }
  }
  async function workerReview(repo, opener) {
    const value = await api.action("worker-prepare"),
      review = dialog("Review execution worker changes", {
        layout: "review", returnFocus: opener,
      });
    review.body.append(
      el("p", "Repository: " + repo.full_name),
      el("p", value.plan.notice),
    );
    for (const file of value.plan.changes)
      review.body.append(details(file.path, el("pre", file.diff, "code")));
    if (!value.plan.changes.length)
      review.body.append(
        el(
          "p",
          "Worker files already match. Approval may record the immutable worker tag. No project runs.",
        ),
      );
    review.body.append(
      el("p", "Review identity: " + value.review_sha256, "mono wrap"),
    );
    const consent = approvalInput(
      review.body,
      "Approve these exact repository changes.",
    );
    const publish = button(
      "Publish reviewed setup",
      async () => {
        if (!consent.checked) return;
        await api.action("worker-publish", {
          review_sha256: value.review_sha256,
        });
        review.dialog.close();
        await load();
      },
      "primary",
    );
    publish.disabled = true;
    consent.onchange = () => (publish.disabled = !consent.checked);
    review.body.append(publish);
  }
  await load();
  await Promise.allSettled(["codex", "github", "claude"].map(provider=>check(provider)));
}
