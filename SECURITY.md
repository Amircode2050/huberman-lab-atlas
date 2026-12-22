# Security

## Reporting a problem

Please do not post security problems in a public issue. Report them privately on
GitHub: open the repository's **Security** tab and choose **Report a
vulnerability**, or use
[this form](https://github.com/Amircode2050/huberman-lab-atlas/security/advisories/new).
Fixes are made on the latest version only.

## The app on your machine

- **Local only.** The server listens on `127.0.0.1` (port 8766 unless you pass
  `--port`). It refuses any request whose `Host`, or `Origin` when one is sent,
  is not that local address, so other websites open in your browser cannot
  query it.
- **Read only.** It answers `GET` requests and serves files only from its
  `static` folder.
- **Data shown as text.** Titles, names and passages are escaped before they are
  displayed, and links open only if they start with `http://` or `https://`.
- **No visit counting.** The local page loads no third-party script.

## When it uses the network

- **First use:** the search model (`all-MiniLM-L6-v2`) is downloaded once by the
  `fastembed` library and kept in its cache folder. Questions are then answered
  on your machine and are not sent anywhere.
- **Updating the library of episodes:** `scrape_huberman.py`, which `update.py`
  runs, fetches pages from hubermanlab.com and captions from YouTube.
- **Opening a video link** takes you to YouTube.

## The hosted playground

The playground page counts visits with Cloudflare Web Analytics and Umami, and
says so in its footer. Its Content Security Policy limits scripts to the page's
own and those two services. Searches there run in your browser, over episode
titles, guests and chapter headings.

## Out of scope

Running the server on a shared or public host. It has no accounts or passwords
and is not designed for that.
