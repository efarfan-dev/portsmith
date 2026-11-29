/* Shows run timing and provider usage on Workbench, Projects, and Settings. */
import { evidenceDialog } from "./evidence-dialog.js";
import { get } from "../shared/api-client.js";
import { button, dialog, el, link } from "../shared/ui.js";
import { icon } from "../shared/icons.js";
import { mountRamScanner } from "../shared/local-ram.js";

const format = new Intl.NumberFormat(undefined, {maximumFractionDigits:6});
const money = new Intl.NumberFormat(undefined, {style:"currency",currency:"USD",maximumFractionDigits:6});
const date = value => new Date(value).toLocaleString(undefined, {dateStyle:"medium",timeStyle:"medium"});
const name = provider => provider === "claude" ? "Claude" : "Codex";

export function duration(seconds) {
  const n = Math.max(0, Math.floor(seconds));
  const days = Math.floor(n / 86400), hours = Math.floor(n / 3600) % 24, mins = Math.floor(n / 60) % 60;
  if (days) return days+"d "+hours+"h "+mins+"m";
  if (hours) return hours+"h "+mins+"m "+n%60+"s";
  return mins ? mins+"m "+String(n%60).padStart(2,"0")+"s" : n+"s";
}

const usd = value => value > 0 && value < .000001 ? "<"+money.format(.000001) : money.format(value);

function total(rows, key, display) {
  const values = rows.map(row => row[key]).filter(Number.isFinite);
  if (!values.length) return {text:rows.length ? "Not reported" : "No requests", detail:"", unknown:true};
  const sum = values.reduce((a,b) => a+b, 0);
  const partial = rows.some(row => row.usage_partial && Number.isFinite(row[key]));
  const missing = values.length < rows.length;
  const detail = [missing ? values.length+" of "+rows.length+" reported" : "", partial ? "Includes partial usage" : ""].filter(Boolean).join(" · ");
  return {text:(partial || missing ? "≥ " : "")+display(sum), detail};
}
function requestCost(request) {
  // Saved summaries from earlier versions may contain a provider quote only.
  return request.token_cost || {usd:request.estimated_cost_usd, basis:"provider"};
}

function minimumUSD(amount) {
  const floor = Math.floor(amount * 1_000_000 + 1e-9) / 1_000_000;
  return amount > 0 && floor === 0 ? "> " + usd(0) : "≥ " + usd(floor);
}

function costReading(requests) {
  const quotes = requests.map(requestCost);
  const priced = quotes.filter(quote => Number.isFinite(quote.usd));
  if (!priced.length) {
    const missingRate = quotes.some(quote => quote.basis === "missing_rate");
    return {text:!quotes.length ? "No requests" : missingRate ? "Rate unavailable" : "Not reported", detail:""};
  }
  const amount = priced.reduce((sum, quote) => sum + quote.usd, 0);
  const details = [];
  if (priced.length < quotes.length) details.push(priced.length + " of " + quotes.length + " requests priced");
  if (priced.some(quote => quote.partial)) details.push("Includes partial usage");
  return {text:details.length ? minimumUSD(amount) : usd(amount), detail:details.join(" · ")};
}

