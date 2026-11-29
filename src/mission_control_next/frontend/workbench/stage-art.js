/* Draws and updates the stage diagrams on Workbench. */
// The edit marks are HTML because they describe the source. Route their physical
// contacts to the die in the same coordinate system as the evidence connector.
const svgNS = "http://www.w3.org/2000/svg";

export function mountStageInputs(group) {
  const tracks = [];
  const packet = document.createElementNS(svgNS, "path");
  packet.setAttribute("class", "stage-packet");
  packet.setAttribute("pathLength", "100");
  group.append(packet);

  function track(index) {
    if (!tracks[index]) {
      const line = document.createElementNS(svgNS, "path");
      const pad = document.createElementNS(svgNS, "circle");
      line.setAttribute("class", "edit-trace");
      pad.setAttribute("class", "edit-pad");
      pad.setAttribute("r", "2");
      group.insertBefore(line, packet);
      group.insertBefore(pad, packet);
      tracks.push({line, pad});
    }
    return tracks[index];
  }

  function draw(sources, pins, bounds) {
    let selected = "";
    sources.forEach(({x, y, selected: active, bottom}, i) => {
      const {line, pad} = track(i);
      const bank = sources.length === 1 ? 1 : sources.length - 1 - i;
      const [endX, endY] = pins[bank];
      // Fan out below the readout. Rightmost sources take the upper tracks.
      const level = y + (bottom ? 5 + 3.5 * bank : 0);
      const space = endX - x;
      const elbow = Math.min(6, Math.max(0, space / 12));
      const bus = Math.min(endX, Math.max(x + elbow, bounds + space * .10));
      const sweep = Math.max(0, endX - bus);
      const d = space <= 1 ? "" :
        `M${x} ${y} Q${x} ${level} ${x+elbow} ${level} H${bus} ` +
        `C${bus+sweep*.45} ${level} ${bus+sweep*.48} ${endY} ${bus+sweep*.85} ${endY} H${endX}`;
      line.setAttribute("d", d);
      line.toggleAttribute("data-current", active);
      pad.toggleAttribute("data-current", active);
      pad.setAttribute("cx", x);
      pad.setAttribute("cy", y);
      pad.style.display = d ? "" : "none";
      if (active) selected = d;
    });
    while (tracks.length > sources.length) {
      const {line, pad} = tracks.pop();
      line.remove();
      pad.remove();
    }
    packet.setAttribute("d", selected);
    return selected;
  }
  return {draw, packet};
}
