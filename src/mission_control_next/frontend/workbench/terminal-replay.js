/* Opens a replay of saved terminal evidence in Workbench. */
import { el, button } from "../shared/ui.js";
import { evidenceDialog } from "./evidence-dialog.js";

export function openTerminalReplay(opener) {
  const {dialog, body} = evidenceDialog("Terminal pulse replay", opener, "terminal-replay", "terminal", "Thermal Drift · Recorded run");
  const board = el("div", null, "replay-board");
  board.setAttribute("role", "img");
  board.setAttribute("aria-label", "A mint pulse reaches the primary terminal, then an amber pulse reaches the comparison terminal. A failed check sends two rose dashes. Each terminal icon glows when its pulse arrives.");
  const images = ["primary", "comparison"].map(lane => {
    const panel = el("div", null, "replay-lane");
    panel.dataset.lane = lane;
    const image = el("img");
    image.alt = "";
    panel.append(image);
    board.append(panel);
    return image;
  });

  const footer = el("div", null, "replay-footer");
  const legend = el("ul", null, "replay-legend");
  for (const [tone, label] of [["primary","Primary output"], ["comparison","Comparison output"], ["error","Error"]]) {
    const item = el("li", label);
    item.dataset.tone = tone;
    legend.append(item);
  }
  const controls = el("div", null, "replay-controls");
  const stop = button("Stop", () => { setPlaying(false); play.focus(); }, "quiet");
  const play = button("Replay from start", () => setPlaying(true), "secondary");
  controls.append(stop, play);
  footer.append(legend, controls);
  body.append(board, footer);

  function setPlaying(playing) {
    const file = playing ? "thermal-terminal-pulses" : "thermal-terminal-still";
    for (const image of images) image.src = "/images/" + file + ".webp";
    stop.hidden = !playing;
    play.textContent = playing ? "Replay from start" : "Play replay";
  }
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  setPlaying(!motion.matches);
  const preferenceChanged = () => { if (motion.matches) setPlaying(false); };
  motion.addEventListener("change", preferenceChanged);
  dialog.addEventListener("close", () => motion.removeEventListener("change", preferenceChanged), {once:true});
}