const credits = value => format.format(value / 1000000);
function line(label, value) {
  const row = el("div",null,"usage-line");
  row.append(el("dt",label),el("dd",value));
  return row;
}
function accountPanel(provider, journey, onRead) {
  const section = el("section",null,"usage-account");
  const heading = el("div",null,"usage-account-heading");
  const status = el("div",null,"usage-account-body");
  status.setAttribute("aria-live","polite");
  let started = false;
  const refresh = el("button","Refresh","quiet usage-refresh");
  refresh.type = "button";
  refresh.setAttribute("aria-label","Refresh usage");
  refresh.onclick = read;
  refresh.prepend(icon("refresh"));
  heading.append(el("h3",journey ? "Current allowance" : name(provider)+" account"),refresh);
  section.append(heading,status);
  async function read() {
    if (refresh.getAttribute("aria-busy") === "true") return;
    started = true;
    refresh.setAttribute("aria-busy","true");
    status.setAttribute("aria-busy","true");
    if (!status.childElementCount) status.textContent="Reading account usage…";
    try {
      const params=new URLSearchParams({provider});
      if (journey) params.set("journey",journey);
      const data=await get("/api/provider-usage?"+params);
      if (!section.isConnected) return;
      if (data.run_metrics) onRead?.(data.run_metrics);
      status.replaceChildren();
      if (data.state === "disconnected") {
        status.append(el("p","Connect this provider in Settings to see account usage."));
        return;
      }
      if (data.state === "unavailable") {
        status.append(el("p","The provider’s usage service could not be reached. Refresh to try again."));
        return;
      }
      const allowance=data.allowance || {}, numbers=el("dl",null,"usage-numbers");
      if (provider === "codex") {
        const balance=allowance.balance;
        numbers.append(line("Prepaid credit balance",allowance.unlimited ? "Unlimited" : balance != null ? format.format(Number(balance)) : allowance.has_credits === false ? "No prepaid credits" : "Not reported"));
      }
      for (const window of allowance.windows || []) {
        const mins=window.minutes;
        const label=mins === 10080 ? "Weekly usage" : mins === 300 ? "5-hour usage" : mins ? duration(mins*60)+" usage" : "Plan usage";
        const row=line(label,format.format(window.used_percent)+"% used");
        const meter=el("meter");
        meter.min=0;meter.max=100;meter.value=window.used_percent;meter.setAttribute("aria-label",label);
        row.append(meter);
        if (window.resets_at) row.append(el("small","Resets "+date(window.resets_at*1000)));
        numbers.append(row);
      }
      status.append(numbers);
      if (provider === "claude") {
        if (!allowance.windows?.length) status.append(el("p","This connection did not report a usage window."));
        status.append(link(data.billing_route === "api" ? "Open Claude billing ↗" : "Open Claude account usage ↗",
          data.billing_route === "api" ? "https://platform.claude.com/settings/billing" : "https://claude.ai/settings/usage"));
      }
      if (data.checked_at) status.append(el("small","Checked "+date(data.checked_at),"usage-asof"));
    } catch {
      if (section.isConnected) status.textContent="Account usage could not be loaded. Refresh to try again.";
    } finally { refresh.removeAttribute("aria-busy"); status.removeAttribute("aria-busy"); }
  }
  return {section, read, load() { if (!started) read(); }};
}
export function openAccountUsage(provider, opener) {
  const modal=dialog("Account usage",{layout:"compact", returnFocus:opener});
  modal.dialog.classList.add("account-dialog");
  const panel=accountPanel(provider);
  modal.body.append(panel.section);
  panel.read();
}
function reading(box, label, value, detail, unknown=false) {
  box.classList.toggle("unreported",unknown);
  box.replaceChildren(el("dt",label),el("dd",value));
  if (detail) box.append(el("small",detail));
}
function elapsed(metrics) {
  return metrics.elapsed_seconds ?? (Date.now()-Date.parse(metrics.started_at))/1000;
}
function workTime(metrics) {
  if (!Number.isFinite(metrics?.work_seconds)) return null;
  const start = Date.parse(metrics.work_since);
  return metrics.work_seconds + (Number.isFinite(start) ? Math.max(0, (Date.now() - start) / 1000) : 0);
}
function runInterval(metrics) {
  const start = new Date(metrics.started_at);
  if (!metrics.ended_at) return "Started " + date(start);
  const end = new Date(metrics.ended_at);
  const times = new Intl.DateTimeFormat(undefined, {dateStyle:"medium",timeStyle:"medium"});
  return times.formatRange ? times.formatRange(start,end) : date(start) + " – " + date(end);
}

