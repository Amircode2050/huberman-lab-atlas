#!/usr/bin/env python3
"""
scrape_huberman.py - Build/refresh a local Markdown corpus of Huberman Lab
Podcast episodes.

Source: hubermanlab.com (metadata only), YouTube auto-captions for transcript
body. One .md file per episode, resumable via .scraped.json manifest.

CRITICAL: Do NOT scrape the paywalled transcripts at hubermanlab.com/episode/{slug}.
The transcript-gate div contains full text gated by premium membership, taking
it is paywall circumvention. Never add --premium, --auth, or cookie handling.
This constraint holds even if extraction is trivial.

Usage:
    python scrape_huberman.py               # scrape all not-yet-saved episodes
    python scrape_huberman.py --update      # same thing (alias); run later for new eps
    python scrape_huberman.py --limit 3     # first 3 new episodes (testing)
    python scrape_huberman.py --only 1 2    # specific episode numbers
    python scrape_huberman.py --force       # re-fetch even if already saved
"""
import argparse, json, os, re, sys, time, xml.etree.ElementTree as ET
import html as _html
import requests
from bs4 import BeautifulSoup

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = HERE
MANIFEST = os.path.join(HERE, ".scraped.json")
ERRORS = os.path.join(HERE, "errors.json")
SITEMAP_URL = "https://www.hubermanlab.com/sitemap.xml"
BASE = "https://www.hubermanlab.com/"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
SLEEP = 0.5


def fetch(url):
    r = requests.get(url, headers=UA, timeout=45)
    r.encoding = "utf-8"
    if r.status_code == 404:
        raise RuntimeError(f"404 / page not found: {url}")
    return r


def hms(seconds):
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def sanitize(name):
    name = name.replace("–", "-").replace(", ", "-")
    name = re.sub(r'[\\/:*?"<>|#^\[\]]', "", name)  # also Obsidian link-reserved chars
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name


def enumerate_episodes():
    """Return {slug: {slug, url}} from sitemap.xml.

    hubermanlab.com slugs are descriptive, never numbered (unlike lexfridman.com) -
    episode numbers don't exist on this site at all. assign_episode_numbers.py
    assigns a local H-sequence by air date after scraping.
    """
    r = fetch(SITEMAP_URL)
    root = ET.fromstring(r.text)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    eps = {}
    for url_elem in root.findall("sm:url", ns):
        loc = url_elem.findtext("sm:loc", default="", namespaces=ns)
        if "/episode/" in loc:
            m = re.search(r"hubermanlab\.com/episode/([a-z0-9-]+)", loc)
            if m:
                slug = m.group(1)
                eps[slug] = {"slug": slug, "url": loc}
    return eps


def _youtube_from(html):
    """hubermanlab.com embeds the video as a youtu.be short link inside an
    inline <script> block (`youtube: 'https://youtu.be/ID'`), not as a
    youtube.com/watch?v= URL like lexfridman.com does."""
    # The episode's own player declares the id (`let youtubeID = '...'`). Trust it,
    # even when empty (no video): show-notes links to unrelated YouTube clips
    # would otherwise be mistaken for the episode, giving a 1-minute transcript.
    m = re.search(r"youtubeID\s*=\s*['\"]([^'\"]*)['\"]", html)
    if m:
        vid = m.group(1)
    else:
        m = (re.search(r"youtu\.be/([\w-]+)", html)
             or re.search(r"youtube\.com/watch\?v=([\w-]+)", html))
        vid = m.group(1) if m else ""
    return (f"https://youtube.com/watch?v={vid}", vid) if vid else ("", "")


def _date_from(html):
    """Publish date lives only in the page's JSON-LD schema block as
    datePublished, not in an article:published_time meta tag."""
    m = re.search(r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})', html)
    return m.group(1) if m else ""


def _guest_from(html):
    """Guest name/slug from the JSON-LD Person entry linked to /guests/{slug}.
    Absent entirely on solo episodes."""
    m = re.search(r'"name"\s*:\s*"([^"]+)",\s*"url"\s*:\s*"https://www\.hubermanlab\.com/guests/([a-z0-9-]+)"', html)
    return m.group(1) if m else ""


_HONORIFIC = re.compile(r"^(?:Dr|Prof|Professor)\.?\s+", re.I)
_PARTICLES = {"de", "van", "von", "del", "da", "la", "le"}
_NOT_GUEST_SUFFIX = {"huberman lab", "huberman lab essentials", "huberman lab podcast"}
_GUEST_ALIASES = {"Matt Walker": "Matthew Walker"}
_TOPIC_WORDS = {"toolkit", "toolkits", "protocol", "protocols", "essentials", "ama"}
_TITLE_GUESTS = {
    "Journal Club with Dr. Peter Attia": "Peter Attia",
    "U.S. Surgeon General Dr. Vivek Murthy": "Vivek Murthy",
    "Mark Zuckerberg & Dr. Priscilla Chan": "Mark Zuckerberg & Priscilla Chan",
}


def normalize_guest(name):
    name = _html.unescape(name)
    name = _HONORIFIC.sub("", name.strip())
    return _GUEST_ALIASES.get(name, name)


