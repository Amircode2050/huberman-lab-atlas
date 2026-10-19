#!/usr/bin/env python3
"""
assign_episode_numbers.py - Assign a local H-sequence to episodes by air date.

hubermanlab.com publishes no episode numbers anywhere on the site (unlike
lexfridman.com, where "#416" etc. is right there in the title). scrape_huberman.py
therefore leaves the `episode:` frontmatter field blank and names files by date
instead. This script fills that field in after the fact: sort all episodes by
their `date` frontmatter, ascending, and assign H001, H002, ... in order.

This is an explicitly local, invented sequence - not an official numbering.
Re-running is idempotent: same corpus, same dates in, same numbers out.

Usage:
    python assign_episode_numbers.py              # write H-numbers into frontmatter
    python assign_episode_numbers.py --dry-run     # preview only
"""
import argparse, glob, os

HERE = os.path.dirname(os.path.abspath(__file__))


def read_frontmatter_and_rest(filepath):
    with open(filepath, encoding="utf-8") as f:
        content = f.read()
    if not content.startswith("---"):
        return None, None, content
    parts = content.split("---", 2)
    if len(parts) < 3:
        return None, None, content
    return parts[1], parts[2], content


def get_date(fm_str):
    for line in fm_str.split("\n"):
        if line.strip().startswith("date:"):
            return line.split(":", 1)[1].strip()
    return ""


def set_episode_field(fm_str, ep_id):
    lines = fm_str.split("\n")
    out = []
    found = False
    for line in lines:
        if line.strip().startswith("episode:"):
            out.append(f"episode: {ep_id}")
            found = True
        else:
            out.append(line)
    if not found:
        out.insert(0, f"episode: {ep_id}")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    files = []
    for fp in sorted(glob.glob(os.path.join(HERE, "*.md"))):
        if os.path.basename(fp) in ("README.md", "GUIDE.md"):
            continue
        fm_str, rest, content = read_frontmatter_and_rest(fp)
        if fm_str is None:
            continue
        date = get_date(fm_str)
        files.append((date, fp, fm_str, rest))

    # Sort by date ascending; undated episodes (rare - date extraction failed) sort last
    files.sort(key=lambda x: x[0] or "9999-99-99")

    for i, (date, fp, fm_str, rest) in enumerate(files, 1):
        ep_id = f"H{i:03d}"
        if a.dry_run:
            print(f"{ep_id}  {date or '(no date)':10}  {os.path.basename(fp)}")
            continue
        new_fm = set_episode_field(fm_str, ep_id)
        with open(fp, "w", encoding="utf-8") as f:
            f.write("---" + new_fm + "---" + rest)

    print(f"\n{'Would assign' if a.dry_run else 'Assigned'} numbers to {len(files)} episodes "
          f"(H001 .. H{len(files):03d})")
    undated = [fp for date, fp, _, _ in files if not date]
    if undated:
        print(f"WARNING: {len(undated)} episodes have no date and sorted last:")
        for fp in undated[:10]:
            print(f"  {os.path.basename(fp)}")


if __name__ == "__main__":
    main()