function breakdown(metrics, provider) {
  const section = el("section",null,"usage-breakdown");
  const summary = el("dl",null,"usage-summary");
  const clock = line(workTime(metrics) === null ? "Elapsed time" : "Work time", duration(workTime(metrics) ?? elapsed(metrics)));
  clock.lastElementChild.classList.add("usage-duration");
  const cost = costReading(metrics.requests);
  const costLine = line("Est. token cost · USD", cost.text);
  costLine.classList.add("usage-cost");
  if (cost.detail) costLine.append(el("small", cost.detail));
  summary.append(clock,line("Repair attempts",format.format(metrics.repair_attempts)),costLine);
  const interval = el("p",runInterval(metrics),"usage-interval");
  interval.prepend(icon("history"));
  section.append(summary,interval);

  const title = el("h3","Tokens by request");
  section.append(title);
  const billing = [], calculations = [];
  const ordinals = {repair:0,explanation:0};
  if (metrics.requests.length) {
    const table = el("table",null,"request-counts");
    table.setAttribute("aria-label","Tokens by model request");
    const header = table.createTHead().insertRow();
    for (const label of ["Request","Input","Output","Total","Est. USD"]) {
      const th = el("th",label);
      th.scope = "col";
      header.append(th);
    }
    const body = table.createTBody();
    for (const request of metrics.requests) {
      const repair = request.kind === "repair";
      const operation = (repair ? "Repair " : "Explanation ") + (++ordinals[repair ? "repair" : "explanation"]);
      const row = body.insertRow(), id = el("th",operation);
      id.scope = "row";
      id.append(el("small",request.model || name(request.provider || provider)));
      const status = [request.failed ? (repair ? "Repair failed" : "Request failed") : "", request.usage_partial ? "Partial usage" : ""].filter(Boolean).join(" · ");
      if (status) id.append(el("small",status));
      if (request.message_id) billing.push(line(operation + " · Claude message", request.message_id));
      row.append(id);
      const counts = [request.input_tokens, request.output_tokens, request.tokens];
      if (counts.some(Number.isFinite)) {
        for (const value of counts) {
          const cell = row.insertCell();
          cell.textContent = Number.isFinite(value) ? (request.usage_partial ? "≥ " : "") + format.format(value) : "—";
          if (!Number.isFinite(value)) cell.setAttribute("aria-label","Not reported");
        }
      } else {
        const cell = row.insertCell();
        cell.colSpan = counts.length;
        cell.className = "usage-unreported";
        cell.textContent = "Not reported";
      }
      const quote = requestCost(request);
      const costCell = row.insertCell();
      costCell.className = "request-cost";
      costCell.textContent = Number.isFinite(quote.usd) ? (quote.partial ? minimumUSD(quote.usd) : usd(quote.usd)) : "—";
      costCell.title = Number.isFinite(quote.usd)
        ? quote.basis === "provider" ? "Provider estimate" : "Calculated from recorded tokens"
        : quote.basis === "missing_rate" ? "Rate unavailable for this model" : "Usage not reported";
      costCell.setAttribute("aria-label", costCell.textContent + " · " + costCell.title);
      if (quote.items?.length) {
        const formula = quote.items.map(item => format.format(item.tokens) + " " +
          item.label.toLowerCase() + " × " + usd(item.rate)).join(" + ");
        calculations.push(line(operation + " · " + request.model, "(" + formula + ") / 1M = " + usd(quote.usd)));
      }
      if (request.estimated_credits_micros != null) billing.push(line(operation,credits(request.estimated_credits_micros)+" estimated credits"));
    }
    const tableWrap = el("div", null, "request-table-wrap");
    tableWrap.append(table);
    section.append(tableWrap);
  } else section.append(el("p","No model requests recorded yet.","usage-empty"));

  const notes = el("details",null,"usage-notes");
  const wall = el("strong",duration(elapsed(metrics)),"usage-wall-time");
  const wallLine = el("p");
  wallLine.append("Total elapsed time ", wall, " · includes queues and review.");
  notes.append(el("summary","Timing and billing details"), wallLine);
  if (workTime(metrics) !== null) notes.append(el("p","Work time includes processing and runner queues. It pauses during review and while a run needs attention."));
  if (metrics.requests.length) {
    notes.append(el("p","Input tokens count the text and code the model read. Output tokens count what it generated."));
    if (billing.length) {
      const ledger = el("dl",null,"usage-numbers");
      ledger.append(...billing);
      notes.append(ledger);
    }
    const calculated = metrics.requests.filter(request => requestCost(request).basis === "tokens");
    if (calculated.length) {
      notes.append(el("p", "USD estimates use standard API rates for the recorded model. Input, cache reads, cache writes and output are priced separately. Subscription charges can differ."));
      if (calculated.some(request => request.token_cost.default_write))
        notes.append(el("p", "Cache writes without a recorded lifetime use the short-lived write rate."));
      const ledger = el("dl", null, "usage-cost-calculations");
      ledger.append(...calculations);
      notes.append(ledger);
      const sources = el("p", null, "usage-rate-sources");
      for (const vendor of new Set(calculated.map(request => request.provider))) {
        const source = vendor === "claude"
          ? link("Claude token rates", "https://platform.claude.com/docs/en/about-claude/pricing")
          : link("OpenAI token rates", "https://developers.openai.com/api/docs/models/gpt-6.1-sol");
        source.target = "_blank";
        source.rel = "noopener";
        sources.append(source);
      }
      notes.append(sources);
    }
    if (metrics.requests.some(request => Number.isFinite(requestCost(request).usd) && requestCost(request).basis === "provider"))
      notes.append(el("p", "The provider’s USD estimate is used where supplied."));
    if (cost.detail) notes.append(el("p", "The ≥ amount covers only the usage with recorded token counts and available pricing."));
  }
  section.append(notes);
  return section;
}

