#!/usr/bin/env python3
"""
repair_guests.py - re-derive guest / solo / series in existing episode files.

The first scrape only recognised guests that have a /guests/ profile page on
hubermanlab.com, which only newer episodes do. Everything else was written as
solo with no series. This pass fixes those files from the title already in
their frontmatter (no network, no YouTube), using the same guest_from_title()
the scraper now uses. Only the guest/solo/series lines are rewritten; the
transcript body is never touched. Idempotent.

    python repair_guests.py --dry-run     # list changes, write nothing
    python repair_guests.py               # apply
"""
import argparse, glob, os, sys

from scrape_huberman import guest_from_title, normalize_guest

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))


def field(lines, key):
    for l in lines:
        if l.startswith(key + ":"):
            return l.split(":", 1)[1].strip().strip('"')
    return ""


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    changed = 0
    for fp in sorted(glob.glob(os.path.join(HERE, "*.md"))):
        if os.path.basename(fp) in ("README.md", "GUIDE.md"):
            continue
        text = open(fp, encoding="utf-8").read()
        if not text.startswith("---"):
            continue
        _, fm, rest = text.split("---", 2)
        lines = fm.split("\n")
        title, kind = field(lines, "title"), field(lines, "kind")
        guest = normalize_guest(field(lines, "guest")) or guest_from_title(title)
        new = {"guest": f'"{guest}"',
               "solo": "false" if guest else "true",
               "series": f'"{guest}"' if kind == "guest-series" and guest else '""'}
        out = [f"{l.split(':', 1)[0]}: {new[l.split(':', 1)[0]]}"
               if l.split(":", 1)[0] in new and ":" in l else l for l in lines]
        if out == lines:
            continue
        changed += 1
        if a.dry_run:
            print(f"{kind:12} {guest or '(solo)':28} <- {title[:70]}")
        else:
            open(fp, "w", encoding="utf-8").write("---" + "\n".join(out) + "---" + rest)
    print(f"\n{'Would change' if a.dry_run else 'Changed'} {changed} files")


if __name__ == "__main__":
    main()
