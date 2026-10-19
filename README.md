# Huberman Lab Atlas

![Huberman Lab Atlas](assets/banner.png)

**Ask the Huberman Lab Podcast anything: a private, offline search engine and knowledge graph that runs on your own machine.**

Every episode is split into short timestamped passages and indexed by meaning. Ask a question in plain language and you get the exact passages back, grouped by episode, each with a link that opens the video at the second it was said. Runs entirely locally: no account, no cloud, no telemetry.

Not affiliated with or endorsed by Andrew Huberman, Huberman Lab or Scicomm Media. Educational tool only, not medical advice.

**New here?** Read the [step-by-step guide](GUIDE.md).

**Try it online:** [the playground](https://amircode2050.github.io/huberman-lab-atlas/) runs in your browser with no install. It browses every topic, the map, the library and the toolkit, and searches episode titles, guests and chapter headings. For full-transcript search by meaning, run the Atlas on your own machine.

## A look around

| | |
|---|---|
| ![Ask](assets/ask.jpg)<br>**Ask**: plain-language questions, exact passages | ![Protocol cues](assets/protocol-cues.jpg)<br>**Protocol cues**: the numbers, pulled out |
| ![Topics](assets/topics.jpg)<br>**Topics**: twelve themes found in the transcripts | ![Map](assets/map.jpg)<br>**Map**: every episode, placed by what it discusses |
| ![Toolkit](assets/toolkit.jpg)<br>**Toolkit**: tools, compounds and brain regions | ![Episode](assets/episode.jpg)<br>**Episode page**: topic mix, tools, similar episodes |

More in the [guide](GUIDE.md).

## Install and run

You need Python 3.10 or newer.

```bash
pip install -r requirements.txt
python scrape_huberman.py        # fetch captions and episode metadata (resumable)
python ask_huberman.py build     # embed the transcripts
python build_graph.py            # topics, guests, tools, similarity graph
python build_map.py              # 2D layout for the Map tab
python enrich_frontmatter.py     # optional: topics and protocols in each file
python gen_graph_notes.py        # optional: linked notes for Obsidian
python huberman_agent.py         # then open http://localhost:8766
```

## Add new episodes

When the show publishes new episodes, run one command:

```bash
python update.py
```

It fetches only what is new, numbers it, embeds only the new files, rebuilds the graph and the map, and refreshes the notes. Then restart `huberman_agent.py`. Existing episode numbers never change; new ones continue from the last (H423 and on).

Scraping is rate limited by YouTube. If it stops partway, wait a while and run the same command again: it resumes where it left off. 

Windows users can double-click `run_agent.bat`; macOS and Linux can use `run_agent.sh`. `python build_exe.py` makes a single-file Windows build in `dist/`; move it into this folder (next to `index.npy` and `graph.json`) before running it, because it reads your data from wherever the exe sits.

## What is in the app

**Ask.** Type a question the way you would say it out loud. You get:

- **What the transcripts say**: the three closest sentences, quoted exactly (never rewritten), each with its episode and timestamp.
- **Protocol cues**: lines that give an instruction with a number (for example "10 minute", "250 mg"). Anything involving a supplement, drug or hormone carries a physician reminder. Always read the full passage before acting.
- **Passages**: up to 20, best match first, grouped by episode so a single episode never appears twice. Inside an episode the passages follow the order of the video. The match bar shows similarity to your question (0 to 1); under 0.3 usually means the show says little about it.
- Searching for light, sleep or morning topics warms the accent colour.

**Topics.** The twelve topics the transcripts organise themselves into, with a photo, keywords and an episode count. Select one to see its closest episodes.

**Map.** Every episode as a dot, placed by meaning and coloured by main topic. After a search, your results are highlighted so you can see where in the show the answers live. Switch to **Guests** to see who bridges which topics. Hover for titles, select to open.

**Library.** All episodes in one filterable list (by title, guest, format or topic), with a one-square-per-week strip showing how the show has been published since 2021. Interview, Essentials, AMA and guest series are marked.

**Toolkit.** A bubble map of tools, compounds, neurochemicals, hormones and brain regions, sized by how many episodes discuss them. Below it, a grid of what is discussed together; select a cell to see those episodes. Each tool opens with a chart of mentions per year.

**Episode page.** Select any episode anywhere to see its topic mix, the tools it discusses, similar episodes, and a chapter list that jumps to the right moment in the video.

**Command palette.** Press `Ctrl K` (or `Cmd K`) to jump to any episode, guest, topic or tool. Press `/` to focus the search box.

A light/dark switch sits in the header.

## What is in the corpus

- Source: YouTube captions plus the open episode metadata on the show's site (title, date, guest, chapter headings). The paywalled transcript on the website is never used.
- The site lists 439 episodes. This release maps 422 of them; `python update.py` adds 11 more whose captions are labelled US English, for 433 in all. The last 6 have no English captions or the video is no longer available.
- **Solo episodes by Andrew Huberman are included**: 169 of the 422 (91 standard episodes, 59 Essentials and 19 AMAs). The other 253 feature a guest. Captions carry no speaker labels, so passages from interviews are not attributed to a specific speaker.
- Episodes are numbered H001 to H422 in publication order.

## How the topic count was chosen

`python build_graph.py --select-k` clusters the non-Essentials chunks at several K and reports silhouette, seed-to-seed stability and cluster-size shares. The rule: among K values whose largest cluster is at most 15% and smallest at least 3% of chunks, take the one with the highest stability. That gives K = 12 (`N_TOPICS` in `build_graph.py`). Silhouette is low at every K because the material is a continuum, so read topics as neighbourhoods rather than hard categories. Essentials episodes are recaps, so they are left out of the clustering and assigned to the nearest topic afterwards. The AMA topic is a format, so it is kept only on AMA episodes. Tool and compound counts only include episodes that mention them at least three times, which filters out sponsor reads.

## Use it from Claude

The companion Huberman Lab Skill adds the same search to Claude Code and Claude, with two rules built in: never fabricate a quote, and always treat protocols as health information, not medical advice. To use it, place the `huberman-lab-skill` folder in your Claude skills directory, point `HUBERMAN_CORPUS` at the folder where you built this corpus, and ask Claude a question with `/huberman-lab`.

## Files

| File | Purpose |
|------|---------|
| `scrape_huberman.py` | Fetch captions and metadata, write one `.md` per episode |
| `ask_huberman.py` | Build and query the embedding index |
| `build_graph.py` | Topic clustering, guests, tools and similarity graph |
| `build_map.py` | 2D episode layout for the Map tab |
| `gazetteer.json` | Curated list of compounds, hormones, brain regions and protocols |
| `topics.json`, `graph.json`, `map.json` | Topic labels, the graph and the map (no transcript text) |
| `topic_centroids.npy` | The 12 topic centres, so topics keep their names when new episodes are added |
| `enrich_frontmatter.py`, `gen_graph_notes.py` | Obsidian output |
| `huberman_agent.py`, `static/` | Local web app |
| `update.py` | One command to add new episodes |
| `build_site.py`, `docs/`, `playground.js` | The static playground served by GitHub Pages (run `python build_site.py` after a rebuild) |
| `obsidian/` | Ready-made Obsidian Base for the episode notes |
| `build_exe.py` | Optional single-file Windows build |

## What is not in this repository

Transcripts, the embedding index and its metadata. They contain verbatim copyrighted text, so you build them yourself with the steps above.

## Credits

Interface design uses the Black theme of the [Lantern design system](https://github.com/Amircode2050/lantern-design-system) (jet near-black ground, one gold light). Interface photography from Unsplash (free licence). Typefaces Space Grotesk, Inter and JetBrains Mono (SIL Open Font License).

## License

Apache-2.0 for the code (see `LICENSE` and `NOTICE`). The transcripts belong to their respective rights holders.

If you build on this, a mention of the Huberman Lab Atlas with a link to this repository is appreciated.
