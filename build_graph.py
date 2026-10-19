#!/usr/bin/env python3
"""
build_graph.py - zero-token knowledge graph over Huberman Lab transcripts.

Derives everything from: embeddings (index.npy, pre-built), frontmatter (fresh),
and a curated term gazetteer (health/protocol/neurochemical/hormone/compound).

Usage:
    python build_graph.py                 # full build -> graph.json
    python build_graph.py --topics 30     # cluster count (default 30)
    python build_graph.py --update        # re-embed new .md, refresh graph
    python build_graph.py --inspect       # print clusters for sanity gate

NO spaCy NER, gazetteer is deterministic, fast, and correct for this domain.
"""
import argparse, glob, json, os, re, sys
from collections import defaultdict, Counter
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EMB_PATH = os.path.join(HERE, "index.npy")
META_PATH = os.path.join(HERE, "index_meta.json")
GRAPH_PATH = os.path.join(HERE, "graph.json")
TOPICS_PATH = os.path.join(HERE, "topics.json")
CENT_PATH = os.path.join(HERE, "topic_centroids.npy")
GAZ_PATH = os.path.join(HERE, "gazetteer.json")

N_TOPICS = 12  # chosen by --select-k: best seed-stability among balanced K (see README)
SIM_TOPK = 6
SIM_MIN = 0.55
TOPICS_PER_EP = 3
ENTITY_MIN_MENTIONS = 3
ENTITY_MIN_EPISODES = 3

# Sponsor vocabulary noise (long, near-identical ad reads) plus the show's own
# recurring self-promotion outro ("follow me on social media... Instagram,
# Twitter, LinkedIn... subscribe to our Neural Network newsletter..."), which
# appears on nearly every episode and is textually similar enough across
# episodes to form its own noise cluster. Keyword filtering only ever checks
# individual space-split words against this set (see cluster_keywords), so
# every entry here must be a single word - a multi-word phrase is dead weight.
SPONSORS = {
    "ag1", "athletic", "greens", "eight", "sleep8", "element", "levels",
    "momentous", "helix", "waking", "roka", "inside", "tracker", "function",
    "protein", "supplement", "supplements", "sponsor", "sponsors", "promo",
    "code", "discount", "purchase", "visit",
    "dusk", "mattress", "lux", "delighted", "sponsoring",
    # recurring self-promotion outro
    "instagram", "twitter", "linkedin", "facebook", "threads", "platforms",
    "platform", "subscribe", "subscribed", "subscribing", "newsletter",
    "protocolsbook", "livemomentous", "hubermanlab", "zerocost", "spotify",
    "handles", "channels", "channel", "comment", "comments", "review",
    "reviews", "vendors", "presale", "toolkits", "toolkit", "pdfs", "pdf",
}

FILLER = set("""
like yeah know think really kind sort mean actually gonna lot thing things way
going get got just right okay yes well one two first time people world life
question talk conversation podcast andrew huberman support episode said say
says saying said good great big small new old make makes made take takes come
comes goes went look looks looking want wants need needs try tried trying use
used using thats theres youre its im dont doesnt didnt cant wont isnt arent
maybe probably basically obviously certainly definitely absolutely exactly
interesting amazing incredible beautiful love loved crazy funny guess suppose
let lets sure course anyway thank thanks welcome hello everybody guys man oh ah
uh um hmm wow okay ok yep nope stuff bit little much many lots able far away
back down up out off over again still even though because however therefore
fucking fuck shit damn hell
""".split())


def read_frontmatter(content):
    """Parse YAML frontmatter, return {k: v} dict."""
    if not content.startswith("---"):
        return {}
    parts = content.split("---", 2)
    if len(parts) < 2:
        return {}
    fm = {}
    for line in parts[1].split("\n"):
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip().strip('"')
    return fm


def episode_meta():
    """Fresh frontmatter from .md files."""
    out = {}
    for p in sorted(glob.glob(os.path.join(HERE, "*.md"))):
        with open(p, encoding="utf-8") as f:
            fm = read_frontmatter(f.read(2000))
        if "episode" not in fm and "youtube" not in fm:
            continue
        base = os.path.basename(p)
        out[base] = dict(
            file=base,
            episode=fm.get("episode", "").strip(),
            guest=fm.get("guest", "").strip(),
            solo=fm.get("solo", "false").lower() == "true",
            kind=fm.get("kind", "standard").strip(),
            series=fm.get("series", "").strip(),
            title=fm.get("title", "").strip(),
            date=fm.get("date", "").strip(),
            youtube=fm.get("youtube", "").strip(),
        )
    return out