function usageViews(modal, runPanel, account, provider) {
  const tablist = el("div",null,"usage-tabs");
  tablist.setAttribute("role","tablist");
  tablist.setAttribute("aria-label","Usage views");
  const panels = [runPanel,account.section];
  const tabs = ["This run",name(provider)+" account"].map((label,index) => {
    const tab = el("button",label);
    tab.type = "button";
    tab.id = modal.dialog.getAttribute("aria-labelledby")+"-usage-"+index;
    const panel = panels[index];
    panel.id = tab.id+"-panel";
    panel.setAttribute("role","tabpanel");
    panel.setAttribute("aria-labelledby",tab.id);
    panel.tabIndex = 0;
    tab.setAttribute("role","tab");
    tab.setAttribute("aria-controls",panel.id);
    tab.onclick = () => activate(index);
    tablist.append(tab);
    return tab;
  });
  function activate(index) {
    panels.forEach((panel,i) => {
      panel.hidden = i !== index;
      tabs[i].tabIndex = i === index ? 0 : -1;
      tabs[i].setAttribute("aria-selected",String(i === index));
    });
    // Account reads can enrich the per-request billing receipts.
    if (index === 1) account.load();
  }
  tablist.onkeydown = event => {
    if (!["ArrowLeft","ArrowRight","Home","End"].includes(event.key)) return;
    event.preventDefault();
    const next = event.key === "Home" ? 0 : event.key === "End" ? 1 : 1-tabs.indexOf(event.target);
    activate(next);
    tabs[next].focus();
  };
  modal.body.append(tablist,...panels);
  activate(0);
  tabs[0].focus({preventScroll:true});
}

export function usageReadings(metrics) {
  if (!metrics) return {time:"—",attempts:"—",tokens:"—",cost:{text:"—",detail:""}};
  const tokens = total(metrics.requests,"tokens",v=>format.format(v));
  return {time:duration(elapsed(metrics)),work:workTime(metrics) === null ? null : duration(workTime(metrics)),attempts:String(metrics.repair_attempts),tokens:tokens.text,cost:costReading(metrics.requests)};
}

export function createRunUsage(journeyId, context = "", {showScanner = true, lane} = {}) {
  const section=el("section",null,"run-usage");
  section.setAttribute("aria-label","Run usage");
  const readouts=el("dl",null,"run-readouts");
  if (!showScanner) readouts.classList.add("run-metrics-only");
  const cells=Array.from({length:4},()=>el("div"));
  cells[0].className="run-duration";
  readouts.append(cells[0],cells[1]);
  if (showScanner) readouts.append(cells[2]);
  readouts.append(cells[3]);
  let metrics, provider, lastKey, lastSecond, visibleDetail;
  function open(opener) {
    const modal = evidenceDialog("Run usage", opener, "usage-dialog", "operations", context);
    if (lane) modal.dialog.dataset.lane = lane;
    const runPanel = el("div",null,"usage-run-panel");
    let detail = breakdown(metrics,provider);
    runPanel.append(detail);
    const selected = provider;
    const account = journeyId && accountPanel(selected,journeyId,updated => {
      if (selected === provider) update(updated,selected);
    });
    visibleDetail = (changed) => {
      if (changed) {
        const disclosed = detail.querySelector("details").open;
        const focused = detail.querySelector("summary") === document.activeElement;
        const replacement = breakdown(metrics,provider);
        replacement.querySelector("details").open = disclosed;
        detail.replaceWith(replacement);
        detail = replacement;
        if (focused) detail.querySelector("summary").focus({preventScroll:true});
      } else {
        detail.querySelector(".usage-duration").textContent = duration(workTime(metrics) ?? elapsed(metrics));
        detail.querySelector(".usage-wall-time").textContent = duration(elapsed(metrics));
      }
    };
    modal.dialog.addEventListener("close",() => { visibleDetail = null; },{once:true});
    if (account) {
      runPanel.addEventListener("toggle",event => {
        if (event.target instanceof HTMLDetailsElement && event.target.open) account.load();
      },true);
      usageViews(modal,runPanel,account,selected);
    } else modal.body.append(runPanel);
  }
  const show=button("Run usage",open,"usage-open");
  if (context) show.setAttribute("aria-label","Run usage for "+context);
  show.append(icon("arrow"));
  section.append(show,readouts);
  section.hidden=true;
  function update(next,selected) {
    if (!next) return;
    section.hidden=false;
    metrics=next;provider=next.provider || selected;
    const seconds=Math.floor(elapsed(metrics));
    const key=JSON.stringify([metrics,selected]);
    const changed=key !== lastKey;
    if (!changed && seconds === lastSecond) return;
    lastSecond = seconds;
    if (visibleDetail) visibleDetail(changed);
    reading(cells[0],workTime(metrics) === null ? "Elapsed" : "Work time",duration(workTime(metrics) ?? seconds));
    if(key===lastKey)return;
    lastKey=key;
    const rows=metrics.requests;
    const tokens=total(rows,"tokens",v=>format.format(v));
    reading(cells[1],"Repair attempts",String(metrics.repair_attempts));
    if (showScanner && !cells[2].hasChildNodes()) mountRamScanner(cells[2]);
    reading(cells[3],"Model tokens",tokens.text,tokens.detail,tokens.unknown);
  }
  return {section,update,open};
}
