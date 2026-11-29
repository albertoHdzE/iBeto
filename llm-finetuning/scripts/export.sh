#!/usr/bin/env bash
# Adapter -> phone model: fuse the LoRA adapter into the base, convert to GGUF, quantise to the
# same Q4_K_M as the base (system A), and register it in LM Studio for the benchmark.
#   llm-finetuning/scripts/export.sh <adapter_dir> <name>
set -euo pipefail
ADAPTER=$1; NAME=$2
BASE=~/ibeto-data/models/granite-4.0-h-micro
OUT=~/ibeto-data/ft/de/gguf
LLAMA=${LLAMA_CPP:-~/llama.cpp}
FUSED=~/ibeto-data/ft/de/fused-$NAME
uv run --group ft python -m mlx_lm fuse --model "$BASE" --adapter-path "$ADAPTER" --save-path "$FUSED"
( cd "$LLAMA" && uv run --no-project --with "numpy<3" --with safetensors --with sentencepiece \
    --with "transformers>=4.56" --with torch --with ./gguf-py python convert_hf_to_gguf.py "$FUSED" \
    --outtype bf16 --outfile "$OUT/$NAME-bf16.gguf" )
"$LLAMA/build/bin/llama-quantize" "$OUT/$NAME-bf16.gguf" "$OUT/$NAME-Q4_K_M.gguf" Q4_K_M
mkdir -p ~/.lmstudio/models/ibeto-ft/"$NAME"-q4km
ln -f "$OUT/$NAME-Q4_K_M.gguf" ~/.lmstudio/models/ibeto-ft/"$NAME"-q4km/"$NAME"-Q4_K_M.gguf
ls -la "$OUT/$NAME-Q4_K_M.gguf"