def load_index():
    if not (os.path.exists(EMB_PATH) and os.path.exists(META_PATH)):
        sys.exit("No index. Run: python ask_huberman.py build")
    vecs = np.load(EMB_PATH)
    meta = json.load(open(META_PATH, encoding="utf-8"))
    return vecs, meta


def load_gazetteer():
    """Load health/protocol/neurochemical/hormone/compound entities from JSON."""
    if os.path.exists(GAZ_PATH):
        return json.load(open(GAZ_PATH, encoding="utf-8"))
    # Seed gazetteer (minimal; user expands via --inspect)
    return {
        "neurochemical": ["dopamine", "serotonin", "cortisol", "acetylcholine",
                         "adenosine", "melatonin", "adrenaline", "epinephrine"],
        "hormone": ["testosterone", "estrogen", "thyroid", "growth hormone", "insulin"],
        "compound": ["magnesium threonate", "alpha-gpc", "creatine", "ashwagandha",
                    "tongkat ali", "NAD+"],
        "protocol": ["NSDR", "yoga nidra", "morning sunlight", "cold plunge",
                    "zone 2 cardio", "physiological sigh", "box breathing"],
        "anatomy": ["hippocampus", "prefrontal cortex", "vagus nerve",
                   "anterior midcingulate cortex", "hypothalamus", "amygdala"],
    }


def cluster_chunks(vecs, k, seed=0):
    """topics.json names topics by id, so ids must survive a rebuild. When the
    previous centres are saved, start from them: new episodes nudge the topics
    instead of reshuffling them. A fresh corpus (or a new k) clusters from scratch."""
    from sklearn.cluster import MiniBatchKMeans
    prev = np.load(CENT_PATH) if os.path.exists(CENT_PATH) else None
    if prev is not None and prev.shape == (k, vecs.shape[1]):
        km = MiniBatchKMeans(n_clusters=k, init=prev, n_init=1, random_state=seed,
                             batch_size=4096, max_iter=300)
    else:
        km = MiniBatchKMeans(n_clusters=k, random_state=seed, n_init=10,
                             batch_size=4096, max_iter=300)
    labels = km.fit_predict(vecs)
    np.save(CENT_PATH, km.cluster_centers_)
    return labels, km.cluster_centers_


