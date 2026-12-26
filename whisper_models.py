"""Model manager.

  uv run whisper_models.py list                      show models
  uv run whisper_models.py use large-v3-turbo        switch model (downloads if needed)
  uv run whisper_models.py use egyptian              (after: uv run add_egyptian.py)
  uv run whisper_models.py clean                     delete every model except the one in use
  uv run whisper_models.py compare test.m4a [names]  compare installed models on a file
"""
import os
import shutil
import sys
import sysconfig
import time
from pathlib import Path

HOME = Path(__file__).parent
MODELS = HOME / "models"
# Keep Hugging Face's download cache inside the project (deleted by "clean")
os.environ.setdefault("HF_HOME", str(MODELS / ".hf"))

# Let Windows find the NVIDIA libraries installed by uv
for part in ("cublas", "cudnn"):
    dll = Path(sysconfig.get_paths()["purelib"]) / "nvidia" / part / "bin"
    if dll.exists():
        os.environ["PATH"] = f"{dll}{os.pathsep}{os.environ['PATH']}"

import ctranslate2
from faster_whisper import WhisperModel, download_model
from faster_whisper.audio import decode_audio

RATE = 16000
CHOICE = HOME / "model.txt"
GLOSSARY = HOME / "glossary.txt"
DEFAULT = "large-v3-turbo"
DOWNLOADABLE = ["small", "medium", "large-v3-turbo", "large-v3"]

# Example of the speaking style, so English terms stay in English letters.
# Whisper has no system prompt: this is treated as "text said just before",
# so it works by example, not by instruction.
MIXED = "في الـ meeting النهارده هنتكلم عن الـ deadline والـ API والـ deployment."

# Phrases Whisper is known to invent on silence or noise
BLOCKLIST = ("نانسي قنقر", "اشتركوا في القناة", "لا تنسوا الاشتراك",
             "شكرا للمشاهدة", "شكراً للمشاهدة", "شكرا على المشاهدة",
             "thanks for watching", "thank you for watching",
             "subtitles by", "amara.org")


def chosen():
    return CHOICE.read_text().strip() if CHOICE.exists() else DEFAULT


def installed():
    if not MODELS.exists():
        return []
    return sorted(p.name for p in MODELS.iterdir() if (p / "model.bin").exists())


def load(name=None):
    """Download into models/<name> if needed, then load on the GPU."""
    name = name or chosen()
    folder = MODELS / name
    if not (folder / "model.bin").exists():
        if name not in DOWNLOADABLE:
            sys.exit(f"Model '{name}' is not installed."
                     + (" Run: uv run add_egyptian.py" if name == "egyptian" else ""))
        print(f"Downloading {name} (one time, about 1.5 GB)...")
        download_model(name, output_dir=str(folder))
    gpu = ctranslate2.get_cuda_device_count() > 0
    print(f"Running {name} on {'GPU' if gpu else 'CPU'}")
    return WhisperModel(str(folder), device="cuda" if gpu else "cpu",
                        compute_type="float16" if gpu else "int8")


def glossary():
    """Names and terms from glossary.txt (one per line, # = comment)."""
    if not GLOSSARY.exists():
        return []
    lines = GLOSSARY.read_text(encoding="utf-8").splitlines()
    return [l.strip() for l in lines if l.strip() and not l.strip().startswith("#")]


def options(language):
    terms = " ".join(glossary()) or None
    return dict(language=language, beam_size=5, vad_filter=True,
                initial_prompt=MIXED if language == "ar" else None,
                hotwords=terms)


def pick_language(model, audio):
    """Arabic unless the audio is clearly English (mixed speech stays Arabic)."""
    _, _, probs = model.detect_language(audio, vad_filter=True,
                                        language_detection_segments=3)
    probs = dict(probs)
    english, arabic = probs.get("en", 0), probs.get("ar", 0)
    return "en" if english > 0.7 and english > 2 * arabic else "ar"


def good(segment):
    """False for text Whisper probably invented."""
    text = segment.text.strip()
    if not text:
        return False
    if segment.no_speech_prob > 0.6 and segment.avg_logprob < -1:
        return False
    if segment.compression_ratio > 2.4:  # repeating itself
        return False
    if any(phrase in text.lower() for phrase in BLOCKLIST):
        return False
    if len(text) > 8 and (text in MIXED or text == " ".join(glossary())):
        return False  # repeated the prompt instead of listening
    return True


def to_text(model, audio, language="ar"):
    """Short piece of live audio -> text."""
    if language == "auto":
        language = pick_language(model, audio)
    segments, _ = model.transcribe(audio, condition_on_previous_text=False,
                                   **options(language))
    return " ".join(s.text.strip() for s in segments if good(s))


def transcribe_long(model, audio, language="ar"):
    """Whole recording -> good segments (with context between sentences)."""
    if language == "auto":
        language = pick_language(model, audio)
    segments, _ = model.transcribe(
        audio, condition_on_previous_text=True, word_timestamps=True,
        hallucination_silence_threshold=2.0,
        vad_parameters=dict(min_silence_duration_ms=500), **options(language))
    return (s for s in segments if good(s))


def compare(file, names):
    audio = decode_audio(file, sampling_rate=RATE)
    length = len(audio) / RATE
    for name in names:
        model = load(name)
        start = time.time()
        text = "\n".join(f"[{s.start:6.1f}s] {s.text.strip()}"
                         for s in transcribe_long(model, audio))
        report = f"== {name}: {time.time() - start:.0f}s for {length:.0f}s of audio ==\n{text}\n"
        print(report)
        (HOME / f"compare_{name}.txt").write_text(report, encoding="utf-8")
        del model


def size(path):
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def clean():
    keep = chosen()
    if keep not in installed():
        sys.exit(f"'{keep}' is not installed yet, nothing deleted. Run: use {keep}")
    freed = 0
    for item in MODELS.iterdir():
        if item.is_dir() and item.name != keep:
            freed += size(item)
            shutil.rmtree(item, ignore_errors=True)
            print(f"Deleted {item.name}")
    print(f"Kept {keep}. Freed {freed / 1e9:.1f} GB.")


if __name__ == "__main__":
    command = sys.argv[1:]
    if command == ["list"]:
        for name in sorted(set(DOWNLOADABLE + installed() + ["egyptian"])):
            state = "installed" if name in installed() else "-"
            print(f"{name:16} {state}{'  (in use)' if name == chosen() else ''}")
    elif len(command) == 2 and command[0] == "use":
        load(command[1])
        CHOICE.write_text(command[1])
        print(f"Now using {command[1]}.")
    elif command == ["clean"]:
        clean()
    elif len(command) == 2 and command[0] == "keep":  # old name: use + clean
        load(command[1])
        CHOICE.write_text(command[1])
        clean()
    elif len(command) >= 2 and command[0] == "compare":
        compare(command[1], command[2:] or installed())
    else:
        print(__doc__)