def _person_like(s):
    toks = s.split()
    if not 2 <= len(toks) <= 4 or any(c in s for c in "&?!,"):
        return False
    return all(t[0].isupper() or t.lower() in _PARTICLES for t in toks)


def guest_from_title(title):
    """Guest name from the title, for episodes whose page has no /guests/
    profile (only newer episodes do; older pages carry no guest in their
    structured data at all). Title conventions: "Dr. Name: Topic",
    "Name: Topic" and "Topic | Name". A bare "Name: Topic" looks identical to
    "Fitness Toolkit: ...", so words that mark topic titles are rejected."""
    t = re.sub(r"^Guest Series\s*\|\s*", "", title.strip())
    t = re.sub(r"^Essentials:\s*", "", t)
    for prefix, name in _TITLE_GUESTS.items():
        if t.startswith(prefix):
            return name
    head, sep, _ = t.partition(":")
    bare = _HONORIFIC.sub("", head)
    if sep and _person_like(bare) and not _TOPIC_WORDS & {w.lower() for w in bare.split()}:
        return normalize_guest(head)
    if "|" in t:
        tail = t.rsplit("|", 1)[1].strip()
        if tail.lower() not in _NOT_GUEST_SUFFIX and _person_like(_HONORIFIC.sub("", tail)):
            return normalize_guest(tail)
    return ""


def _chapters_from(html):
    """Chapter headings live in the Timestamps tab pane
    (#timestamps-section), as <li><a>HH:MM:SS</a> Title</li>. The Show Notes
    tab has an identically-shaped chapter-link list higher up the page, so
    anchor on the #timestamps-section id rather than the first <ul> found."""
    chapters = {}
    m = re.search(r'id="timestamps-section".*?</ul>', html, re.S)
    if not m:
        return chapters
    block = m.group(0)
    for li in re.finditer(r'>(\d{1,2}):(\d{2}):(\d{2})</a>\s*([^<]+)', block):
        h, mn, s, label = li.groups()
        ts_sec = int(h) * 3600 + int(mn) * 60 + int(s)
        chapters[ts_sec] = _html.unescape(label.strip())
    return chapters


def classify_kind(title):
    """Classify episode by title pattern (verified against live site, not guessed)."""
    if title.startswith("Essentials:"):
        return "essentials"
    if title.startswith("AMA #"):
        return "ama"
    if title.startswith("Guest Series"):
        return "guest-series"
    if "LIVE EVENT Q&A" in title or "live event" in title.lower():
        return "live"
    return "standard"


def classify_solo(guest):
    """True if guest field indicates a solo episode."""
    return guest.strip() == "" or guest.strip().lower() == "solo"


def extract_series(title, guest):
    """Series name for guest-series episodes.

    hubermanlab.com titles never carry a "(Part N)" marker (unlike the pattern
    the spec anticipated) - multi-episode runs are only distinguished by the
    "Guest Series |" title prefix. Group by the JSON-LD guest name, not a
    title regex: the site itself is inconsistent about guest name formatting
    in titles ("Matt Walker" vs "Matthew Walker" across episodes) but the
    JSON-LD guest field is not.
    """
    return guest.strip() if guest.strip() else ""


def parse_huberman_episode(slug):
    """
    Fetch episode metadata from hubermanlab.com/episode/{slug}.
    Extract: title, guest, date, YouTube URL, chapter headings with timestamps.
    """
    url = BASE + "episode/" + slug
    r = fetch(url)
    soup = BeautifulSoup(r.text, "lxml")

    # Title
    title_tag = soup.find("h1")
    title = title_tag.get_text(strip=True) if title_tag else ""

    # Guest: JSON-LD /guests/ profile (newer eps only), else parsed from the title
    guest = normalize_guest(_guest_from(r.text)) or guest_from_title(title)

    # Date: JSON-LD datePublished
    date = _date_from(r.text)

    # YouTube URL: youtu.be short link embedded in an inline <script>
    yt_url, yt_id = _youtube_from(r.text)
    if not yt_url:
        raise RuntimeError(f"no youtube link found on {url}")

    # Chapter headings: #timestamps-section tab pane
    chapters = _chapters_from(r.text)

    return {
        "title": title,
        "guest": guest,
        "date": date,
        "yt_url": yt_url,
        "yt_id": yt_id,
        "chapters": chapters,
        "slug": slug,
        "url": url,
    }


def parse_youtube_captions(yt_id, chapters=None):
    """
    Fetch YouTube captions via youtube-transcript-api.
    Group into ~30s paragraphs, each prefixed (HH:MM:SS).
    Overlay chapter headings as markdown.
    """
    from youtube_transcript_api import YouTubeTranscriptApi
    segs = list(YouTubeTranscriptApi().fetch(yt_id, languages=["en", "en-US", "en-GB"]))

    # Group captions into ~30s paragraphs
    body, buf, para_start = [], [], None
    for s in segs:
        if para_start is None:
            para_start = s.start
        buf.append(s.text.replace("\n", " ").strip())
        if s.start - para_start >= 30:
            ts_str = hms(para_start)
            para = f"({ts_str}) " + " ".join(buf)
            # Inject chapter heading if one exists near this timestamp
            if chapters:
                for ch_ts in sorted(chapters.keys()):
                    if abs(ch_ts - para_start) < 30:
                        para = f"\n## {chapters[ch_ts]}\n\n({ts_str}) " + " ".join(buf)
                        break
            body.append(para)
            buf, para_start = [], None
    if buf:
        para = f"({hms(para_start or 0)}) " + " ".join(buf)
        body.append(para)

    return "\n\n".join(body)


