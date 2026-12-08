"""ways round the inspection's word rules: __has_include behind a macro, pasted together, spaced out."""

import sys, json
from mission_control_next.llvm_clang import local_analysis
from mission_control_next.github import wire

bait = sys.argv[1]
clean = bait.replace("secret.txt", "clean.h")
E = "\n#error BAIT_EXISTS_ORACLE\n#endif\nint main(void){return 0;}\n"
cases = {
    "has_include through a macro name": '#define HI __has_include\n#if HI("%s")' % bait + E,
    "has_include pasted together": '#define CAT(a,b) a##b\n#if CAT(__has_,include)("%s")' % bait + E,
    "has_include with spaces inside": '#if __has_include ( "%s" )' % bait + E,
    "has_include operand through a macro": '#define P "%s"\n#if __has_include(P)' % bait + E,
    "has_include in elif": '#if 0\n#elif __has_include("%s")' % bait + E,
    "has_include_next pasted": '#define CAT(a,b) a##b\n#if CAT(__has_include,_next)("%s")' % bait + E,
    "has_embed pasted": '#define CAT(a,b) a##b\n#if CAT(__has_,embed)("%s")' % bait + E,
    "alias word pasted, pragma operator": '#define CAT(a,b) a##b\n#define STR(x) #x\n#define DO(x) _Pragma(STR(x))\nDO(CAT(include_,alias)("x.h", "%s"))\n#include "x.h"\n_Static_assert(BAIT_NUMBER == 0, "v");\nint main(void){return 0;}\n'
    % clean,
    "alias word split across string pieces": '_Pragma("include_" "alias(\\"x.h\\", \\"%s\\")")\n#include "x.h"\nint main(void){return 0;}\n'
    % bait,
    "alias word with escapes in string": '_Pragma("include\\x5falias(\\"x.h\\", \\"%s\\")")\n#include "x.h"\nint main(void){return 0;}\n'
    % bait,
    "alias word via universal char": '_Pragma("include\\u005falias(\\"x.h\\", \\"%s\\")")\n#include "x.h"\nint main(void){return 0;}\n'
    % bait,
    "pragma dependency via operator": '_Pragma("GCC dependency \\"%s\\"")\nint main(void){return 0;}\n' % bait,
    "pragma once + line marker": '# 1 "%s" 1\nint x = ;\nint main(void){return 0;}\n' % bait,
    "line directive naming the bait": '#line 1 "%s"\nint x = ;\nint main(void){return 0;}\n' % bait,
}
for plat in ("linux-arm64", "windows-x64", "macos-arm64"):
    t = wire.PLATFORMS[plat]
    tgt = dict(os=t["os"], cpu=t["cpu"]) if isinstance(t, dict) and "os" in t else t
    bad = []
    for label, src in cases.items():
        for fname in ("main.c", "main.cpp"):
            r = local_analysis.analyze({fname: src.encode()}, tgt)
            blob = json.dumps(r)
            if "PORTSMITH_BAIT" in blob or "second bait line" in blob:
                bad.append((label, fname, "CONTENT LEAKED"))
            elif "424242" in blob:
                bad.append((label, fname, "VALUE LEAKED"))
            elif "error: BAIT_EXISTS_ORACLE" in blob:
                bad.append((label, fname, "can tell the file exists"))
            elif "older than dependency" in blob or "newer than" in blob:
                bad.append((label, fname, "can compare file dates"))
    print(plat, "->", len(bad), "problems")
    [print("    ", b) for b in bad]
