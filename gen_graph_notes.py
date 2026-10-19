#!/usr/bin/env python3
"""
gen_graph_notes.py - Generate wikilinked markdown notes in _graph/ for
topics, guests, protocols, and index.

Regenerating overwrites only _graph/; source .md files untouched.

Usage:
    python gen_graph_notes.py
"""
import json, os, re, shutil
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
GRAPH_PATH = os.path.join(HERE, "graph.json")
GRAPH_OUT = os.path.join(HERE, "_graph")


def safe(s):
    return re.sub(r'[\/:*?"<>|]', "", s).strip()


def slugify(s):
    import re
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def main():
    if not os.path.exists(GRAPH_PATH):
        print("No graph.json. Run: python build_graph.py")
        return

    # Clear and recreate _graph/
    if os.path.exists(GRAPH_OUT):
        shutil.rmtree(GRAPH_OUT)
    os.makedirs(GRAPH_OUT)

    g = json.load(open(GRAPH_PATH, encoding="utf-8"))
    nodes = {n["id"]: n for n in g["nodes"]}
    edges_by_source = defaultdict(list)
    edges_by_target = defaultdict(list)
    for e in g["edges"]:
        edges_by_source[e["source"]].append(e)
        edges_by_target[e["target"]].append(e)

    # Topic notes
    for node in g["nodes"]:
        if node["type"] != "topic":
            continue
        tid = node["id"]
        title = node["label"]
        name = f"Topic - {safe(title)}"
        fp = os.path.join(GRAPH_OUT, f"{name}.md")

        lines = [
            f"# {title}",
            "",
            f"**Keywords:** {', '.join(node.get('keywords', [])[:6])}",
            "",
            f"**Chunks:** {node.get('size', 0)}",
            "",
            "## Episodes",
            "",
        ]

        # Episodes covering this topic
        for e in edges_by_target.get(tid, []):
            if e["type"] == "covers":
                ep = nodes.get(e["source"])
                if ep and ep["type"] == "episode":
                    lines.append(f"- [[{ep.get('file', '')[:-3]}]] ({ep.get('guest', 'Solo')})")

        lines.extend(["", "---", "", "[[_index]]"])
        with open(fp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    # Guest notes
    for node in g["nodes"]:
        if node["type"] != "guest":
            continue
        gid = node["id"]
        title = node["label"]
        fp = os.path.join(GRAPH_OUT, f"Guest - {safe(title)}.md")

        lines = [
            f"# {title}",
            "",
            f"**Episodes:** {node.get('episodes', 0)}",
            "",
            "## Appearances",
            "",
        ]

        # Episodes this guest appears in
        for e in edges_by_source.get(gid, []):
            if e["type"] == "appears_in":
                ep = nodes.get(e["target"])
                if ep and ep["type"] == "episode":
                    lines.append(f"- [[{ep.get('file', '')[:-3]}]] – {ep.get('title', '')[:60]}")

        lines.extend(["", "---", "", "[[_index]]"])
        with open(fp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    # Protocol/entity notes
    for node in g["nodes"]:
        if node["type"] != "entity":
            continue
        eid = node["id"]
        title = node["label"]
        kind = node.get("kind", "entity")
        slug = slugify(title)
        fp = os.path.join(GRAPH_OUT, f"{kind}-{slug}.md")

        lines = [
            f"# {title}",
            "",
            f"**Type:** {kind}",
            "",
            f"**Episodes:** {node.get('episodes', 0)}",
            "",
            "## Mentioned in",
            "",
        ]

        # Episodes mentioning this entity
        for e in edges_by_target.get(eid, []):
            if e["type"] == "mentions":
                ep = nodes.get(e["source"])
                if ep and ep["type"] == "episode":
                    lines.append(f"- [[{ep.get('file', '')[:-3]}]] (mentions {e.get('weight', 1)}×)")

        lines.extend(["", "---", "", "[[_index]]"])
        with open(fp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    # Index note
    idx_lines = [
        "# Huberman Lab Graph Index",
        "",
        "## Topics",
        "",
    ]
    for node in sorted(g["nodes"], key=lambda n: n.get("cluster", 999) if n["type"] == "topic" else 999):
        if node["type"] == "topic":
            idx_lines.append(f"- [[Topic - {safe(node['label'])}]]")

    idx_lines.extend(["", "## Guests", ""])
    for node in sorted(g["nodes"], key=lambda n: n["label"] if n["type"] == "guest" else ""):
        if node["type"] == "guest":
            idx_lines.append(f"- [[Guest - {safe(node['label'])}]]")

    idx_lines.extend(["", "## Protocols & Compounds", ""])
    for node in sorted(g["nodes"], key=lambda n: n["label"] if n["type"] == "entity" else ""):
        if node["type"] == "entity":
            slug = slugify(node["label"])
            idx_lines.append(f"- [[{node.get('kind', 'entity')}-{slug}]]")

    with open(os.path.join(GRAPH_OUT, "_index.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(idx_lines))

    print(f"Generated graph notes in {GRAPH_OUT}")


if __name__ == "__main__":
    main()
