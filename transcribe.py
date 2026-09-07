#!/usr/bin/env python3
import argparse
import os
import re
import feedparser
import requests
import whisper

FEED_URL = os.getenv("PODCAST_FEED_URL", "https://feeds.acast.com/public/shows/weird-work")
BASE_DIR = os.getenv("OUTPUT_DIR", os.path.expanduser("~/podcast-transcripts"))
AUDIO_DIR = os.path.join(BASE_DIR, "audio")
TRANSCRIPT_DIR = os.path.join(BASE_DIR, "transcripts")


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def get_episodes(limit=None):
    feed = feedparser.parse(FEED_URL)
    episodes = []
    for entry in reversed(feed.entries):
        title = entry.title
        audio_url = None
        for link in entry.get("links", []):
            if link.get("type", "").startswith("audio/"):
                audio_url = link["href"]
                break
        if not audio_url:
            for enc in entry.get("enclosures", []):
                if enc.get("type", "").startswith("audio/"):
                    audio_url = enc["href"]
                    break
        if audio_url:
            episodes.append({"title": title, "url": audio_url, "date": entry.get("published", "")})
    if limit:
        episodes = episodes[:limit]
    return episodes


def download(episode, index):
    slug = slugify(episode["title"])
    filename = f"{index:02d}_{slug}.mp3"
    path = os.path.join(AUDIO_DIR, filename)
    if os.path.exists(path):
        print(f"  Already downloaded: {filename}")
        return path
    print(f"  Downloading: {filename}")
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
    r = requests.get(episode["url"], stream=True, headers=headers, allow_redirects=True)
    r.raise_for_status()
    with open(path, "wb") as f:
        for chunk in r.iter_content(chunk_size=8192):
            f.write(chunk)
    return path


AD_PATTERNS = [
    r"hey,?\s*it'?s\s*raj",
    r"acast\s*(powers|helps|\.com)",
    r"subscribe\s*(now\s*and\s*listen|to\s*lead\s*human)",
    r"crucible\s*moments",
    r"verizon",
    r"bombas",
    r"ironclad",
    r"tommy\s*john",
    r"wayfair",
    r"babel\.?com",
    r"kindle\s*unlimited\s*can\s*borrow",
    r"am\s*i\s*doing\s*it\s*wrong",
    r"lead\s*human",
    r"jack\s*myers",
    r"acoya",
    r"new\s*season\s*of",
    r"wherever\s*you\s*get\s*your\s*podcasts",
    r"full\s*video\s*episodes\s*on\s*youtube",
    r"additional\s*terms\s*apply",
    r"slash\s*(podcast|acast|audio|comfort)",
    r"use\s*code\s*audio",
    r"great\s*deals\s*at",
    r"love\s*y'?all",
]

INTRO_MARKERS = [
    "if you've wanted yet feared to do work that is weird",
    "hi, i'm sam balter",
    "hi, i'm sam",
]

OUTRO_MARKERS = [
    "subscribe to this podcast",
    "i'll love you forever",
    "look, it's me again",
    "oh, look. it's me again",
]

PARA_GAP = 0.8
MAX_PARA_WORDS = 150


def is_ad_segment(text):
    lower = text.lower()
    return any(re.search(p, lower) for p in AD_PATTERNS)


def find_content_bounds(segments):
    start_idx = 0
    end_idx = len(segments) - 1

    for i, seg in enumerate(segments):
        lower = seg["text"].lower().strip()
        if any(m in lower for m in INTRO_MARKERS):
            start_idx = i
            break

    for i in range(len(segments) - 1, -1, -1):
        lower = segments[i]["text"].lower().strip()
        if any(m in lower for m in OUTRO_MARKERS):
            end_idx = i
            break

    return start_idx, end_idx


def segments_to_paragraphs(segments):
    ad_flags = [is_ad_segment(seg["text"]) for seg in segments]
    expanded = ad_flags[:]
    for i, flagged in enumerate(ad_flags):
        if not flagged:
            continue
        for j in [i - 1, i + 1]:
            if 0 <= j < len(segments):
                gap = abs(segments[j]["start"] - segments[i]["end"])
                if gap < 2:
                    expanded[j] = True
    ad_flags = expanded

    paragraphs = []
    current = []
    prev_end = 0
    for i, seg in enumerate(segments):
        if ad_flags[i]:
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue
        word_count = sum(len(s.split()) for s in current)
        gap = seg["start"] - prev_end if current else 0
        if current and (gap > PARA_GAP or word_count >= MAX_PARA_WORDS):
            paragraphs.append(" ".join(current))
            current = []
        current.append(seg["text"].strip())
        prev_end = seg["end"]
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs


def transcribe(audio_path, index, title, model):
    slug = slugify(title)
    txt_path = os.path.join(TRANSCRIPT_DIR, f"{index:02d}_{slug}.txt")
    if os.path.exists(txt_path):
        print(f"  Already transcribed: {os.path.basename(txt_path)}")
        return txt_path
    print(f"  Transcribing: {os.path.basename(audio_path)}")
    result = model.transcribe(audio_path)
    segments = result.get("segments", [])

    start_idx, end_idx = find_content_bounds(segments)
    # Find the last real content segment before the outro
    for i in range(end_idx - 1, start_idx, -1):
        lower = segments[i]["text"].lower().strip()
        if not any(m in lower for m in OUTRO_MARKERS) and not is_ad_segment(segments[i]["text"]):
            end_idx = i + 1
            break
    content_segments = segments[start_idx:end_idx]
    paragraphs = segments_to_paragraphs(content_segments)

    with open(txt_path, "w") as f:
        f.write(f"# {title}\n\n")
        f.write("\n\n".join(paragraphs))
    print(f"  Saved: {os.path.basename(txt_path)}")
    return txt_path


def combine(transcript_paths, episodes):
    out = os.path.join(BASE_DIR, "complete_transcripts.md")
    with open(out, "w") as f:
        f.write("# Complete Transcripts\n\n")
        for i, (tp, ep) in enumerate(zip(transcript_paths, episodes), 1):
            with open(tp) as t:
                content = t.read()
            f.write(f"---\n\n## Chapter {i}: {ep['title']}\n\n")
            lines = content.split("\n")
            body = "\n".join(lines[2:]) if len(lines) > 2 else content
            f.write(body.strip() + "\n\n")
    print(f"\nCombined file: {out}")


def main():
    global FEED_URL
    parser = argparse.ArgumentParser(description="Download and transcribe podcast episodes from any RSS feed")
    parser.add_argument("--feed", default=FEED_URL, help="RSS feed URL (or set PODCAST_FEED_URL env var)")
    parser.add_argument("--limit", type=int, default=3, help="Number of episodes to process (default: 3)")
    parser.add_argument("--model", default="base", help="Whisper model size (default: base)")
    args = parser.parse_args()

    os.makedirs(AUDIO_DIR, exist_ok=True)
    os.makedirs(TRANSCRIPT_DIR, exist_ok=True)

    FEED_URL = args.feed
    print("Fetching RSS feed...")
    episodes = get_episodes(args.limit)
    print(f"Found {len(episodes)} episodes to process\n")

    print("Loading Whisper model...")
    model = whisper.load_model(args.model)

    transcript_paths = []
    for i, ep in enumerate(episodes, 1):
        print(f"\n[{i}/{len(episodes)}] {ep['title']}")
        audio_path = download(ep, i)
        txt_path = transcribe(audio_path, i, ep["title"], model)
        transcript_paths.append(txt_path)

    combine(transcript_paths, episodes)
    print("Done!")


if __name__ == "__main__":
    main()