def cluster_keywords(meta, labels, k, extra_stop=(), topn=12):
    """c-TF-IDF with sponsor + filler stoplist."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    docs = [[] for _ in range(k)]
    for m, lab in zip(meta, labels):
        docs[lab].append(m.get("text", ""))
    joined = [" ".join(d) for d in docs]
    vec = TfidfVectorizer(stop_words="english", max_features=60000,
                          ngram_range=(1, 2), min_df=2, sublinear_tf=True,
                          token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z\-]{2,}\b")
    X = vec.fit_transform(joined)
    terms = np.array(vec.get_feature_names_out())
    filler = FILLER | SPONSORS | set(extra_stop)
    out = []
    for i in range(k):
        row = X[i].toarray().ravel()
        order = np.argsort(-row)
        kws, seen = [], set()
        for j in order:
            t = terms[j]
            if row[j] <= 0:
                break
            words = t.split()
            if any(w in filler for w in words):
                continue
            if t in seen or len(t) < 3:
                continue
            if len(words) == 2 and all(w in seen for w in words):
                continue
            kws.append(t)
            seen.update(words)
            seen.add(t)
            if len(kws) >= topn:
                break
        out.append(kws)
    return out


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def compile_gazetteer(gaz):
    """Compile every term once. The "aliases" key maps variant -> canonical term
    and is not a term class: aliases are matched but counted under the canonical
    name, and a term that is itself an alias key is skipped so it never becomes
    a second node. Lookarounds instead of \\b so terms ending in '+' (NAD+) match.
    """
    aliases = gaz.get("aliases", {})
    alias_keys = {a.lower() for a in aliases}
    classes = {k: v for k, v in gaz.items() if k != "aliases"}
    canon = {t.lower(): (t, k) for k, terms in classes.items() for t in terms}

    def rx(term):
        return re.compile(r"(?<!\w)" + re.escape(term.lower()) + r"(?!\w)")

    pats = [(t, k, rx(t)) for k, terms in classes.items() for t in terms
            if t.lower() not in alias_keys]
    for alias, target in aliases.items():
        hit = canon.get(target.lower())
        if hit:
            pats.append((hit[0], hit[1], rx(alias)))
    return pats


def extract_entities_gazetteer(text, pats):
    """Count gazetteer matches in one episode. Returns [(entity, kind, count)]."""
    text_lower = text.lower()
    found = defaultdict(int)
    for name, kind, rx in pats:
        n = len(rx.findall(text_lower))
        if n:
            found[(name, kind)] += n
    return [(n, k, c) for (n, k), c in found.items()]


def essentials_mask(eps, meta, idx_by_file):
    """
    Mark chunks from Essentials episodes so they can be:
    1. Down-weighted in clustering (fit KMeans on non-Essentials, predict Essentials)
    2. Not appear as similar_to edges to their parent episodes
    Returns: set of chunk indices belonging to Essentials episodes.
    """
    essentials_chunks = set()
    for f in eps:
        if eps[f]["kind"] == "essentials":
            essentials_chunks.update(idx_by_file[f])
    return essentials_chunks


def build(k=N_TOPICS, do_entities=True):
    eps = episode_meta()
    vecs, meta = load_index()
    gaz = compile_gazetteer(load_gazetteer())
    print(f"Corpus: {len(eps)} episodes, {len(meta)} chunks.")

    # chunk -> episode (skip orphaned chunks)
    idx_by_file = defaultdict(list)
    for i, m in enumerate(meta):
        if m["file"] in eps:
            idx_by_file[m["file"]].append(i)
    missing = len(meta) - sum(len(v) for v in idx_by_file.values())
    if missing:
        gone = len({m["file"] for m in meta} - set(eps))
        sys.exit(f"Index is out of sync with the folder: {gone} indexed episodes "
                 f"({missing} chunks) have no .md file. Restore the files or "
                 f"delete index.npy/index_meta.json and rebuild the index; "
                 f"refusing to write a graph over part of the corpus.")

    # Essentials de-duplication: fit KMeans on non-Essentials only
    essentials_idx = essentials_mask(eps, meta, idx_by_file)
    non_essentials_idx = np.array([i for i in range(len(meta)) if i not in essentials_idx])
    if len(non_essentials_idx) > 0:
        print(f"Clustering {len(non_essentials_idx)} non-Essentials chunks into {k} topics...")
        labels_ne, centers = cluster_chunks(vecs[non_essentials_idx], k)
        # Assign Essentials chunks to nearest centroid
        labels = np.full(len(meta), -1, dtype=int)
        labels[non_essentials_idx] = labels_ne
        ess_sims = vecs[list(essentials_idx)] @ centers.T
        labels[list(essentials_idx)] = np.argmax(ess_sims, axis=1)
    else:
        labels, _ = cluster_chunks(vecs, k)

    # Keywords
    guest_tokens = {w.lower() for e in eps.values() for w in
                    re.findall(r"[A-Za-z][A-Za-z\-]{2,}", e["guest"])}
    kws = cluster_keywords(meta, labels, k, extra_stop=guest_tokens)

    # Episode -> topic shares
    files = sorted(idx_by_file)
    share = defaultdict(Counter)
    for f in files:
        for i in idx_by_file[f]:
            share[f][int(labels[i])] += 1

    # The cluster most concentrated in AMA chunks is a format ("AMA Q&A"), not
    # a subject: keep it only on AMA episodes.
    ama_n = Counter(int(labels[i]) for f in files if eps[f]["kind"] == "ama"
                    for i in idx_by_file[f])
    if ama_n:
        ama_c = max(ama_n, key=lambda c: ama_n[c] / max(1, int((labels == c).sum())))
        for f in files:
            if eps[f]["kind"] != "ama" and len(share[f]) > 1:
                share[f].pop(ama_c, None)

    # Episode centroids (for similarity)
    cent = np.zeros((len(files), vecs.shape[1]), dtype=np.float32)
    for r, f in enumerate(files):
        v = vecs[idx_by_file[f]].mean(axis=0)
        n = np.linalg.norm(v)
        cent[r] = v / n if n else v

    # Topic labels
    names = {}
    if os.path.exists(TOPICS_PATH):
        names = {int(kk): vv for kk, vv in
                 json.load(open(TOPICS_PATH, encoding="utf-8")).items()}

    def topic_label(c):
        return names.get(c) or f"Topic {c:02d}: {', '.join(kws[c][:3])}"

    # Build nodes and edges
    nodes, edges = [], []

    # Topic nodes
    for c in range(k):
        nodes.append(dict(id=f"topic:{c}", type="topic", label=topic_label(c),
                          keywords=kws[c], cluster=c,
                          size=int((labels == c).sum())))

    # Episode and guest nodes
    guests = defaultdict(list)
    series_set = set()
    for f in files:
        e = eps[f]
        nodes.append(dict(id=f"ep:{f}", type="episode", label=e["title"] or f,
                          **{kk: e[kk] for kk in
                             ("episode", "guest", "title", "date", "youtube", "kind")},
                          file=f))
        # Guest node only for non-solo episodes
        if not e["solo"] and e["guest"]:
            guests[e["guest"]].append(f)
        # Series tracking
        if e["series"]:
            series_set.add(e["series"])
        # Topic edges
        tot = sum(share[f].values()) or 1
        for c, n in share[f].most_common(TOPICS_PER_EP):
            edges.append(dict(source=f"ep:{f}", target=f"topic:{c}",
                              type="covers", weight=round(n / tot, 4)))

    # Series nodes
    series_eps = defaultdict(list)
    for f in files:
        if eps[f]["series"]:
            series_eps[eps[f]["series"]].append(f)
    for ser_name, ser_files in series_eps.items():
        nodes.append(dict(id=f"series:{slugify(ser_name)}", type="series",
                          label=ser_name, episodes=len(ser_files)))
        for f in ser_files:
            edges.append(dict(source=f"ep:{f}", target=f"series:{slugify(ser_name)}",
                              type="part_of", weight=1.0))

    # Guest nodes (only if not all solo)
    by_slug = defaultdict(list)
    for g, fs in guests.items():
        by_slug[slugify(g)].append((g, fs))
    for slug, variants in by_slug.items():
        label = Counter({g: len(fs) for g, fs in variants}).most_common(1)[0][0]
        fs = sorted({f for _, files in variants for f in files})
        nodes.append(dict(id=f"guest:{slug}", type="guest", label=label,
                          episodes=len(fs)))
        for f in fs:
            edges.append(dict(source=f"guest:{slug}", target=f"ep:{f}",
                              type="appears_in", weight=1.0))

    # Episode similarity (with Essentials de-duplication)
    sims = cent @ cent.T
    np.fill_diagonal(sims, -1.0)
    seen = set()
    for r, f in enumerate(files):
        for c2 in np.argsort(-sims[r])[:SIM_TOPK]:
            s = float(sims[r][c2])
            if s < SIM_MIN:
                break
            f2 = files[c2]
            # Suppress edge between Essentials and its parent (cosine ~0.85+)
            if (eps[f]["kind"] == "essentials" or eps[f2]["kind"] == "essentials") and s >= 0.85:
                continue
            a, b = sorted((f, f2))
            if (a, b) in seen:
                continue
            seen.add((a, b))
            edges.append(dict(source=f"ep:{a}", target=f"ep:{b}",
                              type="similar_to", weight=round(s, 4)))

    # Entity extraction (gazetteer-based)
    if do_entities:
        ep_texts = {}
        for f in files:
            ep_texts[f] = " ".join(meta[i].get("text", "") for i in idx_by_file[f])
        by_ent = defaultdict(list)
        for f, text in ep_texts.items():
            ents = extract_entities_gazetteer(text, gaz)
            for name, kind, cnt in ents:
                by_ent[slugify(name)].append((f, cnt, name, kind))
        kept = 0
        for slug, occ in by_ent.items():
            per_ep = defaultdict(int)
            for f, cnt, _, _ in occ:
                per_ep[f] += cnt
            # one or two hits is usually a sponsor read, not a discussion
            per_ep = {f: c for f, c in per_ep.items() if c >= ENTITY_MIN_MENTIONS}
            if len(per_ep) < ENTITY_MIN_EPISODES:
                continue
            label = Counter(n for _, _, n, _ in occ).most_common(1)[0][0]
            kind = Counter(l for _, _, _, l in occ).most_common(1)[0][0]
            eid = f"entity:{slug}"
            nodes.append(dict(id=eid, type="entity", label=label, kind=kind,
                              episodes=len(per_ep)))
            kept += 1
            for f, cnt in per_ep.items():
                edges.append(dict(source=f"ep:{f}", target=eid,
                                  type="mentions", weight=int(cnt)))
        print(f"Entities: {kept} kept (>= {ENTITY_MIN_EPISODES} episodes)")

    # Integrity checks
    ids = {n["id"] for n in nodes}
    dupes = [i for i, c in Counter(n["id"] for n in nodes).items() if c > 1]
    assert not dupes, f"{len(dupes)} duplicate node ids"
    bad = [e for e in edges if e["source"] not in ids or e["target"] not in ids]
    assert not bad, f"{len(bad)} edges reference missing nodes"
    orphans = [f for f in files
               if not any(e["source"] == f"ep:{f}" and e["type"] == "covers"
                          for e in edges)]
    assert not orphans, f"{len(orphans)} episodes have no topic"

    # Save
    graph = dict(nodes=nodes, edges=edges,
                 topics={str(c): dict(label=topic_label(c), keywords=kws[c],
                                      chunks=int((labels == c).sum()))
                         for c in range(k)},
                 stats=dict(episodes=len(files), chunks=int(vecs.shape[0]),
                            topics=k, nodes=len(nodes), edges=len(edges)))
    json.dump(graph, open(GRAPH_PATH, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({f: share[f].most_common(TOPICS_PER_EP) for f in files},
              open(os.path.join(HERE, ".ep_topics.json"), "w", encoding="utf-8"))
    print(f"\nGraph: {len(nodes)} nodes, {len(edges)} edges -> {GRAPH_PATH}")
    by_type = Counter(n["type"] for n in nodes)
    print("  nodes:", dict(by_type))
    print("  edges:", dict(Counter(e["type"] for e in edges)))


def inspect(n_show=5):
    """Sanity gate: read clusters before naming."""
    if not os.path.exists(GRAPH_PATH):
        print("Run: python build_graph.py (first)")
        return
    g = json.load(open(GRAPH_PATH, encoding="utf-8"))
    ep = {n["id"]: n for n in g["nodes"] if n["type"] == "episode"}
    top_eps = defaultdict(list)
    for e in g["edges"]:
        if e["type"] == "covers":
            top_eps[e["target"]].append((e["weight"], ep[e["source"]]))
    for c, t in sorted(g["topics"].items(), key=lambda x: -x[1]["chunks"]):
        rows = sorted(top_eps.get(f"topic:{c}", []), key=lambda x: -x[0])[:n_show]
        print(f"\n[{c}] {t['label']}   ({t['chunks']} chunks)")
        print("     kw:", ", ".join(t["keywords"][:8]))
        for w, e in rows:
            print(f"     - {w:.2f}  #{e['episode'] or '--':>4}  {e['guest'][:28]:28s} {e['title'][:44]}")


def select_k(ks=(8, 12, 16, 20, 25, 30, 40, 50, 60), seeds=(0, 1, 2)):
    """Choose the topic count from this corpus instead of guessing it.

    For each K, cluster the non-Essentials chunks with several seeds and report
    how well-separated the clusters are (cosine silhouette on a sample), how
    reproducible they are (mean adjusted Rand index between seeds), and how
    lopsided they are (largest / smallest cluster share). A good K is one where
    stability is still high and no cluster is a sliver or a giant; silhouette on
    sentence embeddings is low and drifts down as K grows, so read it as a
    tie-breaker, not as the answer. Only needs index.npy + index_meta.json.
    """
    from itertools import combinations
    from sklearn.cluster import MiniBatchKMeans
    from sklearn.metrics import adjusted_rand_score, silhouette_score
    vecs, meta = load_index()
    X = vecs[[i for i, m in enumerate(meta) if m.get("kind") != "essentials"]]
    sub = np.random.default_rng(0).choice(len(X), size=min(6000, len(X)), replace=False)
    print(f"{len(X)} non-Essentials chunks, seeds={list(seeds)}\n")
    print(f"{'K':>3}  {'silhouette':>10}  {'stability':>9}  {'smallest':>8}  {'largest':>7}")
    for k in ks:
        fits = [MiniBatchKMeans(n_clusters=k, random_state=s, n_init=3,
                                batch_size=4096, max_iter=200).fit(X).labels_
                for s in seeds]
        sil = silhouette_score(X[sub], fits[0][sub], metric="cosine")
        ari = np.mean([adjusted_rand_score(a, b) for a, b in combinations(fits, 2)])
        size = np.bincount(fits[0], minlength=k) / len(X)
        print(f"{k:>3}  {sil:>10.3f}  {ari:>9.3f}  {size.min():>8.1%}  {size.max():>7.1%}",
              flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--topics", type=int, default=N_TOPICS)
    ap.add_argument("--update", action="store_true")
    ap.add_argument("--inspect", action="store_true")
    ap.add_argument("--select-k", action="store_true",
                    help="sweep cluster counts and print quality per K")
    a = ap.parse_args()
    if a.select_k:
        select_k()
        return
    if a.inspect:
        inspect()
        return
    if a.update:
        import ask_huberman
        ask_huberman.build()
    build(k=a.topics)


if __name__ == "__main__":
    main()
