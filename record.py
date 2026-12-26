"""Lightweight meeting audio recorder: your mic = Me, computer sound = Others. Ctrl+C stops.

Everything for one meeting goes in transcripts/<date_time>/:
  me.wav      your mic          (temporary, deleted after final.md is created)
  others.wav  computer sound    (temporary, deleted after final.md is created)
  info.json   start timestamps  (temporary, deleted after final.md is created)
  final.md    transcript made after the meeting (final.py)
"""
import argparse
import ctypes
import json
import sys
import threading
import time
import warnings
import wave
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import soundcard as sc

# Show the audio gap warning once, not every time
warnings.filterwarnings("once", message="data discontinuity")

RATE = 16000
BLOCK = RATE // 5  # 0.2 seconds
# Anti-aliasing low-pass filter before keeping every 3rd sample (48 kHz -> 16 kHz)
_n = np.arange(101) - 50
TAPS = np.sinc(2 * 7600 / (RATE * 3) * _n) * np.hamming(101)
TAPS = (TAPS / TAPS.sum()).astype(np.float32)


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default=None,
                   help="Whisper model for the final transcript (default: model.txt)")
    p.add_argument("--language", choices=["ar", "en", "auto"], default="ar",
                   help="ar (default, also handles English words), en, or auto")
    p.add_argument("--no-final", action="store_true",
                   help="skip making the final transcript when recording stops")
    p.add_argument("--keep-audio", action="store_true",
                   help="keep me.wav, others.wav, and info.json after making final.md")
    args = p.parse_args()

    stop = threading.Event()
    folder = Path(__file__).parent / "transcripts" / f"{datetime.now():%Y-%m-%d_%H-%M}"
    folder.mkdir(parents=True, exist_ok=True)
    info = {"language": args.language, "started": {}}
    info_lock = threading.Lock()

    def record_start(key, began):
        with info_lock:
            info["started"][key] = began.isoformat()
            (folder / "info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")

    def listen(device, who):
        """Record one audio source directly to a 16 kHz mono WAV file."""
        if sys.platform == "win32":
            ctypes.windll.ole32.CoInitializeEx(None, 0)  # needed in each thread
        key = who.lower()
        prev = np.zeros(len(TAPS) - 1, dtype=np.float32)
        started_recorded = False

        try:
            with wave.open(str(folder / f"{key}.wav"), "wb") as wav, \
                    device.recorder(samplerate=RATE * 3, channels=2,
                                    blocksize=RATE * 3) as recorder:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(RATE)
                while not stop.is_set():
                    # Record 48 kHz stereo, then convert to 16 kHz mono
                    mono = recorder.record(numframes=BLOCK * 3).mean(axis=1).astype(np.float32)
                    if not started_recorded:
                        began = datetime.now() - timedelta(seconds=BLOCK / RATE)
                        record_start(key, began)
                        started_recorded = True
                    filtered = np.convolve(np.concatenate((prev, mono)), TAPS, mode="valid")
                    prev = mono[-(len(TAPS) - 1):]
                    block = filtered[::3].astype(np.float32)
                    wav.writeframes((np.clip(block, -1, 1) * 32767).astype(np.int16).tobytes())
        except Exception as error:
            print(f"\nAUDIO STOPPED for {who}: {error}")

    mic = sc.default_microphone()
    speakers = sc.get_microphone(sc.default_speaker().name, include_loopback=True)
    print(f"Mic: {mic.name}\nSpeakers: {speakers.name}")
    print("Tip: wear headphones, otherwise your mic also records the others.")
    print(f"Saving audio to {folder}")

    threads = [threading.Thread(target=listen, args=a, daemon=True)
               for a in ((mic, "Me"), (speakers, "Others"))]
    for thread in threads:
        thread.start()

    started_at = time.monotonic()
    try:
        while True:
            elapsed = int(time.monotonic() - started_at)
            h, rem = divmod(elapsed, 3600)
            m, s = divmod(rem, 60)
            print(f"\rRecording... {h:02}:{m:02}:{s:02}  (Ctrl+C to stop)", end="", flush=True)
            if not any(t.is_alive() for t in threads):
                print("\nError: all audio recording threads stopped unexpectedly.")
                break
            stop.wait(0.5)
    except KeyboardInterrupt:
        print("\nStopping recording...")
        stop.set()
        for thread in threads:
            thread.join(timeout=5)
        print(f"Audio saved to {folder}")

    if not args.no_final:
        try:
            answer = input("\nMake the final transcript now? [Y/n] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = "n"
        if answer in ("", "y", "yes"):
            from final import finalize_meeting
            finalize_meeting(folder, model_name=args.model, language=args.language,
                             keep_audio=args.keep_audio)
        else:
            print("Later, double-click finalize.bat to make it.")


if __name__ == "__main__":
    main()
