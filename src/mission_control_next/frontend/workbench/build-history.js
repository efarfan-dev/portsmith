/* Lets Workbench readers switch between saved build attempts. */
import { button, el } from "../shared/ui.js";
import { createBuildBoard, recordedReadings } from "./build-board.js";
import { createWorkflowReadout } from "./workflow-readout.js";

// Replay command order from a collected build log. The fixed interval is for
// reading each command and does not represent the original compile duration.
export function buildHistory({record,value,environment,step,stages,slot,split,chip,back,box}) {
  const build = record?.document.stages?.find(stage=>stage.name==="build");
  const frames = recordedReadings(value.plan,build);
  if (frames.length < 2) return null;
  const workflow = createWorkflowReadout(slot);
  const position = stages.findIndex(stage=>stage.label===step);
  workflow.update({state:{stage:"history"}},stages.map((stage,i)=>({...stage,current:i===position,
    status:i<=position ? "Completed" : "Waiting"})));
  workflow.display.querySelector(".workflow-position").textContent += " · Recorded";
  workflow.display.setAttribute("data-recorded","");
  const panel = createBuildBoard();
  panel.board.toggleAttribute("data-split",split);
  panel.mount(chip,null,environment,value);
  const controls = el("div",null,"recorded-build-controls");
  let index=frames.length-1, timer=0;
  function showFrame() {
    const frame = frames[index];
    workflow.setPhase(frame.phase,true);
    workflow.display.querySelector(".workflow-detail").title = frame.phase + " · recorded build";
    panel.paint(frame,environment);
    box.dispatchEvent(new Event("workbench-heading",{bubbles:true}));
  }
  function pause() {
    clearInterval(timer);
    timer=0;
    panel.board.removeAttribute("data-playing");
    replay.textContent = index === frames.length-1 ? "Replay build" : "Resume replay";
  }
  const replay = button("Replay build",()=>{
    if (timer) {pause();return;}
    if (index===frames.length-1) index=0;
    showFrame();
    replay.textContent="Pause replay";
    panel.board.setAttribute("data-playing","");
    timer=setInterval(()=>{
      if (!box.isConnected) {pause();return;}
      if (document.hidden) return;
      index++;
      showFrame();
      if (index===frames.length-1) pause();
    },1800);
  },"secondary");
  controls.append(replay,back);
  const details = el("details",null,"recorded-build-details");
  details.append(el("summary",step+" details"));
  const heading = box.querySelector("h2");
  heading.classList.add("build-description");
  details.append(...Array.from(box.children).filter(node=>node!==heading));
  controls.append(details);
  box.replaceChildren(heading,workflow.display,panel.board,controls);
  showFrame();
  return {stop:pause,setSplit(enabled){panel.board.toggleAttribute("data-split",enabled);showFrame();}};
}
