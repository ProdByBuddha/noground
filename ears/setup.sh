#!/bin/bash
# Sets up the on-device speech engine: Parakeet on Apple silicon, Whisper on Linux. Needs uv (https://docs.astral.sh/uv/).
# The speech model itself (0.5 to 2.5 GB) downloads from Hugging Face the first time you use it.
set -e; cd "$(dirname "$0")"; uv venv -q --python 3.12 .venv
if [ "$(uname)" = Darwin ]; then uv pip install --python .venv/bin/python parakeet-mlx numpy
else uv pip install --python .venv/bin/python faster-whisper numpy $(command -v nvidia-smi >/dev/null && echo nvidia-cublas-cu12 'nvidia-cudnn-cu12==9.*'); fi
