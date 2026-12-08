"""a byte-order mark in front of a directive mustn't get it past the local inspection."""

import sys, json
from mission_control_next.llvm_clang import local_analysis, translation_tokens
from mission_control_next.github import wire

bait = sys.argv[1]
cases = {
    "byte-order mark before #include": b"\xef\xbb\xbf" + ('#include "%s"\nint main(void){return 0;}\n' % bait).encode(),
    "byte-order mark before #pragma": b"\xef\xbb\xbf"
    + ('#pragma include_alias("x.h", "%s")\n#include "x.h"\nint main(void){return 0;}\n' % bait).encode(),
    "zero-width space before #include": ('​#include "%s"\nint main(void){return 0;}\n' % bait).encode(),
    "no-break space before #include": (' #include "%s"\nint main(void){return 0;}\n' % bait).encode(),
}
for label, raw in cases.items():
    try:
        translation_tokens.includes_safe({"main.c": raw})
        text_rule = "passed the word rules"
    except ValueError:
        text_rule = "refused by the word rules"
    out = []
    for plat in ("linux-arm64", "windows-x64"):
        t = wire.PLATFORMS[plat]
        tgt = dict(os=t["os"], cpu=t["cpu"]) if isinstance(t, dict) and "os" in t else t
        r = local_analysis.analyze({"main.c": raw}, tgt)
        blob = json.dumps(r)
        out.append(
            plat
            + ": "
            + ("CONTENT LEAKED" if ("PORTSMITH_BAIT" in blob or "second bait line" in blob) else "nothing leaked")
        )
    print("%-36s %-26s | %s" % (label, text_rule, " | ".join(out)))
