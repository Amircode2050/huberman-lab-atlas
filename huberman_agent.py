#!/usr/bin/env python3
"""
huberman_agent.py - Local web UI for the Huberman Lab knowledge graph.

Listens on 127.0.0.1:8766 (localhost only). Lazy-loads the index on first query.

Usage:
    python huberman_agent.py
    # Opens http://localhost:8766
"""
import argparse, json, os, re, sys, threading, time
from http.server import ThreadingHTTPServer as HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import html

# As a one-file exe, data (index, graph, map, transcripts) lives next to the exe,
# while the bundled web assets are unpacked to a temp folder (sys._MEIPASS).
HERE = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
ASSETS = getattr(sys, "_MEIPASS", HERE)
INDEX_PATH = os.path.join(HERE, "index.npy")
META_PATH = os.path.join(HERE, "index_meta.json")
GRAPH_PATH = os.path.join(HERE, "graph.json")
PORT = 8766


def allow_port(port):
    """Only this machine's own page, on the port actually served, may talk to the server."""
    global ALLOWED_HOSTS, ALLOWED_ORIGINS
    hosts = {"localhost", "127.0.0.1", "[::1]"}
    # Browsers leave the port out of Host and Origin when it is the default one.
    ALLOWED_HOSTS = {f"{h}:{port}" for h in hosts} | (hosts if port == 80 else set())
    ALLOWED_ORIGINS = {"http://" + h for h in ALLOWED_HOSTS}


allow_port(PORT)

_index = None
_meta = None
_graph = None


def load_index():
    global _index, _meta, _graph
    if _index is not None:
        return
    import numpy as np
    if not os.path.exists(INDEX_PATH):
        print(f"No index found at {INDEX_PATH}")
        _index = _meta = {}
        return
    _index = np.load(INDEX_PATH)
    with open(META_PATH, encoding="utf-8") as f:
        _meta = json.load(f)
    if os.path.exists(GRAPH_PATH):
        with open(GRAPH_PATH, encoding="utf-8") as f:
            _graph = json.load(f)


def search_query(q, k=8):
    if not _meta or _index is None:
        return {"error": "No index"}
    import numpy as np
    from ask_huberman import embed
    qv = embed([q])[0]
    scores = _index @ qv
    order = np.argsort(-scores)[:k]
    hits = []
    for i in order:
        m = _meta[int(i)]
        link = ""
        if m.get("youtube"):
            ts_sec = int(sum(int(x) * 60 ** (2 - i)
                            for i, x in enumerate(m.get("ts", "0:0:0").split(":")[:3])))
            link = f"https://youtube.com/watch?v={re.search(r'v=([^&]+)', m['youtube']).group(1)}&t={ts_sec}s"
        hits.append({
            "episode": m.get("episode", ""),
            "guest": m.get("guest", ""),
            "title": m.get("title", ""),
            "timestamp": m.get("ts", "00:00:00"),
            "score": round(float(scores[int(i)]), 3),
            "text": m.get("text", "")[:600],
            "link": link
        })
    out = {"query": q, "hits": hits}
    try:
        out.update(extract(q, qv, hits))
    except Exception as e:  # extraction is a bonus; never break search
        # Exception text can carry local paths: print it here, never send it to the page.
        print(f"  extract failed: {type(e).__name__}: {e}")
        out.update({"points": [], "cues": []})
    return out


TS_RE = re.compile(r"\(\d{1,2}:\d{2}(?::\d{2})?\)")
QTY_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?(?:\s?(?:-|to)\s?\d+(?:[.,]\d+)?)?[\s-]*"
    r"(?:minutes?|mins?|seconds?|hours?|days?|weeks?|months?|mg|milligrams?|grams?|mcg|IU|degrees|percent|%|times|reps|sets|ounces|oz|cups?|liters?|litres?)\b", re.I)
ACT_RE = re.compile(r"\b(get|take|do|try|aim|avoid|use|expose|drink|eat|spend|wait|limit|start|stop|hold|breathe|walk|stay|keep|make sure)\b", re.I)
CAUTION_RE = re.compile(r"\b(mg|mcg|IU|dose|dosage|prescription|testosterone|supplement|supplements|drug|drugs|hormone|peptide|ketamine|adderall|nicotine|alcohol|cannabis|creatine|melatonin)\b", re.I)


def clean(t):
    t = re.sub(r"#+\s*", "", TS_RE.sub("", t))
    return re.sub(r"\s+", " ", t).strip()


