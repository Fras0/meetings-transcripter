"""Live meeting transcript: your mic = Me, computer sound = Others. Ctrl+C stops.

Everything for one meeting goes in transcripts/<date_time>/:
  live.md     quick transcript written while you talk
  me.wav      your mic          (kept so the final pass can re-listen)
  others.wav  computer sound
  final.md    better transcript, made after the meeting (final.py)
"""
import argparse
import ctypes
import json
import queue
import sys
import threading
import warnings
import wave
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import soundcard as sc
from whisper_models import chosen, load, to_text

# Show the audio gap warning once, not every time
warnings.filterwarnings("once", message="data discontinuity")

RATE = 16000
BLOCK = RATE // 5  # 0.2 seconds
# Anti-aliasing low-pass filter before keeping every 3rd sample (48 kHz -> 16 kHz)
_n = np.arange(101) - 50
TAPS = np.sinc(2 * 7600 / (RATE * 3) * _n) * np.hamming(101)
TAPS = (TAPS / TAPS.sum()).astype(np.float32)

p = argparse.ArgumentParser()
p.add_argument("--model", default=chosen(), help="default: the one in model.txt")
p.add_argument("--language", choices=["ar", "en", "auto"], default="ar",
               help="ar (default, also handles English words), en, or auto")
p.add_argument("--threshold", type=float, default=0.005, help="silence level")
p.add_argument("--no-final", action="store_true",
               help="don't offer the final transcript at the end")
args = p.parse_args()

chunks = queue.Queue()
stop = threading.Event()

folder = Path(__file__).parent / "transcripts" / f"{datetime.now():%Y-%m-%d_%H-%M}"
folder.mkdir(parents=True, exist_ok=True)
info = {"language": args.language, "started": {}}
info_lock = threading.Lock()


def save_info():
    with info_lock:
        (folder / "info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")


def listen(device, who):
    """Record one source to a WAV file and cut it into phrases at pauses."""
    if sys.platform == "win32":
        ctypes.windll.ole32.CoInitializeEx(None, 0)  # needed in each thread
    buffer = []
    prev = np.zeros(len(TAPS) - 1, dtype=np.float32)

    def flush():
        if not buffer:
            return
        audio = np.concatenate(buffer)
        if max(np.sqrt(np.mean(b ** 2)) for b in buffer) > args.threshold:
            began = datetime.now() - timedelta(seconds=len(audio) / RATE)
            chunks.put((began, who, audio))
        buffer.clear()

    try:
        with wave.open(str(folder / f"{who.lower()}.wav"), "wb") as wav, \
                device.recorder(samplerate=RATE * 3, channels=2,
                                blocksize=RATE * 3) as recorder:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(RATE)
            while not stop.is_set():
                # Record 48 kHz stereo, then convert to 16 kHz mono
                mono = recorder.record(numframes=BLOCK * 3).mean(axis=1).astype(np.float32)
                if who.lower() not in info["started"]:
                    began = datetime.now() - timedelta(seconds=BLOCK / RATE)
                    info["started"][who.lower()] = began.isoformat()
                    save_info()
                filtered = np.convolve(np.concatenate((prev, mono)), TAPS, mode="valid")
                prev = mono[-(len(TAPS) - 1):]
                block = filtered[::3].astype(np.float32)
                wav.writeframes((np.clip(block, -1, 1) * 32767).astype(np.int16).tobytes())
                buffer.append(block)
                seconds = len(buffer) * BLOCK / RATE
                tail = np.concatenate(buffer[-3:])
                paused = np.sqrt(np.mean(tail ** 2)) < args.threshold
                if seconds >= 25 or (seconds >= 10 and paused):
                    flush()
            flush()
    except Exception as error:
        print(f"\nAUDIO STOPPED for {who}: {error}\nRestart the app.")


print("Loading model (the first run downloads it)...")
model = load(args.model)

mic = sc.default_microphone()
speakers = sc.get_microphone(sc.default_speaker().name, include_loopback=True)
print(f"Mic: {mic.name}\nSpeakers: {speakers.name}")
print("Tip: wear headphones, otherwise your mic also records the others.")

path = folder / "live.md"
path.write_text("# Meeting transcript (live draft)\nAutomatic, may contain errors.\n\n",
                encoding="utf-8")

threads = [threading.Thread(target=listen, args=a, daemon=True)
           for a in ((mic, "Me"), (speakers, "Others"))]
for thread in threads:
    thread.start()
print(f"Listening. Saving to {folder}\nPress Ctrl+C to stop.\n")


def handle(began, who, audio):
    text = to_text(model, audio, args.language)
    if not text:
        return
    line = f"[{began:%H:%M:%S}] {who}: {text}"
    print(line)
    with path.open("a", encoding="utf-8") as f:  # saved immediately
        f.write(line + "\n\n")
    if chunks.qsize() > 5:
        print(f"(running behind: {chunks.qsize()} phrases waiting)")


try:
    while True:
        try:
            handle(*chunks.get(timeout=0.5))
        except queue.Empty:
            pass
except KeyboardInterrupt:
    print("\nFinishing the last phrases...")
    stop.set()
    for thread in threads:
        thread.join(timeout=3)
    while not chunks.empty():
        handle(*chunks.get())
    print("Live draft saved:", path)

if not args.no_final:
    try:
        answer = input("\nMake the better final transcript now? [Y/n] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = "n"
    if answer in ("", "y", "yes"):
        from final import finalize_meeting
        finalize_meeting(folder, model)
    else:
        print("Later, double-click finalize.bat to make it.")
