# MeetingApp

Turns your meetings into text, locally on your PC (nothing is sent to the internet).
Egyptian Arabic with English words is the default.

## Prerequisites & Setup

- **Windows** (uses Windows audio loopback to record speaker output)
- **[uv](https://docs.astral.sh/uv/getting-started/installation/)** — automatically installs Python 3.12 and all dependencies from `pyproject.toml` / `uv.lock` on first run
- **NVIDIA GPU (recommended)** — automatically uses CUDA if available, otherwise falls back to CPU

Optional: if you want faster/authenticated Hugging Face model downloads, copy `.env.example` to `.env` and set `HF_TOKEN`.

## Every meeting (2 steps)

1. **Double-click `start.bat`** before the meeting starts.
   - Wear **headphones** (otherwise your mic also records the others).
   - Records audio silently with near-zero CPU/RAM and **no GPU usage** during the meeting (no live draft).
2. **Press `Ctrl+C`** when the meeting ends, then press **Enter** at
   *"Make the final transcript now? [Y/n]"*.
   - This takes a few minutes for a 1-hour meeting.
   - Once `final.md` is created, the temporary audio files (`me.wav`, `others.wav`, `info.json`) are automatically deleted.

All files for one meeting are saved in `transcripts\<date_time>\`:

| File | What it is |
|---|---|
| `final.md` | **The one to read.** Full-context transcript with `Me:` / `Others:` speaker separation, hallucination filtering, and echo removal |
| `me.wav`, `others.wav`, `info.json` | Temporary recordings (~115 MB per hour each) + timestamps, automatically deleted once `final.md` is created (pass `--keep-audio` to keep them) |

If you skipped the final step, **double-click `finalize.bat`** later (it uses the latest unfinalized meeting).
You can also **drag a meeting folder or any audio/video file** (m4a, mp3, mp4, wav…) onto
`finalize.bat`. The transcript is saved next to the file as `<name>.md` (external files are never deleted).

## Make it understand your words better (recommended, 2 minutes)

Open **`glossary.txt`** and write your team's names, clients, products and technical terms,
one per line, spelled the way you want to see them. Keep it short (about 30 words max).

## Options (optional)

```
start.bat --language auto       meeting may be fully English (default: ar)
start.bat --language en         English-only meeting
start.bat --model large-v3      use a specific Whisper model for final.md (default: model.txt)
start.bat --no-final            skip making the final transcript when recording stops
start.bat --keep-audio          keep me.wav, others.wav, and info.json after making final.md
finalize.bat --language en      final transcript of an English meeting
finalize.bat --model large-v3   use a specific Whisper model (default: model.txt)
finalize.bat --keep-audio       keep me.wav, others.wav, and info.json after making final.md
```

## Models

The app uses **`large-v3-turbo`** (~1.5 GB, runs on an NVIDIA GPU via CUDA or falls back to CPU). Model commands:

```
uv run whisper_models.py list                 show models, and which one is in use
uv run whisper_models.py use large-v3-turbo   switch model (downloads if needed)
uv run whisper_models.py clean                delete every model except the one in use
```

### Optional: Egyptian-tuned model
An Egyptian Arabic + English fine-tuned version of turbo (same 1.5 GB size and speed) is
available. To try it, install it once, record a sample with `start.bat --keep-audio` (or `--no-final`)
so `others.wav` is kept, then compare it on one of **your** recordings before switching:

```
uv run add_egyptian.py
uv run whisper_models.py compare transcripts\<meeting>\others.wav
```
This writes `compare_large-v3-turbo.txt` and `compare_egyptian.txt`. Read both. If the Egyptian
one is better:
```
uv run whisper_models.py use egyptian
uv run whisper_models.py clean
```
(`clean` deletes every model except the one in use.)

## Files

| File | Role |
|---|---|
| `start.bat` / `record.py` | Lightweight meeting audio recording (mic + speakers) |
| `finalize.bat` / `final.py` | Final transcript from saved audio + automatic audio cleanup |
| `whisper_models.py` | Model loading, settings, and the made-up-text filter |
| `add_egyptian.py` | One-time installer for the Egyptian model |
| `glossary.txt` | Your custom names & technical terms |
| `pyproject.toml` / `uv.lock` | Project version and locked Python dependencies |
| `.env.example` | Optional environment variable template (copy to `.env` if needed) |