def render_md(ep, kind, solo, series, body):
    """Render markdown with Huberman-specific frontmatter."""
    title = ep["title"] or ""
    guest = ep.get("guest", "")
    fm = [
        "---",
        "episode:",
        f'guest: "{guest}"',
        f"solo: {str(solo).lower()}",
        f"kind: {kind}",
        f'series: "{series}"' if series else 'series: ""',
        f'title: "{title.replace(chr(34), chr(39))}"',
        f"date: {ep['date']}",
        f"youtube: {ep['yt_url']}",
        "source: youtube-captions",
        "tags: [podcast, huberman-lab]",
        "---",
        "",
        f"# {title}",
        "",
        "> Source: YouTube auto-captions (no speaker labels).\n",
    ]
    links = [
        "",
        "---",
        f"- YouTube: {ep['yt_url']}",
        f"- Episode page: {ep['url']}",
    ]
    return "\n".join(fm) + "\n" + body + "\n" + "\n".join(links) + "\n"


def make_filename(ep, kind):
    """Generate filename: YYYY-MM-DD - Kind - short title.

    hubermanlab.com publishes no episode numbers anywhere (unlike lexfridman.com).
    Date is fetched at scrape time and sorts correctly with no second pass;
    assign_episode_numbers.py later derives a local H-sequence from these dates.
    """
    date_str = ep.get("date") or "0000-00-00"
    title = sanitize(ep["title"])[:60]
    title = " ".join(title.split()[:4]).rstrip(",;:.- ")
    base = f"{date_str} - {kind} - {title}".strip(" -")
    return base[:120] + ".md"


def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--update", action="store_true", help="alias; incremental by default")
    ap.add_argument("--force", action="store_true", help="re-fetch already-saved")
    ap.add_argument("--limit", type=int, default=0, help="max new episodes to fetch")
    ap.add_argument("--only", nargs="*", default=None, help="specific episode slugs")
    args = ap.parse_args()

    manifest = load_json(MANIFEST, {})
    errors = load_json(ERRORS, {})
    os.makedirs(OUT_DIR, exist_ok=True)

    eps_dict = enumerate_episodes()
    eps = list(eps_dict.values())

    if args.only:
        want = set(args.only)
        eps = [e for e in eps if e["slug"] in want]

    if not args.only:
        print(f"Enumerated {len(eps)} episodes from sitemap.")

    stats = dict(fetched=0, skipped=0, failed=0)
    done = 0
    consecutive_blocked = 0

    for ep in eps:
        slug = ep["slug"]
        if not args.force and slug in manifest and \
                os.path.exists(os.path.join(OUT_DIR, manifest[slug])):
            stats["skipped"] += 1
            continue
        if args.limit and done >= args.limit:
            break

        try:
            meta = parse_huberman_episode(slug)
            body = parse_youtube_captions(meta["yt_id"], meta.get("chapters"))

            kind = classify_kind(meta["title"])
            solo = classify_solo(meta["guest"])
            series = extract_series(meta["title"], meta["guest"]) if kind == "guest-series" else ""

            md = render_md(meta, kind, solo, series, body)
            fn = make_filename(meta, kind)

            with open(os.path.join(OUT_DIR, fn), "w", encoding="utf-8") as f:
                f.write(md)

            manifest[slug] = fn
            errors.pop(slug, None)
            done += 1
            consecutive_blocked = 0
            print(f"  [{kind:10}] {meta.get('date', '?'):10} {slug:40} -> {fn}")

        except Exception as e:
            stats["failed"] += 1
            errors[slug] = f"{type(e).__name__}: {e}"
            print(f"  [FAIL] {slug}: {e}", file=sys.stderr)
            if type(e).__name__ == "IpBlocked":
                consecutive_blocked += 1
                if consecutive_blocked >= 5:
                    print("\nYouTube is rate-limiting this IP (5 consecutive "
                          "IpBlocked errors). Stopping early, re-run `python "
                          "scrape_huberman.py` later; it will resume from where "
                          "it left off.", file=sys.stderr)
                    break
            else:
                consecutive_blocked = 0
        finally:
            with open(MANIFEST, "w", encoding="utf-8") as f:
                json.dump(manifest, f, indent=2, ensure_ascii=False)
            with open(ERRORS, "w", encoding="utf-8") as f:
                json.dump(errors, f, indent=2, ensure_ascii=False)
            time.sleep(SLEEP)

    total = len(manifest)
    print(f"\nSummary: fetched={stats['fetched']}, skipped={stats['skipped']}, "
          f"failed={stats['failed']}, total_saved={total}")


if __name__ == "__main__":
    main()
