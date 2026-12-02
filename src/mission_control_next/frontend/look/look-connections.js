/* Adds inline connection help and account artwork on Settings. */

export function setupConnectionHelp({ h, scan }) {
  /* ---------- Connections: how to connect, inside each account's own section ----------
     A new user met four account cards, each mostly empty, with no word on what to do or in what
     order. Each section now uses its own empty space for a short "How to connect": what the
     account is for, three numbered steps with the finished ones ticked, and where to go next once
     this one is done. The steps describe the app's own buttons in that section; pressing them is
     still the user's own action, and every approval the app asks for is still asked.
     (An earlier version put one strip in the page header; it was removed as cluttered.)
     Reads the saved connection state; changes nothing. */
  const CARDS = {
    codex: {link: "#codex-connection", name: "Codex", tag: "Needed for repairs", why: "Portsmith asks this account to suggest tests, propose repairs and explain results.",
      steps: ["Press Sign in to Codex, below.", "Continue with the account already on this computer, or sign in with ChatGPT in the browser.", "The account then shows here. Check connection confirms it still works, any time."]},
    claude: {link: "#claude-connection", name: "Claude", tag: "Optional", why: "Only needed if you want a second model's answer side by side. You can skip it.",
      steps: ["Press Sign in to Claude, below (or Use an API key).", "Continue with the account already on this computer, or sign in in the browser.", "The account then shows here. Switch on Compare models in the Workbench whenever you want a second answer."]},
    github: {link: "#github-connection", name: "GitHub", tag: "Needed to run checks", why: "Your checks are built and run on GitHub, in a private repository that you own.",
      steps: ["Press Sign in to GitHub, below.", "Continue as the account already on this computer, or sign in with GitHub in the browser (it gives you a short code to paste).", "Choose where your checks run, in GitHub Actions."]},
    actions: {link: "#repository-settings", name: "GitHub Actions", tag: "Needed to run checks", why: "This is the repository your checks run in, and the small set of files (the worker) that runs them.",
      steps: ["Sign in to GitHub first.", "Press Choose repository, then pick one of your private repositories, or Create private repository to have one made for you.", "Press Review worker setup, read what will be added, and publish it."]},
  };
  let connState = null, connAt = 0, connAsking = false;
  const jump = link => document.querySelector('.connections-layout a[href="' + link + '"]')?.click();
  function howTo() {
    if (document.body.dataset.page !== "settings") return;
    if (!connAsking && Date.now() - connAt > 3000 && !document.hidden) {
      connAsking = true; connAt = Date.now();
      fetch("/api/settings", {cache: "no-store"}).then(r => r.ok ? r.json() : null).then(value => {
        connAsking = false;
        const pick = value?.selections;
        if (!pick) return;
        const provider = name => pick[name]?.selected ? 3 : 0, repo = pick.repository;      // an account that is chosen is set up; "Check connection" is a health check, not a setup step
        const next = {codex: provider("codex"), claude: provider("claude"),
          github: !pick.github?.selected ? 0 : !repo ? 2 : 3,
          actions: !pick.github?.selected ? 0 : !repo ? 1 : !repo.worker_installed ? 2 : 3, repo: repo?.full_name || ""};
        if (JSON.stringify(next) !== JSON.stringify(connState)) {connState = next; scan();}
      }).catch(() => {connAsking = false;});
      if (!howTo.timer) howTo.timer = setInterval(scan, 3500);        // keeps the ticks current while someone works through the steps
    }
    if (!connState) return;
    // The card's own status wins: an account whose sign-in expired, changed or was signed out is not connected, whatever was chosen.
    const seen = id => document.querySelector('.connection-signals a[href="#' + id + '-connection"]')?.dataset.state;
    const broken = id => ["signed_out", "expired", "changed"].includes(seen(id === "actions" ? "github" : id));
    // An account can be chosen while its last check got no answer, such as with no internet. Then nothing here says it is connected.
    const unsure = id => ["unavailable", "offline", "rate_limited", "client_changed"].includes(seen(id === "actions" ? "github" : id));
    const allSure = !["codex", "github"].some(unsure);
    const reached = id => broken(id) ? 0 : connState[id];
    const todo = ["codex", "github", "actions"].filter(id => reached(id) < 3);          // Claude is optional, so it never holds anything up
    for (const [id, card] of Object.entries(CARDS)) {
      const row = document.querySelector(id === "actions" ? "#repository-settings" : "#" + id + "-connection");
      if (!row) continue;
      const done = reached(id), again = broken(id) && id !== "actions", after = todo.find(other => other !== id), key = JSON.stringify([done, after || "", connState.repo, again, unsure(id), allSure]);
      let block = row.querySelector(":scope > .up-howto");
      if (block && block.dataset.key === key) continue;
      block?.remove();
      block = h("section", "up-howto"); block.dataset.key = key; block.dataset.done = done;
      block.setAttribute("aria-label", "How to connect " + card.name);
      const head = h("header"); head.append(h("small", null, done === 3 ? (unsure(id) ? "Chosen" : "Connected") : again ? "Sign in again" : "How to connect"), h("b", null, card.tag));
      const list = h("ol");
      card.steps.forEach((text, i) => {
        const item = h("li", i < done ? "done" : i === done ? "now" : "todo");
        item.append(h("i", null, i < done ? "✓" : String(i + 1)), h("span", null, text));
        if (i === done && ((id === "github" && i === 2) || (id === "actions" && i === 0))) {
          const go = h("button", "up-howto-go", id === "github" ? "Open GitHub Actions" : "Open GitHub"); go.type = "button";
          go.addEventListener("click", () => jump(id === "github" ? CARDS.actions.link : CARDS.github.link));
          item.append(go);
        }
        list.append(item);
      });
      if (done < 3) block.append(head, h("p", "up-howto-why", card.why), list);     // the steps are for someone still connecting
      else {
        block.append(head);                                                          // once connected, one quiet line is enough
        const foot = h("footer");
        const inRepo = id === "actions" && connState.repo;
        foot.append(h("span", null, unsure(id)
          ? (inRepo ? "Checks run in " + connState.repo + ". GitHub could not be checked." : card.name + " is chosen. Its connection could not be checked.")
          : inRepo ? "Ready. Checks run in " + connState.repo + "." : card.name + " is connected."));
        if (after) {
          const go = h("button", "up-howto-go", "Next: " + CARDS[after].name); go.type = "button";
          go.addEventListener("click", () => jump(CARDS[after].link));
          foot.append(go);
        } else if (allSure) foot.append(h("em", null, "Everything needed is connected."));
        block.append(foot);
      }
      const anchor = id === "actions" ? row.querySelector(":scope > .button-row, :scope > .repository-actions, :scope > .up-floor") : row.querySelector(":scope > .connection-copy")?.nextSibling;
      anchor ? row.insertBefore(block, anchor) : row.append(block);
    }
  }
  return { howTo };
}

export function setupConnectionPlates() {
  /* ---------- 4 · Connections: stacked Access plates ---------- */
  function plates() {
    const list = document.querySelector(".inspector-access dl");
    if (!list || list.dataset.up) return;
    list.dataset.up = "1";
    const rows = [...list.children];
    list.style.setProperty("--n", rows.length);
    let front = 0;
    const place = () => rows.forEach((row, i) => {
      const d = (i - front + rows.length) % rows.length;
      row.style.setProperty("--d", d);
      row.setAttribute("aria-current", String(d === 0));
    });
    rows.forEach((row, i) => {
      row.tabIndex = 0; row.setAttribute("role", "button");
      const bring = () => {front = i; place();};
      row.onclick = bring;
      row.onkeydown = e => {if (e.key === "Enter" || e.key === " ") {e.preventDefault(); bring();}};
    });
    place();
  }
  return { plates };
}
