#!/usr/bin/env python3
"""
ask_huberman.py - Build and search a semantic index over Huberman Lab transcripts.

Commands:
    python ask_huberman.py build [--corpus PATH]    # build index from .md files
    python ask_huberman.py query "question" [-k 8]  # search (command-line, JSON out)

Corpus location, in order of precedence:
    1. --corpus PATH
    2. HUBERMAN_CORPUS env var
    3. CORPUS_PATH (a file holding a path, written at install time)
    4. this script's own directory (default - scrape_huberman.py writes .md
       files here directly, matching lexfridman-agent's convention)

The embedding model is all-MiniLM-L6-v2 (384-dim, L2-normalized). Both
fastembed (ONNX) and sentence-transformers backends run the same weights and
agree to cosine 1.0, so an index built with either backend is readable by
the other.

Output: index.npy (float32 embeddings), index_meta.json (chunk metadata).
Incremental: only newly-added .md files are embedded on rebuild.
"""
import argparse, json, os, re, sys
import numpy as np

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
CHUNK_WORDS = 200
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = HERE

_model = None
_backend = None


def corpus_dir(cli=None):
    """Resolve corpus directory per the precedence ladder."""
    if cli:
        return os.path.abspath(cli)
    if os.environ.get("HUBERMAN_CORPUS"):
        return os.path.abspath(os.environ["HUBERMAN_CORPUS"])
    pointer = os.path.join(DEFAULT, "CORPUS_PATH")
    if os.path.exists(pointer):
        p = open(pointer, encoding="utf-8").read().strip()
        if p:
            return os.path.abspath(p)
    return os.path.abspath(DEFAULT)


def embed(texts):
    """
    Local embeddings. fastembed (ONNX) first, sentence-transformers fallback.
    Both run all-MiniLM-L6-v2 and agree to cosine 1.0, so index built with
    either backend is readable by the other.
    """
    global _model, _backend
    if _model is None:
        try:
            from fastembed import TextEmbedding
            _model, _backend = TextEmbedding(MODEL), "fastembed"
        except ImportError:
            from sentence_transformers import SentenceTransformer
            _model, _backend = SentenceTransformer(MODEL), "sentence-transformers"
    if _backend == "fastembed":
        # slices keep peak memory bounded on large corpora
        v = np.asarray([e for i in range(0, len(texts), 32)
                        for e in _model.embed(texts[i:i + 32], batch_size=32)],
                       dtype=np.float32)
        n = np.linalg.norm(v, axis=1, keepdims=True)
        return v / np.where(n == 0, 1, n)
    return np.asarray(_model.encode(texts, normalize_embeddings=True),
                      dtype=np.float32)


def chunk_file(filepath, frontmatter):
    """
    Split markdown file into ~CHUNK_WORDS chunks, each carrying metadata.
    Yields (text, meta) tuples where meta = {episode, guest, title, youtube, ts, file, kind, text}.
    Preserves timestamps from (HH:MM:SS) prefixes.
    """
    with open(filepath, encoding="utf-8") as f:
        content = f.read()

    # Remove frontmatter
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            content = parts[2]

    # Split into chunks
    words = content.split()
    for i in range(0, len(words), CHUNK_WORDS):
        chunk_words = words[i:i + CHUNK_WORDS]
        chunk_text = " ".join(chunk_words)

        # Extract timestamp from chunk if present
        ts = "00:00:00"
        ts_match = re.search(r"\((\d{2}):(\d{2}):(\d{2})\)", chunk_text)
        if ts_match:
            ts = f"{ts_match.group(1)}:{ts_match.group(2)}:{ts_match.group(3)}"

        meta = dict(
            episode=frontmatter.get("episode", ""),
            guest=frontmatter.get("guest", ""),
            title=frontmatter.get("title", ""),
            youtube=frontmatter.get("youtube", ""),
            ts=ts,
            file=os.path.basename(filepath),
            kind=frontmatter.get("kind", ""),
            text=chunk_text[:900]
        )
        yield chunk_text, meta


