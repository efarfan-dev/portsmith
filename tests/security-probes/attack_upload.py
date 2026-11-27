"""Hostile uploads against the blank copy. Each should be refused, and nothing may land outside the workspace."""

import io, json, sys, zipfile, stat, urllib.request, urllib.parse, urllib.error, os, time
from pathlib import Path

A = sys.argv[1]
marker_dir = Path(sys.argv[2])
token = json.loads(urllib.request.urlopen(A + "/api/state", timeout=8).read())["session_token"]


def post(filename, raw, **q):
    url = A + "/api/import?" + urllib.parse.urlencode(dict(filename=filename, draft="1", **q))
    req = urllib.request.Request(
        url,
        data=raw,
        method="POST",
        headers={"Content-Type": "application/octet-stream", "X-Mission-Control-Session": token},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return 0, str(e).encode()


def zipped(entries, compress=zipfile.ZIP_DEFLATED):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compress) as z:
        for name, data in entries:
            if isinstance(name, zipfile.ZipInfo):
                z.writestr(name, data)
            else:
                z.writestr(name, data)
    return buf.getvalue()


ok_c = b"int main(void){return 0;}\n"
escape = str(marker_dir / "ESCAPED.c")
link = zipfile.ZipInfo("proj/link.c")
link.external_attr = (stat.S_IFLNK | 0o777) << 16
bomb = zipped([("proj/big.c", b" " * (200 * 1024 * 1024))])
many = zipped([("proj/f%05d.c" % i, b"int x;\n") for i in range(5000)], zipfile.ZIP_STORED)
cases = [
    (
        "zip entry ../../ESCAPED.c",
        "a.zip",
        zipped([("proj/main.c", ok_c), ("../../../../../../../../" + escape.lstrip("/"), ok_c)]),
    ),
    ("zip entry absolute path", "a.zip", zipped([("proj/main.c", ok_c), (escape, ok_c)])),
    ("zip entry with backslash escape", "a.zip", zipped([("proj/main.c", ok_c), ("..\\..\\ESCAPED.c", ok_c)])),
    ("zip entry drive letter", "a.zip", zipped([("proj/main.c", ok_c), ("C:/ESCAPED.c", ok_c)])),
    ("zip with a symlink", "a.zip", zipped([("proj/main.c", ok_c), (link, "/etc/passwd")])),
    ("zip bomb 200 MB of spaces (%d KB zipped)" % (len(bomb) // 1024), "a.zip", bomb),
    ("zip with 5000 files", "a.zip", many),
    ("zip holding .git folder", "a.zip", zipped([("proj/main.c", ok_c), ("proj/.git/config", b"[core]\n")])),
    ("zip holding .env", "a.zip", zipped([("proj/main.c", ok_c), ("proj/.env", b"KEY=1\n")])),
    (
        "zip holding id_rsa",
        "a.zip",
        zipped([("proj/main.c", ok_c), ("proj/id_rsa", b"-----BEGIN OPENSSH PRIVATE KEY-----\n")]),
    ),
    ("zip with duplicate names", "a.zip", zipped([("proj/main.c", ok_c), ("proj/main.c", b"int y;\n")])),
    ("zip names differing by case", "a.zip", zipped([("proj/main.c", ok_c), ("proj/MAIN.c", ok_c)])),
    ("filename ../../ESCAPED.c", "../../ESCAPED.c", ok_c),
    ("filename absolute", escape, ok_c),
    ("filename with NUL", "a\x00.c", ok_c),
    ("filename very long", "a" * 5000 + ".c", ok_c),
    ("filename is a URL", "http://evil.example/a.c", ok_c),
    ("project name with markup", "main.c", ok_c, dict(name="<img src=x onerror=alert(1)>")),
    ("project name 10,000 chars", "main.c", ok_c, dict(name="n" * 10000)),
    ("normal file (should work)", "main.c", ok_c),
]
for case in cases:
    label, fname, raw = case[:3]
    q = case[3] if len(case) > 3 else {}
    started = time.time()
    code, body = post(fname, raw, **q)
    took = time.time() - started
    try:
        msg = json.loads(body).get("message") or json.dumps(json.loads(body))[:90]
    except Exception:
        msg = body[:90].decode("utf8", "replace")
    print("%-40s -> %s in %.1fs | %s" % (label, code, took, str(msg)[:110]))
print(
    "escaped file written outside:",
    [p.name for p in marker_dir.iterdir() if "ESCAPED" in p.name],
    "| in /:",
    os.path.exists("/ESCAPED.c"),
)
