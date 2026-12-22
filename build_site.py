#!/usr/bin/env python3
"""
build_site.py - build the static playground in docs/ (served by GitHub Pages).

Copies the app's static files, the graph and the map, and extracts chapter
headings (not transcript text) from the episode files. Run after build_graph.py
and build_map.py:  python build_site.py
"""
import base64, glob, hashlib, json, os, re, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "docs")
# Visit counts for the hosted playground only (cookie-free); the app on your machine sends nothing.
VISITS = (
    '<script defer src="https://static.cloudflareinsights.com/beacon.min.js" '
    'data-cf-beacon=\'{"token": "0fef29760047458b9fe12c023ad04f68"}\'></script>\n'
    '<script defer src="https://cloud.umami.is/script.js" '
    'data-website-id="1b4e89b7-f12b-4b02-b017-5a292566b1e2"></script>\n'
)
shutil.rmtree(OUT, ignore_errors=True)
shutil.copytree(os.path.join(HERE, "static"), os.path.join(OUT, "static"))
os.makedirs(os.path.join(OUT, "data"))
for n in ("graph.json", "map.json"):
    shutil.copy(os.path.join(HERE, n), os.path.join(OUT, "data", n))

graph = json.load(open(os.path.join(HERE, "graph.json"), encoding="utf-8"))
chap = {}
for n in graph["nodes"]:
    if n["type"] != "episode":
        continue
    lines = open(os.path.join(HERE, n["file"]), encoding="utf-8").read().split("\n")
    for i, ln in enumerate(lines):
        if ln.startswith("## ") and "Sponsors" not in ln:
            ts = next((m.group(1) for nx in lines[i + 1:i + 5]
                       if (m := re.match(r"\((\d{1,2}:\d{2}:\d{2})\)", nx.strip()))), "")
            if ts:
                chap.setdefault(n["episode"], []).append({"title": ln[3:].strip(), "ts": ts})
json.dump(chap, open(os.path.join(OUT, "data", "chapters.json"), "w", encoding="utf-8"), ensure_ascii=False)

html = open(os.path.join(HERE, "static", "index.html"), encoding="utf-8").read()
html = html.replace("/static/", "static/").replace('href="/"', 'href="./"')
# Hosted page only. The page's one inline script is allowed by its hash, so an injected
# inline script will not run; inline styles stay allowed because the page relies on them.
# Third-party scripts are limited to the two counters above and the hosts they report to.
inline = re.findall(r"<script>(.*?)</script>", html, re.S)
assert len(inline) == 1, "expected exactly one inline script"
sha = base64.b64encode(hashlib.sha256(inline[0].encode("utf-8")).digest()).decode()
CSP = ("default-src 'self'; "
       f"script-src 'self' 'sha256-{sha}' https://static.cloudflareinsights.com https://cloud.umami.is; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self' https://cloudflareinsights.com https://cloud.umami.is https://gateway.umami.is; "
       "object-src 'none'; base-uri 'self'; form-action 'self'")
html = html.replace("<head>", f'<head>\n<meta http-equiv="Content-Security-Policy" content="{CSP}">'
                    '\n<script src="playground.js"></script>', 1)
html = html.replace("</body>", VISITS + "</body>", 1)
open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(html)
os.remove(os.path.join(OUT, "static", "index.html"))
shutil.copy(os.path.join(HERE, "playground.js"), OUT)
open(os.path.join(OUT, ".nojekyll"), "w").close()
size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(OUT) for f in fs) / 1048576
print(f"Wrote docs/ ({size:.1f} MB, {sum(len(v) for v in chap.values())} chapters)")
