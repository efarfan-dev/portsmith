/* Routes decorative wires around panels through the shared page shell. */
// Wires follow the actual panel edges. All coordinates are in the main element's CSS pixels.
const svgNS = "http://www.w3.org/2000/svg";
const stationSelector = [
  ".route-controls", "#recent-work", "#recent-work .draft-record", "#latest-result",
  ".record-list article", ".result-summary", ".library-receipt", ".run-detail > a",
  ".connection-row", "#repository-settings", ".working-area",
  ".inspect-evidence", "[data-key=environment-configuration]",
  ".stage-section[data-key=inspect] > details", ".task-header", ".result-heading",
].join(", ");

function svgNode(name, attributes) {
  const node = document.createElementNS(svgNS, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
}

function pathThrough(points) {
  return points.map(([x, y], i) => (i ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1)).join(" ");
}

// The left lead stops in the open space beside the stage copy. The return
// travels up the card's right padding to the seam below the stage selector.
export function mountBoardWires(main) {
  if (!main || main.classList.contains("workbench-workspace") || !window.ResizeObserver) return;
  const header = main.querySelector(".intake-hero, .instrument-header, .project-header");
  if (!header) return;
  const route = main.querySelector(".route-controls");
  const drafts = main.querySelector("#recent-work");
  const reduced = matchMedia("(prefers-reduced-motion: reduce), (forced-colors: active)");
  const svg = svgNode("svg", {class:"board-wires", "aria-hidden":"true", focusable:"false"});
  main.append(svg);
  let pending = 0, signature = "", introTimer = 0, introPlayed = false, lastPulse = -Infinity;

  let stations = new Map();
  let hotTrack;

  const cancel = () => svg.getAnimations({subtree:true}).forEach(animation => animation.cancel());

  function pulse(trackOnly) {
    if (reduced.matches || document.hidden || performance.now() - lastPulse < 360) return;
    clearTimeout(introTimer);
    introPlayed = true;
    lastPulse = performance.now();
    cancel();
    const active = trackOnly instanceof SVGGElement ? [trackOnly] : svg.querySelectorAll("g[data-signal]:not([data-port])");
    for (const track of active) {
      if (route && track.dataset.signal === "trunk") continue;
      const delay = Number(track.dataset.delay);
      const duration = track.dataset.signal === "input" ? 680 : 900;
      track.querySelector(".board-signal").animate([
        {strokeDashoffset:"5",opacity:0}, {opacity:1,offset:.05},
        {strokeDashoffset:"-96",opacity:1,offset:.94}, {strokeDashoffset:"-101",opacity:0}
      ], {duration,delay,easing:"linear"});
      track.querySelector(".board-contact").animate([
        {fill:"#11261c",stroke:"#8db99c"}, {fill:"#c5ffe3",stroke:"#d8fff0",offset:.16},
        {fill:"#a7f5ce",stroke:"#b7fadb",offset:.50}, {fill:"#11261c",stroke:"#8db99c"}
      ], {duration:420,delay:delay+duration*.90,easing:"ease-out"});
    }
  }

  function draw() {
    pending = 0;
    const origin = main.getBoundingClientRect();
    if (!origin.width) return;
    const rect = element => {
      const b = element.getBoundingClientRect();
      return {x:b.left-origin.left, y:b.top-origin.top, w:b.width, h:b.height,
        right:b.right-origin.left, bottom:b.bottom-origin.top};
    };
    const top = rect(header);
    const routes = [];
    const wire = (points, kind = "lead", delay = 0, port) => routes.push({points, kind, delay, port});
    const left = Math.max(4, top.x * .37);
    const socketY = top.y + Math.min(32, top.h * .5);
    const next = main.querySelector(".intake-grid, .library-nav, .connections-layout, .workflow-track, .workspace-columns");
    const lower = next ? rect(next) : top;
    const tapY = Math.max(socketY + 36, lower.y + Math.min(32, lower.h / 2));
    // The margin trunk enters each station from the same side, clear of its controls.
    wire([[top.x,socketY],[left+6,socketY],[left,socketY+6],
      [left,tapY-6],[left+6,tapY],[lower.x,tapY]], "trunk");
    if (left >= 8) {
      wire([[top.x,socketY-4],[left+4,socketY-4],[left-4,socketY+4],
        [left-4,tapY+18],[left+1,tapY+23]], "etch");
    }

    const chip = header.querySelector(".processor-face");
    if (route && chip) {
      const face = rect(chip), panel = rect(route);
      const split = drafts && !drafts.hidden && Math.abs(rect(drafts).y - panel.y) < 2;
      const compact = window.innerWidth <= 695;
      const result = main.querySelector("#latest-result");
      const stations = [route,drafts,result].filter(node => node && !node.hidden).map(rect);
      for (let i=1;i<stations.length;i++) {
        const prev = stations[i-1], next = stations[i], gap = next.y-prev.bottom;
        if (gap < 7) continue;
        const x = prev.right-40, bend = Math.min(6,gap*.35);
        wire([[x,prev.bottom],[x,prev.bottom+3],[x-bend,prev.bottom+3+bend],[x-bend,next.y]], "etch");
      }
      if (compact) {
        const x = top.right - 7, y = face.y + face.h * .65;
        wire([[face.right-3,y],[x-3,y],[x,y+3],[x,panel.y-12],
          [x-9,panel.y-3],[x-9,panel.y]], "lead");
      } else {
        // The chip artwork is 3:2. Route from its drawn package leads and lower pads.
        const pin = (x,y) => [face.x + face.w*x/650,face.y + face.h*y/433];
        const [padX,padY] = pin(100,372);
        const laneY = Math.max(padY+4, top.bottom-14);
        const bendX = padX - (laneY-padY);
        const endX = Math.min(bendX-20,panel.right-34);
        const outlet = [pin(216,274),pin(200,274),[padX,padY],[bendX,laneY],
          [endX+12,laneY],[endX,laneY+12],[endX,panel.y]];
        wire(outlet, "lead", 620);
        wire(outlet.slice(2,-1).map(([x,y])=>[x-5,y-4]), "echo");
        if (split) {
          const dest = rect(drafts).right-54;
          const elbow = top.right-7, lane = top.bottom+(panel.y-top.bottom)*.46;
          const [rx,ry] = pin(570,372);
          wire([pin(433,273),pin(450,273),pin(549,372),[rx,ry],[elbow-7,ry],
            [elbow,ry+7],[elbow,lane-6],[elbow-6,lane],[dest+6,lane],
            [dest,lane+6],[dest,panel.y]],"return",690);
        }
        const actions = main.querySelector("#example-source");
        if (actions) {
          const button = rect(actions), picker = rect(main.querySelector("#upload-area"));
          if (Math.abs(picker.y-button.y) < 2 && button.x > picker.right) {
            const y = picker.y+picker.h*.5;
            wire([[picker.right,y],[button.x,y]],"echo");
          }
          const [x,y] = pin(19,157), end = button.right+1;
          const endY = Math.min(top.bottom-22,button.y+button.h*.5);
          if (x-end > 140 && endY-y > 22) {
            const elbow = x-Math.min(58,(x-end)*.2);
            const turn = Math.min(endY-y-8,(x-end)*.48);
            wire([[end,endY],[elbow-turn-8,endY],[elbow-turn,endY-8],
              [elbow-turn,y+turn],[elbow,y],[x,y],pin(45,157),pin(61,174),
              pin(102,174),pin(115,187),pin(143,187)], "input");
          }
        }
      }
    } else if (next && lower.y-top.bottom >= 7) {
      // A second feed bridges the page header and the station immediately below it.
      const gap = lower.y-top.bottom, cut = Math.min(8,gap*.4);
      const art = header.querySelector("img");
      const x = top.right-Math.min(68,top.w*.12);
      if (art?.getClientRects().length) {
        // Both companion prints are 3:1 and centered with object-fit:contain.
        const box = rect(art), width = Math.min(box.w,box.h*3), height = width/3;
        const archive = header.classList.contains("archive-header");
        const padX = box.x+(box.w-width)/2+width*(archive ? .917 : .933);
        const padY = box.y+(box.h-height)/2+height*(archive ? .68 : .47);
        const side = top.right-9;
        const endOfHeading = rect(header.querySelector(".return-project:not([hidden])") || header.querySelector("h1")).right;
        const input = box.x+(box.w-width)/2+width*(archive ? .07 : .065);
        const leadStart = Math.min(endOfHeading+16,input-80);
        if (input-endOfHeading > 72) {
          for (let lane=0;lane<3;lane++) {
            const start = Math.max(endOfHeading+12,leadStart);
            const dy = 12+lane*3, y = padY+lane*2;
            wire([[start,y+dy],[input-32-dy,y+dy],[input-32,y],[input,y]],lane===1 ? "input" : "filament");
          }
        }
        wire([[padX,padY],[side-6,padY],[side,padY+6],[side,top.bottom-2],
          [side-cut,top.bottom-2+cut],[x+cut,top.bottom-2+cut],[x,top.bottom-2+2*cut],[x,lower.y]], "lead",110);
      } else {
        wire([[x,top.bottom],[x,top.bottom+2],[x-cut,top.bottom+2+cut],[x-cut,lower.y]], "lead",110);
      }
    }
    for (const card of main.querySelectorAll(".step-workbench")) {
      const chip = card.querySelector(".processor-face");
      const reader = card.parentElement.querySelector(".working-area");
      if (!chip || !reader || !chip.getClientRects().length) continue;
      const usage = card.parentElement.querySelector(".run-usage:not([hidden])");
      const face = rect(chip), work = rect(card), pane = rect(usage || reader);
      const x = work.right-5, y = face.y+face.h*.42;
      if (face.w < 45 || pane.y < work.bottom) continue;
      const heading = card.querySelector(".decision-scroll h2");
      if (heading && heading.getClientRects().length) {
        const title = rect(heading), pin = face.x + face.w * .065;
        const source = title.right + 10, level = title.y + title.h * .57;
        const span = pin - source;
        if (span > 22) {
          const bend = Math.min(20, span / 4, Math.abs(y-level));
          const elbow = pin - bend - 12;
          wire([[source,level],[elbow,level],[elbow+bend,level+Math.sign(y-level)*bend],
            [elbow+bend,y],[pin,y]],"title-trace",120);
          wire([[source+10,level+4],[elbow-2,level+4],[elbow+bend-2,level+Math.sign(y-level)*bend+4]],
            "filament");
        }
      }
      if (face.w < 80) continue;
      const start = Math.min(face.x+face.w*.935,x-8), dest = pane.right-27;
      // End the lower traces at the first surface below the chip, clear of its text.
      const pinX=face.x+face.w*.16, pinY=face.y+face.h*.7;
      const bend=Math.min(22,Math.max(4,work.bottom-pinY-6));
      for (let i=0;i<3;i++) {
        const xx=pinX-i*4, yy=pinY+i*2, end=xx-bend-24;
        wire([[xx,yy],[xx-bend,yy+bend],[end,yy+bend],[end-5,yy+bend+5],[end-5,pane.y]],i===1 ? "lead":"filament",180);
      }
      wire([[start,y],[x-4,y],[x,y+4],[x,work.bottom],[dest+5,work.bottom],
        [dest,work.bottom+5],[dest,pane.y]], "return", 100);
    }
    // The private runner repository is fed by the selected GitHub connection.
    const github = main.querySelector("#github-connection");
    const repository = main.querySelector("#repository-settings");
    if (github && repository) {
      const account = rect(github), runner = rect(repository);
      const channel = runner.x - account.right;
      if (Math.abs(account.x-runner.x) < 2 && runner.y > account.bottom) {
        for (let i=0;i<3;i++) {
          const x = account.right - 38 - i*6;
          wire([[x,account.bottom],[x,account.bottom+3],[x-5,account.bottom+8],[x-5,runner.y]],i===1 ? "lead" : "filament",260);
        }
      } else if (channel >= 8 && Math.abs(account.y-runner.y) < 2) {
        const y=account.y+30;
        wire([[account.right,y],[runner.x,y]],"lead",260);
      }
    }
    // Carry a pair of copper traces down the margins and around the last panel.
    // Ports on a two-column layout approach from the outside, away from reading areas.
    const nodes = [...main.querySelectorAll(stationSelector)].filter(node => node.getClientRects().length);
    stations = new Map(nodes.map((node,index) => [node,index]));
    const boxes = nodes.map(rect);
    if (boxes.length) {
      const right = Math.min(origin.width-4,top.right + Math.max(6,(origin.width-top.right)*.60));
      const contents = [...main.children].filter(node => node !== svg && node.getClientRects().length);
      const last = Math.max(...boxes.map(box => box.bottom), ...contents.map(node => rect(node).bottom));
      const base = Math.max(last+4, Math.min(origin.height-5,last+14));
      const start = Math.min(tapY,base-14);
      const notch = Math.min(10,(right-left)/24);
      wire([[left,start],[left,base-notch],[left+notch,base],[right-notch,base],
        [right,base-notch],[right,start+8],[right-5,start+3],[top.right,start+3]], "backplane");
      const dx = Math.min(4,left-1);
      wire([[left-dx,start+27],[left-dx,base-notch],[left+notch-dx,base+2],
        [left+(right-left)*.24,base+2]],"filament");
      wire([[right+dx,start+23],[right+dx,base-notch],[right-notch+dx,base+2],
        [right-(right-left)*.16,base+2]],"filament");
      // Terminate the lower bus at the foot of the last framed instrument.
      for (const node of main.querySelectorAll("#latest-result, .working-area, .connection-row:last-child")) {
        if (!node.getClientRects().length) continue;
        const foot = rect(node), gap = base-foot.bottom;
        if (gap < 4 || gap > 32) continue;
        for (const inset of [19,28]) {
          const x = foot.right-inset, cut = Math.min(gap*.52,7);
          wire([[x-cut,base],[x,base-cut],[x,foot.bottom]],"return",440);
        }
      }
      for (const [index,node] of nodes.entries()) {
        const box = boxes[index];
        const panel = node.closest("#recent-work");
        const edge = panel ? rect(panel) : box;
        const useRight = Math.abs(edge.x-top.x) > Math.abs(edge.right-top.right)+4;
        const outside = useRight ? right : left;
        const inside = useRight ? edge.right : edge.x;
        const sign = useRight ? -1 : 1;
        const reach = (inside-outside)*sign;
        if (reach < 3) continue;
        const endY = box.y + Math.min(23,box.h*.45);
        const turn = Math.min(7,reach*.4);
        const startY = Math.max(top.y,endY-Math.min(45,box.h*.64));
        wire([[outside,startY],[outside,endY-turn],[outside+sign*turn,endY],
          [inside,endY]],"port",0,index);
      }
    }
    paint(routes, !route || chip);
  }

  function paint(routes, allowIntro) {
    const geometry = JSON.stringify(routes);
    if (geometry === signature) return;
    signature = geometry;
    cancel();
    const drawing = document.createDocumentFragment();
    for (const {points,kind,delay,port} of routes) {
      const d = pathThrough(points);
      const track = svgNode("g", {});
      track.append(svgNode("path", {d,class:kind ? "board-line " + kind : "board-line"}));
      if (!["etch","echo","backplane","filament"].includes(kind)) {
        if (port !== undefined) track.dataset.port = port;
        track.dataset.signal = kind;
        track.dataset.delay = delay;
        const [x,y] = points.at(-1);
        track.append(svgNode("circle",{cx:x,cy:y,r:2.8,class:"board-contact"}),
          svgNode("path",{d,class:"board-signal",pathLength:100}));
      }
      drawing.append(track);
    }
    svg.style.height = Math.ceil(Math.max(0,...routes.flatMap(r=>r.points.map(p=>p[1]))) + 4) + "px";
    svg.replaceChildren(drawing);
    // Wait for measured fonts and the draft list to settle before the arrival signal.
    if (!introPlayed && allowIntro && !reduced.matches) {
      clearTimeout(introTimer);
      introTimer = setTimeout(pulse,220);
    }
  }

  const schedule = () => {if (!pending) pending = requestAnimationFrame(draw);};
  const observer = new ResizeObserver(schedule);
  for (const node of [main,header,route,drafts,...main.querySelectorAll(".step-workbench,.branch-shell")]) if (node) observer.observe(node);
  for (const node of main.querySelectorAll(".intake-grid, #library-content, .connections-layout, #repository-settings, #connection-settings, .workspace-columns, #journey-layout")) {
    observer.observe(node);
  }
  const layout = main.querySelector("#journey-layout");
  if (layout) {
    new MutationObserver(schedule).observe(layout, {attributes:true, attributeFilter:["class","data-active-run","data-reader-layout"]});
    layout.addEventListener("scroll", event => {
      if (layout.hasAttribute("data-reader-layout") && event.target.matches?.(".step-workbench,.branch-shell,.decision-scroll")) schedule();
    }, true);
  }
  document.fonts?.ready.then(schedule);
  main.addEventListener("workbench-heading",schedule);
  main.addEventListener("toggle",schedule,true);
  main.addEventListener("load",schedule,true);
  function markPort(control) {
    const index = stations.get(control?.closest(stationSelector));
    const track = index === undefined ? null : svg.querySelector('[data-port="'+index+'"]');
    if (track !== hotTrack) {
      hotTrack?.classList.remove("is-hot");
      hotTrack = track;
      if (track) {track.classList.add("is-hot"); pulse(track);}
    }
    return Boolean(track);
  }
  function controlFeedback(event) {
    const link = event.target.closest("a[href]");
    if (markPort(link)) return;
    const control = event.target.closest("#upload-area, #example-source, .route-controls select, .library-nav a, .platform-route-display, .connection-title");
    if (control && !control.contains(event.relatedTarget)) pulse();
  }
  main.addEventListener("pointerover",controlFeedback);
  main.addEventListener("focusin",controlFeedback);
  main.addEventListener("pointerout",event => {
    if (event.target.closest("a[href]")) markPort(event.relatedTarget?.closest?.("a[href]") || main.querySelector("a:focus-visible"));
  });
  main.addEventListener("focusout",event => {
    if (event.target.closest("a[href]")) markPort(event.relatedTarget?.closest?.("a[href]"));
  });
  route?.addEventListener("change",pulse);
  window.addEventListener("hashchange",schedule);
  reduced.addEventListener("change",cancel);
  document.addEventListener("visibilitychange",() => {if (document.hidden) cancel();});
  schedule();
}
