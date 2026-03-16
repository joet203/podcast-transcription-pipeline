# Podcast Transcription Pipeline

End-to-end pipeline that downloads podcast episodes from any RSS feed, transcribes them locally with OpenAI Whisper, and serves them in a dark-themed transcript reader.

## Pipeline

```
RSS Feed URL
    |
    v
Download MP3s (streaming, cached)
    |
    v
Whisper (local, no API costs)
    |
    v
Ad/intro/outro filtering (regex patterns)
    |
    v
Paragraph reconstruction (1.5s gap detection)
    |
    v
.txt transcripts + combined .md
    |
    v
Browser reader (index.html)
```

## Features

- **Local transcription** with OpenAI Whisper (no API costs, runs offline)
- **Smart ad removal** — regex-based filtering strips sponsor reads, intro/outro segments
- **Paragraph reconstruction** — groups Whisper segments into readable paragraphs using silence gap detection
- **Configurable** — any RSS feed, adjustable episode limit, choice of Whisper model
- **Dark-themed reader** — sidebar navigation, responsive layout, no dependencies

## Usage

```bash
pip install -r requirements.txt

# Transcribe with default feed
python transcribe.py

# Custom feed
python transcribe.py --feed "https://feeds.example.com/podcast"

# More episodes, better accuracy
python transcribe.py --limit 10 --model medium

# View transcripts
python3 -m http.server 8000
# Open http://localhost:8000
```

## Customization

The ad filtering patterns in `transcribe.py` are specific to one podcast as an example. To adapt for your podcast:

1. Set `PODCAST_FEED_URL` env var or use `--feed` flag
2. Update `AD_PATTERNS` with sponsor/ad keywords from your podcast
3. Update `INTRO_MARKERS` and `OUTRO_MARKERS` for the host's catchphrases

## Tech Stack

- Python 3
- OpenAI Whisper (local speech-to-text)
- feedparser (RSS parsing)
- Vanilla HTML/CSS/JS (transcript reader)
