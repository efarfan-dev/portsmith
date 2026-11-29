/* Reads observed case outputs shown by Workbench comparisons and reports. */
// Read observations from the selected receipt. A case inventory alone supplies no output.
export function observedCases(run) {
  const values=new Map();
  for(const step of run?.stages || []){
    if(step.phase!=="check")continue;
    if(!step.ctest_junit){
      values.set(step.name,{text:step.stdout?.trim() || step.stderr?.trim() || "",input:step.argv?.slice(1).join(" ") || ""});
      continue;
    }
    const xml=new DOMParser().parseFromString(step.ctest_junit,"application/xml");
    for(const c of xml.querySelectorAll("testcase")){
      const raw=c.querySelector("system-out")?.textContent || c.querySelector("failure")?.textContent || "";
      const line=raw.match(/Packet\s+(\w+)\s+(?:produced\s+(temperature_c=-?\d+)|expected[\s\S]*?Got\s+'(temperature_c=-?\d+))/i);
      values.set(c.getAttribute("name"),{input:line?.[1]||"",text:line?.[2]||line?.[3]||raw.trim().slice(0,800)});
    }
  }
  return values;
}

export function outputField(text) {
  return text?.match(/^([\w.-]+)=([^\n=]{1,32})$/);
}

export function commonField(rows,side) {
  const keys = new Set();
  for (const row of rows) {
    const text = row[side+"Output"];
    if (!text) continue;
    const pair = outputField(text);
    if (!pair) return null;
    keys.add(pair[1]);
  }
  return keys.size === 1 ? [...keys][0] : null;
}
