"""ask a running copy for files outside a project, and with SQL-shaped ids. every answer should be a refusal."""

import json, sys, urllib.request, urllib.parse, urllib.error

A = sys.argv[1]


def get(where, **q):
    url = A + where + ("?" + urllib.parse.urlencode(q) if q else "")
    try:
        with urllib.request.urlopen(url, timeout=6) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return 0, str(e).encode()


lib = json.loads(get("/api/library")[1])
rows = [r for k in lib for r in (lib[k] if isinstance(lib[k], list) else []) if isinstance(r, dict) and r.get("id")]
pid = rows[0]["id"]
rev = rows[0].get("current_revision")
proj = json.loads(get("/api/project", id=pid)[1])
files = [f["path"] for f in (proj.get("inspection") or {}).get("files", [])]
real = files[0] if files else ""
print("project", pid[:8], "| a real file:", real)


def show(label, res):
    code, body = res
    leak = any(m in body for m in (b"root:", b"/bin/sh", b"session_token", b"BEGIN ", b"SQLite format"))
    print(
        "%-44s -> %s %5db %s %s"
        % (label, code, len(body), "LEAK" if leak else "", body[:80].decode("utf8", "replace").replace("\n", " "))
    )


show("real file (should work)", get("/api/source", id=pid, path=real))
for label, p in [
    ("path ../../etc/passwd", "../../../../../../../../etc/passwd"),
    ("path /etc/passwd", "/etc/passwd"),
    ("path dir/../../..", (real.rsplit("/", 1)[0] + "/" if "/" in real else "") + "../../../../../../etc/passwd"),
    ("path with NUL", "\x00/etc/passwd"),
    ("path backslashes", "..\\..\\..\\etc\\passwd"),
    ("path file:// url", "file:///etc/passwd"),
    ("path the database itself", "../../mission-control.sqlite3"),
    ("path empty", ""),
]:
    show(label, get("/api/source", id=pid, path=p))
show("revision ../..", get("/api/source", id=pid, path=real, revision="../../x"))
show("project id SQL quote", get("/api/project", id="' OR '1'='1"))
show("project id SQL union", get("/api/project", id="x' UNION SELECT 1,2,3--"))
show("memory query SQL", get("/api/memory", project=pid, revision=rev or "", query="' OR 1=1 --"))
show("memory-source other record", get("/api/memory-source", project=pid, revision=rev or "", record="../../x"))
show("export other id", get("/api/export", id=pid))
show("evidence traversal member", get("/api/evidence", plan=pid, member="../../../../etc/passwd"))
show("codex-context wrong request", get("/api/codex-context", project=pid, revision=rev or "", request="../../x"))
show("system-info", get("/api/system-info"))
show("settings (any secrets?)", get("/api/settings"))
show("connections (any secrets?)", get("/api/connections"))
for name in ("settings", "connections", "state"):
    body = get("/api/" + name)[1].decode("utf8", "replace")
    hits = [
        w
        for w in ("access_token", "refresh_token", "api_key", "password", "secret", "auth.json", "/Users/", "id_token")
        if w in body
    ]
    print("  words in /api/%s that deserve a look:" % name, hits)
