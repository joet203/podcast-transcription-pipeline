# Podcast Transcription Pipeline

Give it a podcast RSS feed and it downloads the episodes, transcribes them locally with
OpenAI Whisper, cuts the sponsor reads and the host's intro and outro boilerplate, and
writes clean paragraphed text into a browser reader. On the feed it was built for it
turned 4.8 hours of audio into 45,962 words across 389 paragraphs, and re-running the
whole corpus costs nothing because the model runs on your machine.

![The transcript reader, showing nine episodes transcribed by this pipeline](docs/screenshot.png)

## Run it

Needs Python 3 and `ffmpeg` (Whisper shells out to it). The first run downloads the
Whisper `base` weights, about 139 MB.

```bash
pip install -r requirements.txt

# 3 oldest episodes of the default feed, base model
python transcribe.py

# any feed, more episodes, a bigger model
python transcribe.py --feed "https://feeds.example.com/podcast" --limit 10 --model medium
```

Output lands in `~/podcast-transcripts` (override with `OUTPUT_DIR`): one `.txt` per
episode under `transcripts/`, the source MP3s under `audio/`, and a combined
`complete_transcripts.md`. `PODCAST_FEED_URL` sets the default feed if you'd rather not
pass `--feed` every time.

To read them, serve the repo root and open the page:

```bash
python3 -m http.server 8000   # then open http://localhost:8000
```

That gives you the two-pane dark reader in the screenshot: episode list on the left,
transcript on the right. It reads whatever is in `transcripts/` at page load, so
re-running the pipeline and refreshing is enough to pick up new episodes.

## How it works

**Feed parsing is deliberately forgiving.** Podcast hosts disagree about where the audio
URL lives. `get_episodes()` looks first in the entry's `links[]` for a `type` starting
`audio/`, then falls back to `enclosures[]`, and skips entries where neither turns up.
Across four feeds on four different hosts (Acast, NPR, Libsyn, and Changelog's own) that
resolves audio for 1,985 of 1,985 entries. It also walks the feed in reverse so episode 1
is episode 1, which matters because the numbered filenames are what order the reader.

**Ad removal is two passes, not one.** The first pass matches each Whisper segment
against 23 regexes covering sponsor names and the stock phrases that wrap a read
("wherever you get your podcasts", "use code audio", "additional terms apply"). Matching
alone leaves debris, because Whisper splits a sponsor read across several segments and
only some of them contain the trigger phrase. So a second pass expands each flagged
segment to its immediate neighbours when the gap between them is under 2 seconds, on the
theory that a continuous run of speech belongs to the same read. On a measured
28-minute episode that expansion caught 3 more segments on top of the 7 matched
directly. Separately, `find_content_bounds()` anchors on the host's fixed intro and outro
lines and trims everything outside them, which handles pre-roll and back-half
housekeeping that no sponsor keyword would catch. Together the two mechanisms dropped
1,086 of that episode's 5,071 transcribed words, about 21%.

**Paragraphs come from pauses and a word budget.** Whisper returns timestamped segments
a second or two long, which read as choppy fragments if you just concatenate them. The
pipeline starts a new paragraph when the gap between one segment's end and the next
one's start exceeds 0.8 seconds, which tracks where the speaker actually paused. Pauses
alone are not enough, because a fast talker can run several minutes without one, so a
150-word cap forces a break regardless. The cap is what does most of the work: across the
nine-episode corpus the median paragraph is 139 words, and dropping the cap collapses a
28-minute episode into 5 paragraphs of roughly 800 words each.

**Cost, honestly.** At current hosted rates ($0.006 per minute for OpenAI's transcription
models, checked September 2026) the 4.8-hour corpus above would have cost about $1.73 to
transcribe once. The dollars are not the point. The point is that tuning `AD_PATTERNS`
means re-transcribing to see the effect, and local inference makes that loop free and
offline instead of metered.

## Limitations

- **The filter lists are tuned to one podcast.** `AD_PATTERNS`, `INTRO_MARKERS` and
  `OUTRO_MARKERS` hardcode one show's sponsors and catchphrases. Point it at another feed
  and transcription still works, but nothing is filtered until you rewrite those three
  lists by hand. There is no learned or general ad detector here.
- **No segment cache.** Transcription is skipped only when the final `.txt` already
  exists, so changing a single ad pattern means re-running Whisper over the audio from
  scratch. Caching the raw segment JSON would make pattern tuning near-instant, and it is
  the first thing I would add.
- **The reader needs a directory-listing server.** It finds transcripts by fetching
  `transcripts/` and scraping `<a href>` tags out of the index page. `python3 -m
  http.server` emits those; most static hosts, Vercel and S3 included, do not, so the
  sidebar comes up empty when deployed. Writing a small `index.json` during the run would
  fix it.
- **Whisper accuracy is the accuracy you get.** The default `base` model mangles proper
  nouns and does no speaker diarization, so a two-person interview reads as one voice.
  Larger `--model` sizes help the words, not the speaker separation.
- **Serial and unsupervised.** Episodes run one at a time with no concurrency, no retry
  around the download, and no resume if it dies mid-run. CPU-only, the `base` model took
  42 seconds on a 6-minute episode, so a 56-episode back catalogue is still hours of wall
  time and a larger `--model` multiplies that.

The transcripts this produced were later reused as source material for a separate
book-chapter formatting experiment at [weird-work.vercel.app](https://weird-work.vercel.app).
That is a different codebase and none of it lives here.

## Tech stack

Python 3, [openai-whisper](https://github.com/openai/whisper) for local speech-to-text,
feedparser for RSS, requests for streaming downloads, ffmpeg for decoding. The reader is
one file of vanilla HTML, CSS and JS with no build step and no dependencies.
