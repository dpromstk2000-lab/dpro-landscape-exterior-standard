"""Read-only public file verification. No authentication, data writes, or LINE calls."""
from pathlib import Path
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os, time

base = "https://dpromstk2000-lab.github.io/dpro-landscape-exterior-standard/"
tag = "r4-20261212"
names = ["owner.html", f"owner-{tag}.html", f"app-{tag}.css",
         f"landscape-demo-nav-{tag}.js", "config.js"]
expected = {n: sha256((Path("site") / n).read_bytes()).hexdigest() for n in names}
def check(n):
    req = Request(base + n + "?release=" + os.environ.get("GITHUB_SHA", tag),
                  headers={"Cache-Control":"no-cache", "Accept-Encoding":"identity", "User-Agent":"DPRO-LANDSCAPE-Public-QA"})
    try:
        with urlopen(req, timeout=10) as r:
            if not r.geturl().startswith(base):
                return n, False, "unexpected redirect"
            actual = sha256(r.read()).hexdigest()
            return n, actual == expected[n], f"HTTP {r.status}; sha256 {actual}"
    except Exception as e:
        return n, False, str(e)
for attempt in range(1, 9):
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(check, names))
    for n, ok, detail in results:
        print(f"{'PASS' if ok else 'PENDING'} {n}: {detail}", flush=True)
    if all(ok for _, ok, _ in results):
        print("PUBLIC FILE IDENTITY PASS 5/5", flush=True)
        break
    if attempt < 8:
        time.sleep(10)
else:
    raise SystemExit("Public file identity NOT confirmed; do not claim live completion.")
