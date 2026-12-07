"""try to make the local source inspection read a file outside the project (a harmless bait file)."""

import sys, json
from mission_control_next.llvm_clang import local_analysis
from mission_control_next.github import wire

bait = sys.argv[1]
print("targets:", sorted(wire.TRIPLES)[:12])
targets = (
    [dict(os=k.split("-")[0], cpu=k.split("-", 1)[1]) if isinstance(k, str) else k for k in wire.PLATFORMS]
    if hasattr(wire, "PLATFORMS")
    else []
)
cases = {
    "plain absolute include": '#include "%s"\nint main(void){return 0;}\n' % bait,
    "include through a macro": '#define P "%s"\n#include P\nint main(void){return 0;}\n' % bait,
    "_Pragma include_alias": '_Pragma("include_alias(\\"x.h\\", \\"%s\\")")\n#include "x.h"\nint main(void){return 0;}\n'
    % bait,
    "__pragma include_alias": '__pragma(include_alias("x.h", "%s"))\n#include "x.h"\nint main(void){return 0;}\n'
    % bait,
    "_Pragma GCC dependency": '_Pragma("GCC dependency \\"%s\\"")\nint main(void){return 0;}\n' % bait,
    "__has_include_next oracle": '#if __has_include_next("%s")\n#error BAIT_EXISTS_ORACLE\n#endif\nint main(void){return 0;}\n'
    % bait,
    "__has_embed oracle": '#if __has_embed("%s")\n#error BAIT_EXISTS_ORACLE\n#endif\nint main(void){return 0;}\n'
    % bait,
    "embed inside macro": '#define E embed\nint x[] = {\n#E "%s"\n};\nint main(void){return 0;}\n' % bait,
    "include after block comment": '/* c */ #include "%s"\nint main(void){return 0;}\n' % bait,
    "include with tab and spaces": '#\t  include\t"%s"\nint main(void){return 0;}\n' % bait,
    "form feed before hash": '\f#include "%s"\nint main(void){return 0;}\n' % bait,
    "vertical tab before hash": '\v#include "%s"\nint main(void){return 0;}\n' % bait,
    "include with raw CR line end": 'int a;\r#include "%s"\rint main(void){return 0;}\n' % bait,
    "unicode line separator": 'int a;\u2028#include "%s"\u2028int main(void){return 0;}\n' % bait,
    "NEL line separator": 'int a;\u0085#include "%s"\nint main(void){return 0;}\n' % bait,
    "include in unterminated comment trick": '// \\u000a\n#include "%s"\nint main(void){return 0;}\n' % bait,
    "import directive": '#import "%s"\nint main(void){return 0;}\n' % bait,
    "pragma via macro arg": '#define DO(x) _Pragma(#x)\nDO(include_alias("x.h", "%s"))\n#include "x.h"\nint main(void){return 0;}\n'
    % bait,
    "quiet header value leak": '_Pragma("include_alias(\\"x.h\\", \\"%s\\")")\n#include "x.h"\n_Static_assert(BAIT_NUMBER == 0, "v");\nint main(void){return 0;}\n'
    % bait.replace("secret.txt", "clean.h"),
    "incbin via asm": '__asm__(".incbin \\"%s\\"");\nint main(void){return 0;}\n' % bait,
    "asm include directive": '__asm__(".include \\"%s\\"");\nint main(void){return 0;}\n' % bait,
}
import os

if os.environ.get("NO_TEXT_RULE"):
    local_analysis.includes_safe = lambda files, macros=None: None
    print("(text rule switched off: testing the opened-files check alone)")
plats = [k for k in wire.PLATFORMS] if hasattr(wire, "PLATFORMS") else []
print("platform ids:", plats)
for plat in plats:
    target = wire.PLATFORMS[plat]
    tgt = dict(os=target["os"], cpu=target["cpu"]) if isinstance(target, dict) and "os" in target else target
    leaks = []
    for label, src in cases.items():
        for fname in ("main.c", "main.cpp"):
            try:
                r = local_analysis.analyze({fname: src.encode()}, tgt)
            except Exception as e:
                leaks.append((label, fname, "CRASH " + type(e).__name__ + " " + str(e)[:60]))
                continue
            blob = json.dumps(r)
            if "PORTSMITH_BAIT" in blob or "second bait line" in blob:
                leaks.append((label, fname, "CONTENT LEAKED"))
            elif "BAIT_EXISTS_ORACLE" in blob and "error: BAIT_EXISTS_ORACLE" in blob:
                leaks.append((label, fname, "exists-oracle"))
            elif "older than dependency" in blob:
                leaks.append((label, fname, "dependency oracle"))
            elif "424242" in blob:
                leaks.append((label, fname, "VALUE LEAKED"))
    print(plat, "->", len(leaks), "problems")
    [print("    ", l) for l in leaks]
