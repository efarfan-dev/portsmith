"""Normal projects: the inspection result must be the same with and without the new check."""

import sys, json, zipfile, re
from pathlib import Path
from mission_control_next.llvm_clang import local_analysis
from mission_control_next.github import wire


def load(path):
    path = Path(path)
    if path.suffix == ".zip":
        z = zipfile.ZipFile(path)
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    return {str(f.relative_to(path)): f.read_bytes() for f in path.rglob("*") if f.is_file()}


def run(files, plat):
    t = wire.PLATFORMS[plat]
    tgt = dict(os=t["os"], cpu=t["cpu"]) if isinstance(t, dict) and "os" in t else t
    r = local_analysis.analyze(dict(files), tgt)
    return r


for src in sys.argv[1:]:
    files = load(src)
    for plat in ("linux-arm64", "windows-x64", "linux-riscv64"):
        new = run(files, plat)
        keep = local_analysis._opened_only_project_files
        # the old behaviour: no audit, no -H lines to strip
        local_analysis._opened_only_project_files = lambda stderr, root, allowed: b"".join(
            l for l in stderr.splitlines(keepends=True) if not re.match(rb"^\.+ ", l)
        )
        old = run(files, plat)
        local_analysis._opened_only_project_files = keep
        same = json.dumps(new, sort_keys=True) == json.dumps(old, sort_keys=True)
        hlines = sum(1 for s in new["stages"] for l in s["stderr"].splitlines() if re.match(r"^\.+ ", l))
        print(
            "%-34s %-14s units %d | findings %d | same result as before: %s | leftover -H lines: %d | refused: %s"
            % (
                Path(src).name[:34],
                plat,
                len(new["stages"]),
                len(new["findings"]),
                same,
                hlines,
                any("outside the project" in l or "explicit review" in l for l in new["limitations"]),
            )
        )
