/* Fits and animates the Workbench decisions rail. */
import { el } from "../shared/ui.js";
import { icon } from "../shared/icons.js";

export function createJourneyRail(journeyContext) {
  function fitActions() {
    const narrow = journeyContext.identity.clientWidth < 1050;
    journeyContext.actions.hidden = !journeyContext.actions.childElementCount;
    journeyContext.options.hidden = !narrow || journeyContext.actions.hidden;
    if (narrow) journeyContext.actions.setAttribute("popover", "auto");
    else journeyContext.actions.removeAttribute("popover");
  }
  const reduceRailMotion = matchMedia("(prefers-reduced-motion: reduce)");
  let railKey = "", railAnimations = [], pendingRail = null;
  function cancelRailMotion() {
    for (const effect of railAnimations) effect.cancel();
    railAnimations = [];
  }
  function animateRail(enter) {
    const strip = journeyContext.actions.querySelector(".choice-strip");
    const surface = journeyContext.actions.getClientRects().length ? strip : journeyContext.options;
    if (!surface?.getClientRects().length || reduceRailMotion.matches || !surface.animate) return null;
    const duration = enter ? 850 : 675;
    const ease = "cubic-bezier(.16,1,.3,1)";
    const warm = {opacity:1,transform:"translateY(0)"};
    const cold = {opacity:0,transform:enter ? "translateY(8px)" : "translateY(-7px)"};
    const main = surface.animate(enter ? [cold,warm] : [warm,cold],{duration,easing:ease,fill:"both"});
    railAnimations.push(main);
    if (surface === strip) {
      const buttons = [...strip.querySelectorAll("button,a")].filter(node=>node.getClientRects().length);
      buttons.forEach((node,index)=>{
        const fraction = (enter ? index : buttons.length-1-index)/Math.max(1,buttons.length-1);
        railAnimations.push(node.animate(enter ? [cold,warm] : [warm,cold],
          {duration:duration*.48, delay:duration*.39*fraction, easing:ease,fill:"both"}));
      });
    }
    return main;
  }
  function installRail() {
    if (!pendingRail) return;
    const {nodes,key,caption,context} = pendingRail;
    pendingRail = null;
    const arriving = key !== railKey && Boolean(key);
    railKey = key;
    cancelRailMotion();
    journeyContext.actions.inert = journeyContext.options.inert = false;
    journeyContext.actions.replaceChildren();
    if (nodes.length) {
      const strip = el("div",null,"choice-strip");
      if (context) {
        const label = el("small",null,"choice-context");
        label.append(icon(key==="changes" ? "file" : "appWindow"),el("span",context));
        journeyContext.actions.append(label);
      }
      strip.append(el("span",caption,"proposal-label"),...nodes);
      journeyContext.actions.append(strip);
    }
    fitActions();
    const main = arriving && animateRail(true);
    if (main) main.onfinish = cancelRailMotion;
  }
  function showControls(nodes) {
    const key = nodes.length ? journeyContext.value.state.stage : "";
    const review = key==="changes";
    const captions = {baseline:"Baseline",tests:"Target checks",complete:"Run results",paused:"Paused run",attention:"Needs attention"};
    const caption = review ? (journeyContext.value.proposal.response.decision==="needs_information" ? "Clarification needed" : "Proposed change") : captions[key] || "Run actions";
    const context = review ? (journeyContext.value.proposal.hunks?.[journeyContext.hunkIndex]?.path || "") :
      key==="baseline" ? journeyContext.envName(journeyContext.value.plan.original) : key==="tests" ? journeyContext.envName(journeyContext.value.root.document.target) : "";
    const leaving = Boolean(pendingRail);
    pendingRail = {nodes,key,caption,context};
    if (leaving && !reduceRailMotion.matches && key!==railKey) return;
    cancelRailMotion();
    if (railKey && key!==railKey) {
      const exit = animateRail(false);
      if (exit) {
        journeyContext.actions.inert = journeyContext.options.inert = true;
        exit.onfinish = installRail;
        return;
      }
    }
    installRail();
  }
  reduceRailMotion.addEventListener("change", settleRail);
  function settleRail() {
    if (reduceRailMotion.matches) {cancelRailMotion();installRail();}
  }

  journeyContext.actions.addEventListener("beforetoggle", event => {
    if (event.newState === "open") {
      const rect = journeyContext.options.getBoundingClientRect();
      journeyContext.actions.style.left = Math.max(8, Math.min(rect.right - 260, innerWidth - 268)) + "px";
      journeyContext.actions.style.top = Math.max(8, Math.min(rect.bottom + 6, innerHeight - 235)) + "px";
    }
    journeyContext.options.setAttribute("aria-expanded", String(event.newState === "open"));
  });
  journeyContext.actions.addEventListener("toggle", event => {
    if (event.newState === "open" && !pendingRail) {
      cancelRailMotion();
      const main = animateRail(true);
      if (main) main.onfinish = cancelRailMotion;
    }
  });
  journeyContext.actions.addEventListener("click", event => {
    if (journeyContext.actions.matches(":popover-open") && event.target.closest("button,a")) journeyContext.actions.hidePopover();
  });
  const actionSize = new ResizeObserver(fitActions);
  actionSize.observe(journeyContext.identity);
  return {
    actionSize,
    cancelRailMotion,
    fitActions,
    get pendingRail() { return pendingRail; },
    set pendingRail(value) { pendingRail = value; },
    reduceRailMotion,
    settleRail,
    showControls,
  };
}