def extract(q, qv, hits, n_points=3, n_cues=4):
    """Zero-token extractive summary: the passage sentences closest to the question."""
    import numpy as np
    from ask_huberman import embed
    cand = []
    for h in hits[:14]:
        for sent in re.split(r"(?<=[.!?])\s+", clean(h["text"])):
            if 55 <= len(sent) <= 320 and not sent.lower().startswith(("thank you", "and now", "welcome")):
                cand.append((sent, h))
    if not cand:
        return {"points": [], "cues": []}
    v = embed([c[0] for c in cand])
    sc = v @ qv
    qt = {w for w in re.findall(r"[a-z]{4,}", q.lower())}
    if qt:  # small bonus for sentences that actually use the question's words
        sc = sc + 0.08 * np.array([len(qt & set(re.findall(r"[a-z]{4,}", c[0].lower()))) / len(qt) for c in cand])
    order = np.argsort(-sc)

    def pack(sent, h, score):
        return {"text": sent, "episode": h["episode"], "timestamp": h["timestamp"], "link": h["link"],
                "title": h["title"], "score": round(float(score), 3)}

    points, seen = [], set()
    for i in order:
        sent, h = cand[int(i)]
        if h["episode"] in seen:
            continue
        seen.add(h["episode"]); points.append(pack(sent, h, sc[int(i)]))
        if len(points) == n_points:
            break
    cues, seen_t = [], set()
    for i in order:
        sent, h = cand[int(i)]
        qty = QTY_RE.findall(sent)
        if not qty or not ACT_RE.search(sent) or sent in seen_t:
            continue
        seen_t.add(sent)
        c = pack(sent, h, sc[int(i)])
        c["quantities"] = [m.group(0) for m in QTY_RE.finditer(sent)][:3]
        c["caution"] = bool(CAUTION_RE.search(sent))
        cues.append(c)
        if len(cues) == n_cues:
            break
    return {"points": points, "cues": cues}


def episode_detail(ep_id):
    """Chapters (from the transcript file's headings) for one episode."""
    node = next((n for n in (_graph or {}).get("nodes", []) if n.get("type") == "episode" and n.get("episode") == ep_id), None)
    if not node:
        return {"error": "unknown episode"}
    fp = os.path.join(HERE, node["file"])
    chapters = []
    if os.path.exists(fp):
        lines = open(fp, encoding="utf-8").read().split("\n")
        for i, ln in enumerate(lines):
            if ln.startswith("## ") and "Sponsors" not in ln:
                ts = ""
                for nxt in lines[i + 1:i + 5]:
                    m = re.match(r"\((\d{1,2}:\d{2}:\d{2})\)", nxt.strip())
                    if m:
                        ts = m.group(1); break
                chapters.append({"title": ln[3:].strip(), "ts": ts})
    return {"episode": ep_id, "chapters": chapters}


class Handler(BaseHTTPRequestHandler):
    def _local(self):
        """Reject requests that did not come from this machine's own page.

        Binding to 127.0.0.1 stops remote connections but not the browser: any
        site you visit while this runs can send requests to localhost, and a
        domain that rebinds to 127.0.0.1 becomes same-origin and could read the
        replies. Checking Host (and Origin, when sent) closes both.
        """
        if (self.headers.get("Host") or "").strip() not in ALLOWED_HOSTS:
            return False
        origin = self.headers.get("Origin")
        return not origin or origin in ALLOWED_ORIGINS

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def do_GET(self):
        if not self._local():
            return self.respond_text("Forbidden", 403)
        load_index()
        path = urlparse(self.path).path
        qs = parse_qs(urlparse(self.path).query)

        if path == "/":
            self.send_static("index.html")
        elif path == "/api/meta":
            self.respond_json({"title": "Huberman Lab Atlas", "episodes": len(set(m.get("episode") for m in _meta))})
        elif path == "/api/ask":
            q = qs.get("q", [""])[0][:500]
            try:
                k = max(1, min(40, int(qs.get("k", ["20"])[0])))
            except ValueError:
                return self.respond_text("k must be a whole number", 400)
            try:
                result = search_query(q, k)
            except Exception as e:
                print(f"  /api/ask failed: {type(e).__name__}: {e}")
                return self.respond_json({"error": "Search failed. See the terminal for details."}, 500)
            self.respond_json(result)
        elif path == "/api/episode":
            self.respond_json(episode_detail(qs.get("id", [""])[0]))
        elif path == "/api/map":
            fp = os.path.join(HERE, "map.json")
            self.respond_json(json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {})
        elif path == "/api/graph":
            self.respond_json(_graph or {})
        elif path == "/api/topics":
            if _graph:
                self.respond_json({str(i): t for i, t in _graph.get("topics", {}).items()})
            else:
                self.respond_json({})
        elif path.startswith("/static/"):
            self.send_static(path[len("/static/"):])
        else:
            self.respond_text("Not found", 404)

    def send_static(self, rel):
        base = os.path.join(ASSETS, "static")
        fp = os.path.abspath(os.path.join(base, rel))
        if not fp.startswith(base + os.sep) or not os.path.isfile(fp):
            return self.respond_text("Not found", 404)
        ctype = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".svg": "image/svg+xml", ".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2", ".jpg": "image/jpeg", ".json": "application/json"}.get(
                     os.path.splitext(fp)[1], "application/octet-stream")
        with open(fp, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "max-age=86400" if rel.startswith("photos/") else "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def respond_html(self, html):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))

    def respond_json(self, data, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def respond_text(self, text, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(text.encode("utf-8"))

    def log_message(self, format, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=PORT)
    a = ap.parse_args()
    allow_port(a.port)

    threading.Thread(target=lambda: (load_index(), __import__("ask_huberman").embed(["warm up"])), daemon=True).start()
    server = HTTPServer(("127.0.0.1", a.port), Handler)
    print(f"Huberman Lab Atlas running at http://127.0.0.1:{a.port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutdown.")


if __name__ == "__main__":
    main()
