/* Presents platform choices and labels for setup and run views. */
// Choose supported OS/CPU pairs without guessing an original platform.
export function platformId(profiles, os, cpu) {
  return (
    Object.entries(profiles).find(
      ([, p]) => p.os === os && p.cpu === cpu,
    )?.[0] || ""
  );
}
export function cpuChoices(profiles, os) {
  return [
    ...new Set(
      Object.values(profiles)
        .filter((p) => p.os === os)
        .map((p) => p.cpu),
    ),
  ];
}
export const osName = (os) =>
  os === "macos" ? "macOS" : os === "linux" ? "Linux" : os === "windows" ? "Windows" : os;
export const cpuName = (cpu, os) =>
  cpu === "arm64" ? (os === "macos" ? "Apple silicon ARM64" : "ARM64") :
  cpu === "x86_64" ? (os === "macos" ? "Intel x86-64" : os === "windows" ? "x64" : "x86-64") :
  cpu === "riscv64" ? "RISC-V 64-bit" : cpu === "i686" ? "x86 32-bit" : cpu;
export function environmentName(id, profiles) {
  const p = profiles[id];
  return p ? osName(p.os) + " " + cpuName(p.cpu, p.os) : id === "unknown" ? "Original unspecified" : id;
}
// Targets that can be analysed and compiled for but have no machine to run the tests on.
let analysisOnly = [];
export function setAnalysisOnly(ids) {
  analysisOnly = ids || [];
}
export const isAnalysisOnly = (id) => analysisOnly.includes(id);
function options(select, values, title, name) {
  select.replaceChildren(
    new Option(title, ""),
    ...values.map((v) => new Option(name(v), v)),
  );
}
export function lockEnvironment(
  prefix,
  locked,
  find = (s) => document.querySelector(s),
) {
  find("#" + prefix + "-os").disabled = locked;
  find("#" + prefix + "-cpu").disabled =
    locked || !find("#" + prefix + "-os").value;
}
export function mountEnvironment(
  prefix,
  profiles,
  chosen,
  pending,
  find = (s) => document.querySelector(s),
) {
  const value = find("#" + prefix);
  const os = find("#" + prefix + "-os");
  const cpu = find("#" + prefix + "-cpu");
  const selection = pending || profiles[chosen] || {};
  options(
    os,
    [...new Set(Object.values(profiles).map((p) => p.os))],
    "Choose OS",
    osName,
  );
  os.value = selection.os || "";
  // A target with no machine to run its tests says so in the list. The chosen one shows its plain
  // name, which fits the closed box; the page says "analysis only" beside it instead.
  const label = () => {
    for (const option of cpu.options)
      if (option.value)
        option.textContent =
          cpuName(option.value, os.value) +
          (prefix === "target" && !option.selected && isAnalysisOnly(platformId(profiles, os.value, option.value))
            ? " · analysis only"
            : "");
  };
  const refresh = () => {
    options(cpu, cpuChoices(profiles, os.value), "Choose CPU", (value) => cpuName(value, os.value));
    label();
  };
  refresh();
  cpu.value = selection.cpu || "";
  label();
  value.value = platformId(profiles, os.value, cpu.value);
  const sync = () => {
    label();
    value.value = platformId(profiles, os.value, cpu.value);
    lockEnvironment(prefix, value.disabled, find);
    value.dispatchEvent(new Event("input", { bubbles: true }));
  };
  os.onchange = () => {
    refresh();
    sync();
  };
  cpu.onchange = sync;
  lockEnvironment(prefix, value.disabled, find);
}