def build(root):
    """
    Build or refresh index from .md files in root directory.
    Incremental: skips files already in index.
    """
    os.makedirs(root, exist_ok=True)
    index_path = os.path.join(root, "index.npy")
    meta_path = os.path.join(root, "index_meta.json")

    # Load existing index if present
    existing_emb = None
    existing_meta = []
    existing_files = set()
    if os.path.exists(index_path) and os.path.exists(meta_path):
        existing_emb = np.load(index_path)
        with open(meta_path, encoding="utf-8") as f:
            existing_meta = json.load(f)
        existing_files = set(m.get("file") for m in existing_meta)

    # Find new .md files
    fm_by_file = {}
    new_chunks = []
    new_meta = []
    for fn in sorted(os.listdir(root)):
        if not fn.endswith(".md") or fn in ("README.md", "GUIDE.md"):
            continue
        fp = os.path.join(root, fn)

        # Parse frontmatter (for every file: already-indexed ones get their labels refreshed below)
        try:
            with open(fp, encoding="utf-8") as f:
                content = f.read()
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 2:
                    fm_str = parts[1]
                    fm = {}
                    for line in fm_str.split("\n"):
                        if ":" in line:
                            k, v = line.split(":", 1)
                            fm[k.strip()] = v.strip().strip('"')
            else:
                fm = {}
        except Exception as e:
            print(f"  [SKIP] {fn}: {e}", file=sys.stderr)
            continue
        fm_by_file[fn] = fm
        if fn in existing_files:
            continue

        for chunk_text, meta in chunk_file(fp, fm):
            new_chunks.append(chunk_text)
            new_meta.append(meta)

    if new_chunks:
        new_emb = embed(new_chunks)
        print(f"Embedded {len(new_chunks)} new chunks from {len(set(m['file'] for m in new_meta))} files")
        # Merge with existing
        if existing_emb is not None:
            combined_emb = np.vstack([existing_emb, new_emb])
            combined_meta = existing_meta + new_meta
        else:
            combined_emb = new_emb
            combined_meta = new_meta
    else:
        combined_emb = existing_emb
        combined_meta = existing_meta
        if combined_emb is None:
            print("No .md files found; nothing to index.")
            return

    # Episode numbers follow air date, so adding an older episode renumbers later ones;
    # and repair_guests.py can fix guests. Keep stored labels in step with the files.
    for m in combined_meta:
        fm = fm_by_file.get(m.get("file"))
        if fm:
            for k in ("episode", "guest", "title"):
                m[k] = fm.get(k, m.get(k, ""))

    np.save(index_path, combined_emb)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(combined_meta, f, indent=2, ensure_ascii=False)
    print(f"Index: {combined_emb.shape[0]} chunks, {combined_emb.shape[1]} dims")


def seconds(ts):
    try:
        parts = ts.split(":")
        if len(parts) == 3:
            h, m, s = (int(x) for x in parts)
        else:
            h, m, s = 0, int(parts[0]), int(parts[1])
        return h * 3600 + m * 60 + s
    except Exception:
        return 0


def link(youtube, ts):
    v = re.search(r"v=([\w-]+)", youtube or "")
    if v:
        return f"https://youtube.com/watch?v={v.group(1)}&t={seconds(ts)}s"
    return youtube or ""


def search(q, k, root):
    """Search the index and return top-k results as JSON."""
    index_path = os.path.join(root, "index.npy")
    meta_path = os.path.join(root, "index_meta.json")

    if not (os.path.exists(index_path) and os.path.exists(meta_path)):
        print(json.dumps({
            "error": "no_index",
            "corpus": root,
            "message": "No index found. Run 'python ask_huberman.py build' first."
        }, indent=2))
        return

    emb = np.load(index_path)
    with open(meta_path, encoding="utf-8") as f:
        meta = json.load(f)

    qv = embed([q])[0]
    scores = emb @ qv
    order = np.argsort(-scores)[:k]

    hits = []
    for i in order:
        m = meta[int(i)]
        hits.append({
            "episode": m.get("episode", ""),
            "guest": m.get("guest", ""),
            "title": m.get("title", ""),
            "timestamp": m.get("ts", "00:00:00"),
            "score": round(float(scores[int(i)]), 3),
            "link": link(m.get("youtube", ""), m.get("ts", "00:00:00")),
            "text": m.get("text", "")[:900]
        })

    print(json.dumps({
        "query": q,
        "count": len(hits),
        "hits": hits
    }, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = ap.add_subparsers(dest="cmd")

    build_p = subparsers.add_parser("build", help="build index from .md files")
    build_p.add_argument("--corpus", default=None, help="corpus directory")

    query_p = subparsers.add_parser("query", help="search the index")
    query_p.add_argument("question", nargs="+")
    query_p.add_argument("-k", type=int, default=8, help="results to return")
    query_p.add_argument("--corpus", default=None, help="corpus directory")

    args = ap.parse_args()
    root = corpus_dir(args.corpus if hasattr(args, 'corpus') else None)

    if args.cmd == "build":
        build(root)
    elif args.cmd == "query":
        q = " ".join(args.question)
        search(q, args.k, root)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
