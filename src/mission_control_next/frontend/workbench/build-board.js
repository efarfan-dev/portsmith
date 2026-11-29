/* Shows build stages and recorded runner measurements in Workbench. */
import { el } from "../shared/ui.js";
import { reviewEdit } from "./patch-readout.js";
import { objectStack } from "./board-art.js";
import { icon } from "../shared/icons.js";
import { targetRuns } from "./workbench-view.js";

const fileName = path => path.split(/[\\/]/).at(-1);

// A plan describes possible inputs. Only the matching execution can report a built object.
function declaredTarget(plan) {
  const build = plan.inspection?.build;
  const candidates = (build?.targets || []).filter(t => t.kind === "add_executable" || t.kind === "add_library");
  const rootFile = [plan.build_root, "CMakeLists.txt"].filter(p => p && p !== ".").join("/");
  const roots = candidates.filter(t => t.path === rootFile);
  const targets = roots.length ? roots : candidates;
  const command = (plan.commands || []).find(c => c.name === "build");
  const argv = command?.argv || [];
  const flag = argv.indexOf("--target");
  const target = (flag >= 0 && targets.find(t => t.name === argv[flag + 1])) || (targets.length === 1 && targets[0]);
  if (target) {
    const files = new Set((target.arguments || []).filter(path => !path.includes("$") && /\.(c|cpp|cc|cxx)$/i.test(path)));
    return {name:target.name, caption:target.kind === "add_library" ? "Target library" : "Target executable", sources:[...files]};
  }
  const out = argv.indexOf("-o");
  if (out >= 0 && argv[out + 1]) return {name:fileName(argv[out + 1]), caption:"Build output"};
  if (targets.length) return {name:targets.length + " targets", caption:"Build plan"};
  return {name:build?.systems?.join(" + ") || "Project source", caption:"Build input"};
}

export function runnerPhase(run) {
  if (!run || run.status === "requested") return "Requested";
  if (run.status === "queued") return "Queued";
  if (run.status === "completed") return "Collecting";
  if (run.status !== "in_progress") return "Waiting";
  const steps = run.workflow_steps || [];
  if (steps.length && steps.every(s => s.completed_at || s.conclusion)) return "Finishing";
  const step = steps.findLast(s => s.started_at && !s.completed_at && !s.conclusion)?.name || "";
  if (/^post |^complete job/i.test(step)) return "Finishing";
  if (/checkout|set up job|download-artifact/i.test(step)) return "Preparing";
  if (/linking/i.test(step)) return "Linking";
  if (/compil|building (?:C|CXX) object/i.test(step)) return "Compiling";
  if (/upload-artifact/i.test(step)) return "Uploading";
  if (/ctest|run tests/i.test(step)) return "Testing";
  return "Executing";
}

// Keep object and link events scoped to this target. CMake commonly builds test
// helpers in the same command, so a successful build alone cannot imply a count.
function buildEvents(stage, target) {
  if (!stage || stage.reason || stage.exit_code !== 0) return [];
  const events = [], objects = new Set();
  const sources = target.sources || [];
  for (const line of (stage.stdout || "").split(/\r?\n/)) {
    const makeObject = line.match(/Building (?:C|CXX) object (.+?\.(?:o|obj))\s*$/i)?.[1];
    const out = line.match(/(?:^|\s)(?:-o\s+|[/-]Fo\s*|\/out:)(?:"([^"]+)"|([^\s"&]+))/i);
    const output = (makeObject || out?.[1] || out?.[2] || "").replaceAll("\\","/");
    const isObject = makeObject || (/\.(o|obj)$/i.test(output) && /(?:^|\s)[/-]c\s/i.test(line));
    if (isObject && !objects.has(output)) {
      const sourcePath = output.replace(/\.(o|obj)$/i,"");
      const owner = output.match(/(?:^|\/)CMakeFiles\/([^/]+)\.dir\//)?.[1];
      const declared = sources.find(path => sourcePath === path || sourcePath.endsWith("/" + path));
      if (owner ? owner !== target.name : !declared) continue;
      events.push({phase:"Compiling",source:fileName(declared || sourcePath),path:declared || sourcePath,done:objects.size,
        last:events.at(-1)?.object,object:fileName(output)});
      objects.add(output);
    }
    const linked = line.match(/Linking (?:C|CXX) (?:executable|(?:static|shared) library) (.+?)\s*$/i)?.[1] || output;
    if (linked && fileName(linked).replace(/\.exe$/i,"") === target.name.replace(/\.exe$/i,"") && !isObject) {
      events.push({phase:"Linking",done:objects.size,last:events.at(-1)?.object});
      break;
    }
  }
  return events;
}

