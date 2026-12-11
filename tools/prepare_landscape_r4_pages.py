"""Build a fresh owner entry and immutable-name R4 view assets from canonical source.
No external requests or production configuration changes.
"""
from pathlib import Path
import shutil

site = Path("site")
tag = "r4-20261212"
pairs = {"app.css": f"app-{tag}.css",
         "landscape-demo-nav-r1.js": f"landscape-demo-nav-{tag}.js"}
owner = site / "owner.html"
html = owner.read_text(encoding="utf-8")
for original, versioned in pairs.items():
    shutil.copyfile(site / original, site / versioned)
    old = f'"{original}"'
    new = f'"{versioned}"'
    if old in html:
        html = html.replace(old, new, 1)
    elif new not in html:
        raise SystemExit(f"Missing expected owner asset: {original}")
assert 'id="ownerUiRelease"' in html
assert 'data-owner-panel="dashboard"' in html
owner.write_text(html, encoding="utf-8")
(site / f"owner-{tag}.html").write_text(html, encoding="utf-8")
print("Prepared canonical owner and fresh R4 owner URL from identical HTML.")
