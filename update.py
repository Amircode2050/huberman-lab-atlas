#!/usr/bin/env python3
"""
update.py - add newly published episodes in one command.

Runs, in order: scrape new episodes, number them, embed only the new files,
rebuild the graph and the map, refresh the episode frontmatter. Then restart
the app. If YouTube rate-limits the scrape, wait and run this again; it
resumes where it stopped.

    python update.py
"""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STEPS = ["scrape_huberman.py", "assign_episode_numbers.py", "ask_huberman.py build",
         "build_graph.py", "build_map.py", "enrich_frontmatter.py", "gen_graph_notes.py"]

for step in STEPS:
    print(f"\n== {step}")
    r = subprocess.run([sys.executable, *step.split()], cwd=HERE)
    if r.returncode:
        sys.exit(f"Stopped at {step}. Fix it or wait, then run update.py again.")
print("\nDone. Restart huberman_agent.py to see the new episodes.")