function countText(n,total) {
  return total ? n + "/" + total + " objects built" : n + (n === 1 ? " object recorded" : " objects recorded");
}

export function recordedReadings(plan, stage) {
  const target = declaredTarget(plan);
  const events = buildEvents(stage,target);
  if (!events.length) return [];
  const count = events.filter(e => e.object).length;
  const frames = events.map(event => ({...target,...event,input:event.source || "Link inputs",
    total:count, detail:countText(event.done,count)}));
  const last = frames.at(-1);
  frames.push({...target,phase:"Built",input:last.object || last.last || "Link output",last:last.object || last.last,
    total:count,done:count,detail:countText(count,count),caption:last.phase === "Linking" && target.caption === "Target executable" ? "Executable ready" : "Build passed"});
  return frames;
}

function compileFile(step) {
  if (!step || !/compil|building (?:C|CXX) object/i.test(step.name)) return "";
  const path = step.name.match(/(?:^|[\s/\\"])([^\s/\\"]+\.(?:cpp|cc|cxx|c))(?=\.(?:obj|o)\b|[\s"]|$)/i);
  return path?.[1] || "";
}

export function buildReading(value) {
  const {state,plan} = value, target = declaredTarget(plan);
  const sources = target.sources || [], run = state.run;
  const record = run?.id ? value.executions.findLast(r => String(r.document.run?.id) === String(run.id)) :
    (value.completed || state.stage === "packaging") ? targetRuns(value.executions,value.candidate_revision).at(-1) : null;
  const stage = record?.document.stages?.find(s => s.name === "build");
  const built = recordedReadings(plan,stage).at(-1);
  if (built) return built;
  const steps = run?.workflow_steps || [];
  const active = steps.findLast(s => s.started_at && !s.completed_at && !s.conclusion);
  const source = compileFile(active), phase = runnerPhase(run);
  const reported = new Set(steps.filter(s => s.conclusion === "success").map(compileFile).filter(Boolean));
  const files = new Set(sources.map(fileName));
  const matched = [...reported].filter(file => files.has(file));
  const measured = matched.length > 0 || (files.has(source) && sources.length === 1);
  const planned = sources[0];
  const detail = measured ? countText(matched.length,sources.length) : source ? "Compiler input" :
    phase === "Linking" ? "Linker active" : planned ? sources.length + (sources.length === 1 ? " planned input" : " planned inputs") : "Build plan";
  return {...target,phase,source,path:source ? sources.find(s=>fileName(s)===source) || source : planned,
    input:source || (phase === "Linking" ? "Link inputs" : planned ? fileName(planned) : "Build inputs"),
    detail,total:sources.length,done:measured ? matched.length : null,
    caption:stage ? stage.exit_code === 0 && !stage.reason ? "Build passed" : "Build incomplete" : target.caption};
}

export function createBuildBoard() {
  const board = el("div",null,"build-board");
  const source = el("div",null,"board-input"), sourceText = el("div");
  const input = el("strong"), detail = el("small");
  const stack = el("span",null,"board-stack");
  stack.setAttribute("aria-hidden","true");
  const delta = el("span",null,"board-edit-delta");
  delta.setAttribute("role","img");
  const add = el("span"), remove = el("span");
  delta.append(add,remove);
  delta.hidden = true;
  const captionRow = el("div",null,"board-input-caption");
  captionRow.append(detail,delta);
  sourceText.append(input,captionRow);
  source.append(stack,sourceText);
  const artifact = el("div",null,"board-artifact"), label = el("div");
  const name = el("strong"), kind = el("small");
  label.append(name,kind);
  const windowMark = icon("appWindow"), fileMark = icon("file");
  artifact.append(windowMark,label);
  const die = el("div",null,"board-die");
  die.setAttribute("role","img");
  board.append(source,artifact,die);
  let snapshot, selectedIndex, reading, stackKey;
  function readStage(value, index) {
    const stage = value.state.stage;
    if (stage === "changes" && value.proposal?.response.decision === "patch" && value.proposal.hunks?.length) {
      const edit = reviewEdit(value.proposal.hunks, index);
      return {...declaredTarget(value.plan), edit, source:fileName(edit.path), path:edit.path,
        input:fileName(edit.path), detail:edit.position + (edit.scope ? " · " + edit.scope : "")};
    }
    if (["baseline", "baseline_running", "testing"].includes(stage) || value.completed || stage === "packaging") {
      return buildReading(value);
    }
    const glyphs = {analyzing:"search", inspecting_candidate:"search", proposing:"settings", changes:"diff",
      tests:"sensor", attention:"receipt", paused:"history", canceled:"close"};
    return {...declaredTarget(value.plan), glyph:glyphs[stage] || "file"};
  }
  function paint(data,environment) {
    const split = board.hasAttribute("data-split"), splitFile = split && (data.source || data.path && data.phase !== "Built");
    const heading = sourceText.firstElementChild;
    const score = heading.classList.contains("result-reading");
    const caption = score && data.done > 0 ? data.caption + " · " + data.detail : data.caption;
    const mark = splitFile ? fileMark : windowMark;
    if (artifact.firstElementChild !== mark) artifact.firstElementChild.replaceWith(mark);
    const artifactName = splitFile ? data.source || data.input : data.name;
    if (name.title !== artifactName || name.hasAttribute("data-source") !== Boolean(splitFile)) {
      name.toggleAttribute("data-source",Boolean(splitFile));
      const suffix = splitFile && artifactName.match(/\.[^.]+$/)?.[0];
      if (suffix) name.replaceChildren(artifactName.slice(0,-suffix.length),el("span",suffix,"board-suffix"));
      else name.textContent = artifactName;
      name.title = artifactName;
    }
    const folder = data.path?.includes("/") ? data.path.slice(0,data.path.lastIndexOf("/")) : "";
    const counted = data.done != null && data.total > 0;
    let artifactCaption = splitFile ? folder || (data.source ? "Compiler input" : "Planned source") : caption;
    let inputLabel = split ? data.last || (counted ? data.done + "/" + data.total : data.total || "Build plan") : data.input;
    let inputDetail = split && !data.last && data.total ? (counted ? "objects built" : data.total === 1 ? "planned input" : "planned inputs") : data.detail;
    let filled = 0;
    if (data.total && data.done > 0) {
      filled = data.done >= data.total ? 4 : Math.max(1,Math.round(3*data.done/data.total));
    }
    const edit = data.edit;
    if (edit) {
      artifactCaption = split ? folder || "Changed file" : data.caption;
      inputLabel = split ? edit.position : data.input;
      inputDetail = split ? edit.scope : data.detail;
      add.textContent = "+" + edit.added;
      remove.textContent = "−" + edit.removed;
      delta.setAttribute("aria-label",edit.added + " lines added, " + edit.removed + " removed");
    }
    delta.hidden = !edit;
    for (const [node,label] of [[kind,artifactCaption],[input,inputLabel],[detail,inputDetail]]) {
      const text = String(label ?? "");
      if (node.textContent !== text) {node.textContent = text; node.title = text;}
    }
    const key = data.glyph || (edit ? "edit/" + edit.selected + "/" + edit.layers : "built/" + filled);
    if (stackKey !== key) {
      stack.replaceChildren(data.glyph ? icon(data.glyph) : objectStack(filled,edit?.selected,edit?.layers));
      stackKey = key;
    }
    board.toggleAttribute("data-review",Boolean(edit));
    board.toggleAttribute("data-summary",Boolean(data.glyph));
    board.toggleAttribute("data-built",data.phase === "Built");
    die.title = environment;
    die.setAttribute("aria-label",environment + " processor");
  }
  function update(value,environment,index = 0) {
    if (value !== snapshot || selectedIndex !== index) {
      reading = readStage(value,index);
      snapshot = value;
      selectedIndex = index;
    }
    paint(reading,environment);
  }
  function mount(chip,heading,environment,value,index = 0) {
    sourceText.replaceChildren(heading || input,captionRow);
    captionRow.hidden = Boolean(heading);
    die.replaceChildren(chip);
    update(value,environment,index);
    return board;
  }
  return {board,mount,paint,update};
}
