/* Connects processor and stage indicators to Workbench's current run phase. */
import { mountStageInputs } from "./stage-art.js";
import { processorConnection } from "../shared/cpu.js";

export function runCircuitState({state, execution_scope, recorded_outcome}) {
  if (processorConnection(state) === "running") return "building";
  if (state.stage === "tests" && execution_scope?.retained_failure) return "failed";
  if (state.stage === "complete" || state.stage === "packaging") {
    if (recorded_outcome?.target_status === "Failed" || recorded_outcome?.output_comparison?.different?.length) return "failed";
    if (recorded_outcome?.target_status === "Passed" || recorded_outcome?.matched || (!recorded_outcome && state.verified)) return "passed";
  }
  return "idle";
}

// Draw in the lane's coordinate system so the traces stay joined to the chip
// when the score wraps, the stage expands or the two readers share a row.
export function mountRunCircuit(stage, chip, terminalHost) {
  const shell = stage.parentElement;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "run-circuit-board");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const clipId = stage.id + "-stage-clip";
  svg.innerHTML = `<defs><clipPath id="${clipId}"><rect/></clipPath></defs>
    <g fill="none" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round">
      <path class="circuit-frame"/>
      <g class="stage-print" clip-path="url(#${clipId})"><g class="cpu-left-bus"/>
        <path class="board-link"/><path class="board-packet" pathLength="100"/><g class="stage-inputs"/></g>
      <path class="circuit-return"/><path class="circuit-flow circuit-return-flow" pathLength="100"/>
      <circle class="evidence-contact" r="2.6"/>
      <g class="terminal-connection" visibility="hidden">
        <path class="terminal-lead"/><path class="terminal-packet" pathLength="100"/>
        <circle class="terminal-contact" r="2.6"/>
      </g>
    </g>`;
  shell.append(svg);
  const face = chip.querySelector(".processor-face");
  const print = face.querySelector(".panel-processor");
  svg.querySelector(".stage-print").append(print);
  const aperture = svg.querySelector("clipPath rect");
  const inputs = mountStageInputs(svg.querySelector(".stage-inputs"));
  const leftBus = svg.querySelector(".cpu-left-bus");
  const leads = [0, 2, 3].map(pin => {
    const lead = document.createElementNS(svg.namespaceURI, "g");
    lead.innerHTML = '<path class="cpu-left-trace"/><path class="cpu-left-current" pathLength="100"/><circle r="1.8"/>';
    leftBus.append(lead);
    return {pin, lead};
  });
  const bridge = svg.querySelector(".board-link");
  const bridgePacket = svg.querySelector(".board-packet");
  const frame = svg.querySelector(".circuit-frame");
  const outlet = svg.querySelector(".circuit-return");
  const returnSignal = svg.querySelector(".circuit-return-flow");
  const evidencePad = svg.querySelector(".evidence-contact");
  const connection = svg.querySelector(".terminal-connection");
  const [wire, packet, socket] = connection.children;
  const pins = Array.from(print.querySelectorAll("[data-pin]"));
  const exit = print.querySelector("[data-pad=edge]");
  const header = terminalHost.querySelector(".console-controls");
  const prompt = terminalHost.querySelector(".console-prompt");
  const mark = shell.querySelector(".lane-provider-mark");
  const tabs = shell.querySelector(".journey-details-nav");
  const motion = matchMedia("(prefers-reduced-motion:no-preference) and (forced-colors:none)");
  let pending, scene = "", lastSignal = "", lastTab, send = false;
  let reviewMotion = [];

  function stopReviewMotion() {
    for (const animation of reviewMotion) animation.cancel();
    reviewMotion = [];
  }

  // The same glint crosses the input lead first, then leaves the output pin.
  function sendReviewPulse(path, delay) {
    const duration = Math.max(170, Math.min(640, path.getTotalLength() * .8));
    reviewMotion.push(path.animate([
      {strokeDashoffset:5, opacity:0},
      {opacity:1, offset:.08}, {opacity:1, offset:.92},
      {strokeDashoffset:-100, opacity:0}
    ], {duration, delay, easing:"linear", id:"review-signal"}));
    return duration;
  }

  function draw() {
    pending = 0;
    const bounds = svg.getBoundingClientRect(), host = stage.getBoundingClientRect();
    const socketBox = face.getBoundingClientRect();
    const middle = socketBox.top + socketBox.height/2;
    const visible = bounds.width && socketBox.width && middle >= host.top && middle <= host.bottom;
    svg.style.visibility = visible ? "" : "hidden";
    if (!visible) {
      send = false;
      lastTab = undefined;
      stopReviewMotion();
      connection.setAttribute("visibility", "hidden");
      return;
    }
    function position(node) {
      const r = node.getBoundingClientRect();
      return {x:r.left-bounds.left, y:r.top-bounds.top, width:r.width, height:r.height};
    }
    function center(node) {
      const r = position(node);
      return [r.x+r.width/2, r.y+r.height/2];
    }
    function fit(node, box) {
      for (const key of ["x","y","width","height"]) node.setAttribute(key, box[key]);
    }
    fit(aperture, position(stage));
    print.setAttribute("viewBox", stage.querySelector(".build-board") ? "75 15 130 130" : "0 0 260 160");
    fit(print, position(face));
    const contacts = pins.map(center);
    const [ex,ey] = center(exit);
    shell.style.setProperty("--die-x", (ex+contacts[0][0])/2+"px");
    shell.style.setProperty("--die-y", ey+"px");
    const head = position(mark);
    const rail = Math.max(2, Math.min(7, head.x/2));
    const nav = position(tabs);
    const seam = host.bottom - bounds.top - 1;
    const right = bounds.width - 5;

    const meter = stage.querySelector(".workflow-meter");
    const tick = meter && position(meter);
    const startY = head.y + head.height/2;
    const meterY = tick && tick.y + tick.height/2;
    frame.setAttribute("d", tick?.width && meterY > host.top-bounds.top ?
      `M${head.x} ${startY} L${rail} ${startY+head.x-rail} V${meterY-4} q0 4 4 4 H${tick.x}` : "");
    let sources = [];
    let railEnd = 0;
    const stations = stage.querySelector(".build-board");
    let bridgePath = "";
    if (stations) {
      // Align both station leads with the processor’s axial pin.
      contacts[1][1] = ey;
      const sourceNode = stations.querySelector(".board-input");
      const targetNode = stations.querySelector(".board-artifact");
      const a = position(sourceNode), b = position(targetNode);
      const [first, last] = a.x <= b.x ? [a,b] : [b,a];
      const start = first.x + first.width + 6, finish = last.x - 6;
      const sameRow = Math.abs(a.y+a.height/2-b.y-b.height/2) < 3;
      if (sameRow && finish > start) bridgePath = `M${start} ${ey} H${finish}`;
      if (!sameRow) {
        const [upper, lower] = a.y < b.y ? [sourceNode, targetNode] : [targetNode, sourceNode];
        const top = position(upper.firstElementChild), bottom = position(lower.firstElementChild);
        if (top.width && bottom.width && bottom.y > top.y + top.height + 4) {
          bridgePath = `M${top.x+top.width/2} ${top.y+top.height+2} L${bottom.x+bottom.width/2} ${bottom.y-2}`;
        }
      }
      const outlet = sameRow ? last : (a.y > b.y ? a : b);
      const x = outlet.x + outlet.width + 6;
      if (x < contacts[1][0]) {
        sources = [{x,y:sameRow ? ey : outlet.y+outlet.height/2,selected:true}];
        railEnd = x + 5;
      }
    } else {
      const emitter = stage.querySelector(".workflow-detail");
      if (emitter?.textContent && emitter.getClientRects().length) {
        const range = document.createRange();
        range.selectNodeContents(emitter);
        const last = [...range.getClientRects()].at(-1);
        if (last) {
          const x = Math.min(last.right, emitter.getBoundingClientRect().right)-bounds.left+7;
          sources = [{x,y:last.top+last.height/2-bounds.top,selected:true}];
          railEnd = Math.min(contacts[0][0],position(stage.querySelector(".decision-scroll")).x+
            stage.querySelector(".decision-scroll").offsetWidth+12);
        }
      }
    }
    leftBus.setAttribute("visibility", stations ? "visible" : "hidden");
    if (stations) {
      const board = position(stations);
      const input = position(stations.querySelector(".board-input"));
      const artifact = position(stations.querySelector(".board-artifact"));
      // Use the lower margin to route around the station labels, even in a split lane.
      const bottom = Math.max(input.y + input.height, artifact.y + artifact.height);
      leads.forEach(({pin, lead}, i) => {
        const [x, y] = contacts[pin];
        const endY = bottom + 5 + i * 3;
        const knee = x - 12 - i * 5;
        const runway = Math.min(28, Math.max(0, endY - y - 6));
        const endX = Math.max(2, board.x - 12) + i * 6;
        const path = `M${x} ${y} H${knee} l-6 6 V${endY-runway} l${-runway} ${runway} H${endX}`;
        for (const line of lead.querySelectorAll("path")) line.setAttribute("d", path);
        const pad = lead.lastElementChild;
        pad.setAttribute("cx", endX);
        pad.setAttribute("cy", endY);
      });
    }
    bridge.setAttribute("d",bridgePath);
    bridgePacket.setAttribute("d",bridgePath);
    const d = inputs.draw(sources, contacts, railEnd);
    const activeTab = tabs.querySelector('[aria-selected="true"]');
    const tab = activeTab && position(activeTab);
    const target = tab?.width ? tab.x+tab.width/2 : right-8;
    const dock = tab?.width ? tab.y : seam;
    const bend = Math.max(0, Math.min(9,(right-ex)/2,(dock-ey)/3));
    const boardBottom = position(stage.querySelector(".build-board") || stage);
    const line = stations ? `M${ex} ${ey} H${right-7} l5 5 V${boardBottom.y+boardBottom.height-3} l-4 4 h-32` : `M${ex} ${ey} H${right-bend} Q${right} ${ey} ${right} ${ey+bend} V${dock-bend} Q${right} ${dock} ${right-bend} ${dock} H${target}`;
    outlet.setAttribute("d",line);
    returnSignal.setAttribute("d",line);
    evidencePad.setAttribute("cx",target);
    evidencePad.setAttribute("cy",dock);
    evidencePad.style.display = tab?.width ? "" : "none";
    const tabChanged = lastTab && activeTab && lastTab !== activeTab;
    if (scene === "review" && (send || tabChanged)) {
      stopReviewMotion();
      if (motion.matches && tab?.width && !document.hidden && host.bottom>0 && host.top<innerHeight) {
        if (stations) {
          const lead = bridgePath ? sendReviewPulse(bridgePacket,0) : 0;
          const arrival = lead + (d ? sendReviewPulse(inputs.packet,lead) : 0);
          reviewMotion.push(print.querySelector(".processor-state-rim").animate(
            [{opacity:.9}, {opacity:.26}], {duration:260,delay:arrival,id:"review-arrival"}));
          const outgoing = print.querySelectorAll(".die-current");
          outgoing.forEach((path,index) => sendReviewPulse(path, arrival + index * 70));
        }
      }
    }
    send = false;
    lastTab = activeTab;

    const icon = position(prompt);
    connection.setAttribute("visibility", !stations && icon.width && icon.height && nav.width ? "visible" : "hidden");
    if (!icon.width || !icon.height || !nav.width) return;
    const x = icon.x+icon.width/2, y = icon.y+1;
    const receiver = position(header).y+1;
    // Follow the tab's upper edge and the outside gutter, clear of its label.
    const terminal = `H${rail+3} Q${rail} ${dock} ${rail} ${dock+3} V${receiver-3} Q${rail} ${receiver} ${rail+3} ${receiver} H${x} V${y}`;
    wire.setAttribute("d",`M${target} ${dock} `+terminal);
    packet.setAttribute("d",line+terminal);
    socket.setAttribute("cx", x);
    socket.setAttribute("cy", y);
  }
  function schedule() {
    if (!pending) pending = requestAnimationFrame(draw);
  }
  function update(nextScene, signal, active) {
    if (scene !== nextScene) stopReviewMotion();
    if (scene === "review" && scene === nextScene && lastSignal && signal !== lastSignal) send = true;
    scene = nextScene;
    lastSignal = signal;
    shell.dataset.signalScene = scene;
    shell.toggleAttribute("data-signal-running", active && (scene === "repair" || scene === "build"));
    schedule();
  }
  let landing, queuedTone;
  function receive(tone) {
    if (document.hidden) return;
    if (landing) {
      // Finish the packet already on the wire. A burst with any error gets an error pulse.
      if (queuedTone !== "error") queuedTone = tone;
      return;
    }
    cancelAnimationFrame(pending);
    draw();
    if (!svg.getClientRects().length || svg.style.visibility === "hidden" ||
        connection.getAttribute("visibility") !== "visible") return;
    shell.dataset.outputTone = tone;
    const color = "var(--terminal-signal)";
    let arrival = 0;
    if (motion.matches) {
      // The error packet has a second, shorter dash behind its leading dash.
      const length = tone === "error" ? 6 : 4;
      const duration = Math.min(950, Math.max(540, packet.getTotalLength() * .85));
      packet.animate([
        {strokeDashoffset:String(length),opacity:0}, {opacity:1,offset:.05},
        {opacity:1,offset:.96}, {strokeDashoffset:"-100",opacity:0}
      ], {duration,easing:"linear",id:"terminal-output-travel"});
      arrival = duration * 100 / (100 + length);
      socket.animate([{fill:color,stroke:color,strokeWidth:2.5},{}],
        {duration:220,delay:arrival,easing:"ease-out",id:"terminal-output-received"});
    }
    const peak = {offset:.18,stroke:color,borderColor:color};
    if (motion.matches) peak.boxShadow = "0 0 7px 1px color-mix(in srgb,var(--terminal-signal) 60%,transparent)";
    landing = prompt.animate([{},peak,{}],
      {duration:280,delay:arrival,easing:"linear",id:"terminal-icon-glow"});
    landing.onfinish = () => {
      landing = null;
      delete shell.dataset.outputTone;
      const next = queuedTone;
      queuedTone = null;
      if (next) receive(next);
    };
  }
  function cancelPulse() {
    stopReviewMotion();
    queuedTone = null;
    if (landing) {
      landing.onfinish = null;
      landing.cancel();
      landing = null;
    }
    for (const animation of connection.getAnimations({subtree:true})) animation.cancel();
    delete shell.dataset.outputTone;
  }
  let inView = true;
  function syncVisibility() {
    const suspended = document.hidden || !inView;
    svg.toggleAttribute("data-suspended", suspended);
    if (suspended) cancelPulse();
  }
  const visibility = new IntersectionObserver(([entry]) => {
    inView = entry.isIntersecting;
    syncVisibility();
  });
  visibility.observe(stage);
  document.addEventListener("visibilitychange", syncVisibility);
  const observer = new ResizeObserver(schedule);
  for (const element of [shell, stage, chip, face, tabs, stage.querySelector(".decision-scroll"), header, prompt, shell.querySelector(".working-bar"), shell.querySelector(".workflow-track"), shell.querySelector(".lane-identity")]) {
    if (element) observer.observe(element);
  }
  stage.addEventListener("workbench-heading", schedule);
  stage.addEventListener("scroll", schedule, {passive:true});
  document.fonts.addEventListener("loadingdone", schedule);
  motion.addEventListener("change", cancelPulse);
  schedule();
  function destroy() {
    observer.disconnect();
    visibility.disconnect();
    document.removeEventListener("visibilitychange", syncVisibility);
    cancelAnimationFrame(pending);
    stage.removeEventListener("workbench-heading", schedule);
    stage.removeEventListener("scroll", schedule);
    document.fonts.removeEventListener("loadingdone", schedule);
    motion.removeEventListener("change", cancelPulse);
    cancelPulse();
    svg.remove();
  }
  return {receive, destroy, schedule, update};
}
