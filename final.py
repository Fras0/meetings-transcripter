"""Better transcript after the meeting, from the saved audio.

  uv run final.py                  the latest meeting in transcripts/
  uv run final.py <meeting folder> a specific meeting
  uv run final.py <audio file>     any recording (m4a, mp3, wav, mp4...) -> <file>.md
  add --language en / auto to change the language (default: ar)
"""
import argparse
import json
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path

from whisper_models import HOME, RATE, decode_audio, load, transcribe_long

SOURCES = {"me": "Me", "others": "Others"}


def transcribe_file(model, path, who, language):
    """Yield (start_seconds, end_seconds, who, text) with progress."""
    audio = decode_audio(str(path), sampling_rate=RATE)
    length = len(audio) / RATE
    print(f"\n{who}: {length / 60:.1f} min of audio")
    for s in transcribe_long(model, audio, language):
        print(f"  {s.end / length:4.0%}  {s.text.strip()}")
        yield s.start, s.end, who, s.text.strip()


def remove_echo(lines):
    """Drop 'Me' lines that are just the speakers leaking into the mic."""
    others = [l for l in lines if l[1] == "Others"]
    kept = []
    for line in lines:
        start, who, text, end = line
        if who == "Me" and any(
                o[0] - 1 < end and start < o[3] + 1
                and SequenceMatcher(None, text, o[2]).ratio() > 0.6
                for o in others):
            continue
        kept.append(line)
    return kept


def write(lines, out, title, clock):
    """Group lines by speaker into paragraphs and save markdown."""
    parts = [f"# {title}\nAutomatic, may contain errors.\n"]
    last = None
    for start, who, text, _ in lines:
        if who != last:
            stamp = clock(start)
            parts.append(f"\n**[{stamp}] {who}:** {text}")
            last = who
        else:
            parts[-1] += " " + text
    out.write_text("\n".join(parts) + "\n", encoding="utf-8")
    print(f"\nSaved: {out}")


def finalize_meeting(folder, model=None, language=None):
    folder = Path(folder)
    info_file = folder / "info.json"
    info = json.loads(info_file.read_text(encoding="utf-8")) if info_file.exists() else {}
    language = language or info.get("language", "ar")
    started = {k: datetime.fromisoformat(v) for k, v in info.get("started", {}).items()}
    zero = min(started.values()) if started else datetime.now()
    model = model or load()

    lines = []
    for name, who in SOURCES.items():
        wav = folder / f"{name}.wav"
        if not wav.exists():
            continue
        offset = (started[name] - zero).total_seconds() if name in started else 0
        for start, end, who, text in transcribe_file(model, wav, who, language):
            lines.append((start + offset, who, text, end + offset))
    lines.sort()
    lines = remove_echo(lines)
    write(lines, folder / "final.md", "Meeting transcript (final)",
          lambda s: f"{zero + timedelta(seconds=s):%H:%M:%S}")


def finalize_file(file, model=None, language="ar"):
    file = Path(file)
    model = model or load()
    lines = [(start, who, text, end) for start, end, who, text
             in transcribe_file(model, file, "Speaker", language)]
    write(lines, file.with_suffix(".md"), f"Transcript of {file.name}",
          lambda s: f"{int(s // 3600):02}:{int(s % 3600 // 60):02}:{int(s % 60):02}")


def latest_meeting():
    meetings = sorted(p for p in (HOME / "transcripts").glob("*")
                      if (p / "me.wav").exists() or (p / "others.wav").exists())
    if not meetings:
        raise SystemExit("No recorded meetings in transcripts/ yet.")
    return meetings[-1]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("target", nargs="?", help="meeting folder or audio file")
    p.add_argument("--language", choices=["ar", "en", "auto"])
    args = p.parse_args()
    target = Path(args.target) if args.target else latest_meeting()
    if target.is_dir():
        print(f"Meeting: {target}")
        finalize_meeting(target, language=args.language)
    elif target.exists():
        finalize_file(target, language=args.language or "ar")
    else:
        raise SystemExit(f"Not found: {target}")
