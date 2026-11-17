# How to use the Huberman Lab Atlas

A walk through every screen, with the questions to try first. Two ways in:

- **The playground** (no install): https://amircode2050.github.io/huberman-lab-atlas/ browses the topics, the map, the library and the toolkit, and searches episode titles, guests and chapter headings.
- **The full Atlas** (on your machine): searches the words of every transcript by meaning. The steps are in the [README](README.md#install-and-run).

![The Ask screen](assets/ask.jpg)

## 1. Ask

Type a question the way you would think of finding a solution, then press Enter. Here are some good first questions you can try or model your questions around:

- How does morning sunlight affect sleep?
- What is the best way to use cold exposure?
- How do I improve focus without caffeine?
- What does zone 2 training do?
- How can I build a learning habit?

Describe the idea, not a keyword. "How light timing shifts the body clock" works better than "circadian".

### Reading the results

![Conversations grouped by episode](assets/ask-results.jpg)

- **Conversations**: up to 20, best match first. Conversations from the same episode are grouped under one heading and follow the order of the video, so an episode never appears twice.
- **Watch at 00:48:54**: opens the video at the second the conversation starts.
- **Match bar**: similarity to your question, from 0 to 1. Under 0.3 usually means the show says little about it.
- **Topic chips** under each title jump to that topic.
- Click an episode title to open its page (section 7).

### What the transcripts say, and Protocol cues

Above the conversations are two panels.

![Protocol cues](assets/protocol-cues.jpg)

- **What the transcripts say** quotes the three closest sentences exactly. Nothing is rewritten or summarised.
- **Protocol cues** pull out lines that give an instruction with a number, such as minutes, degrees or doses, with the quantity highlighted. Lines that mention a supplement, drug or hormone carry a reminder: health information, not medical advice. Read the full conversation before acting.

## 2. Topics

![Topics](assets/topics.jpg)

Twelve topics that the transcripts organise themselves into: Each tile shows its keywords and how many episodes belong to it. Select a tile to see the closest episodes, nearest first.

![A topic](assets/topic.jpg)

## 3. Map

![The map of every episode](assets/map.jpg)

Every episode is a dot, placed near the episodes that talk about similar things and coloured by topic. Use the legend to show one topic at a time, and hover a dot for its title. Searches you run in Ask light up their episodes on the map.

**Guests** mode shows who bridges which topics.

![Guests mode](assets/map-guests.jpg)

## 4. Library

![The library](assets/library.jpg)

Every episode in one list. The strip at the top shows one square per week, coloured by format (interview, essentials, AMA, guest series). Filter by title or guest, by format or by topic. Each row opens the episode.

## 5. Toolkit

![The toolkit](assets/toolkit.jpg)

Protocols, supplements, hormones, neurochemicals and brain regions, sized by how many episodes discuss them. Filter by type with the pills above the chart. Select a bubble to see where it is discussed and which years it peaked. Scroll down for the co-occurrence matrix: which tools are discussed together.

## 6. Search everything (Ctrl K)

![Search everything](assets/search-everything.jpg)

Press Ctrl K (Cmd K on a Mac) from anywhere to search episodes, guests, topics and tools at once.

## 7. The episode page

![An episode](assets/episode.jpg)

Open any episode to see its topic mix, the tools and compounds it discusses, the most similar episodes, and its chapters with timestamps.

## 8. Light and dark

![Light mode](assets/light-mode.jpg)

The button at the top right switches between dark and light.

## Add new episodes

```bash
python update.py
```

It fetches only what is new, embeds only the new files, rebuilds the graph and the map, and refreshes the notes. Restart the app afterwards.

## If something looks wrong

- **The page is blank or says the search did not run**: the local server is not running. Start `python huberman_agent.py` and reload.
- **Every result scores below 0.3**: the show probably says little about it. Rephrase it as the idea you are after.
- **Scraping stops partway**: YouTube rate limits it. Wait a while and run the same command again; it resumes where it left off.
- **The first search is slow**: the index warms up on first use. Later searches are fast.

Educational tool only, not medical advice. Not affiliated with Andrew Huberman or Huberman Lab.
