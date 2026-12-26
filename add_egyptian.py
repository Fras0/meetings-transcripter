# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["ctranslate2", "transformers", "torch", "huggingface_hub"]
#
# [tool.uv.sources]
# torch = { index = "pytorch-cpu" }
#
# [[tool.uv.index]]
# name = "pytorch-cpu"
# url = "https://download.pytorch.org/whl/cpu"
# explicit = true
# ///
"""OPTIONAL, one time: install the Egyptian Arabic + English fine-tune of
large-v3-turbo (mohammedaly22/whisper-large-v3-turbo-egyptian-code-switching)
and convert it for faster-whisper. Downloads about 1.5 GB + conversion tools.

  uv run add_egyptian.py
Then compare:  uv run whisper_models.py compare my_meeting.m4a
And switch:    uv run whisper_models.py use egyptian
"""
import os
import shutil
from pathlib import Path

MODELS = Path(__file__).parent / "models"
TEMP = MODELS / ".hf"
os.environ["HF_HOME"] = str(TEMP)

from ctranslate2.converters import TransformersConverter
from huggingface_hub import hf_hub_download

REPO = "mohammedaly22/whisper-large-v3-turbo-egyptian-code-switching"
OUT = MODELS / "egyptian"

if (OUT / "model.bin").exists():
    raise SystemExit(f"Already installed in {OUT}")
print(f"Downloading and converting {REPO} (a few minutes)...")
TransformersConverter(REPO, copy_files=["tokenizer.json"],
                      low_cpu_mem_usage=True).convert(str(OUT), quantization="float16",
                                                      force=True)
# The repo lacks this file; it tells faster-whisper to use 128 Mel bands
hf_hub_download("openai/whisper-large-v3-turbo", "preprocessor_config.json",
                local_dir=OUT)
shutil.rmtree(OUT / ".cache", ignore_errors=True)
shutil.rmtree(TEMP, ignore_errors=True)  # the 1.5 GB original is no longer needed
print("Installed. Compare it:  uv run whisper_models.py compare <audio file>")
print("Use it:                 uv run whisper_models.py use egyptian")
