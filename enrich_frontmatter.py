#!/usr/bin/env python3
"""
enrich_frontmatter.py - add topics, protocols and tags to each episode's frontmatter.

Reads graph.json (topic labels, protocol entities, mention counts) and
.ep_topics.json (top clusters per episode). Only the `topics`, `protocols` and
`tags` lines are touched; every other frontmatter line and the whole transcript
body are left byte-for-byte as they were. Idempotent: re-running changes nothing.

Usage:
    python enrich_frontmatter.py              # enrich all episodes
    python enrich_frontmatter.py --dry-run    # preview only, write nothing
"""
import argparse, glob, json, os, re
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
MANAGED = ("topics", "protocols", "tags")
PROTOCOLS_PER_EP = 5


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def flow(items):
    return "[" + ", ".join('"%s"' % i.replace('"', "'") for i in items) + "]"


def load_graph():
    g = json.load(open(os.path.join(HERE, "graph.json"), encoding="utf-8"))
    ents = {n["id"]: n for n in g["nodes"]
            if n["type"] == "entity" and n.get("kind") == "protocol"}
    per_ep = defaultdict(list)
    for e in g["edges"]:
        if e["type"] == "mentions" and e["target"] in ents:
            per_ep[e["source"][3:]].append((e["weight"], ents[e["target"]]["label"]))
    protocols = {f: [lab for _, lab in sorted(v, key=lambda x: (-x[0], x[1]))[:PROTOCOLS_PER_EP]]
                 for f, v in per_ep.items()}
    return {k: v["label"] for k, v in g["topics"].items()}, protocols


def enrich(path, ep_topics, labels, protocols, dry_run):
    fn = os.path.basename(path)
    if fn not in ep_topics:
        return False
    with open(path, encoding="utf-8") as f:
        content = f.read()
    if not content.startswith("---"):
        return False
    parts = content.split("---", 2)
    if len(parts) < 3:
        return False
    lines = [l for l in parts[1].strip("\n").split("\n")
             if l.split(":", 1)[0].strip() not in MANAGED]
    kind = next((l.split(":", 1)[1].strip() for l in lines if l.startswith("kind:")), "")

    topics = [labels[str(c)] for c, _ in ep_topics[fn]]
    tags = ["podcast", "huberman-lab"] + ([kind] if kind else []) + [slug(t) for t in topics]
    lines += ["topics: " + flow(topics),
              "protocols: " + flow(protocols.get(fn, [])),
              "tags: " + flow(list(dict.fromkeys(tags)))]
    new = "---\n" + "\n".join(lines) + "\n---" + parts[2]
    if new == content:
        return False
    if not dry_run:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    ep_topics = json.load(open(os.path.join(HERE, ".ep_topics.json"), encoding="utf-8"))
    labels, protocols = load_graph()
    changed = 0
    for p in sorted(glob.glob(os.path.join(HERE, "*.md"))):
        if os.path.basename(p) not in ("README.md", "GUIDE.md") and enrich(p, ep_topics, labels, protocols, a.dry_run):
            changed += 1
    print(f"{'Would change' if a.dry_run else 'Changed'} {changed} of {len(ep_topics)} episodes")


if __name__ == "__main__":
    main()
