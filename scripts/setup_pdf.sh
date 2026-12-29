#!/usr/bin/env bash
# What `ibeto --pdf` needs and git does not hold: llama.cpp's server and three models (3.4 GB), in the versions that were
# measured. Paths: pdf_* in configs/ibeto.toml. Safe to run again: what is there and right is kept.
set -euo pipefail

DIR="${IBETO_PDF_DIR:-$HOME/ibeto-data/pdfchat}"
LLAMA=1e7cca681d74feb5306a33ad7a13779bc7e3fcbb
HF=https://huggingface.co

for tool in git cmake pdftotext; do
    command -v "$tool" >/dev/null || { echo "ERROR: $tool is missing. brew install cmake poppler"; exit 1; }
done
mkdir -p "$DIR/gguf"

get() {  # file, sha256, address
    local file="$DIR/gguf/$1"
    if [ ! -f "$file" ]; then
        echo "==> $1"
        curl -fL --retry 3 -C - -o "$file.part" "$3"
        echo "$2  $file.part" | shasum -a 256 -c - >/dev/null || { echo "ERROR: $file.part is not the measured file"; exit 1; }
        mv "$file.part" "$file"
    else
        echo "$2  $file" | shasum -a 256 -c - >/dev/null || { echo "ERROR: $file is not the measured file"; exit 1; }
    fi
    echo "    $1 OK"
}

get Qwen3-4B-Instruct-2507-Q4_K_M.gguf 8cdb57cbb880d313736a9bc4e3d3d2485f145b5e19cf33783746e753e82641fc \
    "$HF/lmstudio-community/Qwen3-4B-Instruct-2507-GGUF/resolve/main/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
get embeddinggemma-2-Q8_0.gguf 2188ac1deca4b77dffefd603c2776a9d76d9d74ec01841392982ebb840b09135 \
    "$HF/ggml-org/embeddinggemma-2-GGUF/resolve/main/embeddinggemma-2-Q8_0.gguf"
get bge-reranker-v2-m3-Q8_0.gguf a43c7c9b11a4c1517e5bf95151960e1621d1b72f7a493364b01e386cf1aaa1d3 \
    "$HF/gpustack/bge-reranker-v2-m3-GGUF/resolve/main/bge-reranker-v2-m3-Q8_0.gguf"

SERVER="$DIR/llama.cpp/build/bin/llama-server"
if [ ! -x "$SERVER" ]; then
    echo "==> llama.cpp ${LLAMA:0:7}"
    [ -d "$DIR/llama.cpp/.git" ] || git init -q "$DIR/llama.cpp"
    git -C "$DIR/llama.cpp" fetch -q --depth 1 https://github.com/ggml-org/llama.cpp "$LLAMA"
    git -C "$DIR/llama.cpp" checkout -q FETCH_HEAD
    cmake -S "$DIR/llama.cpp" -B "$DIR/llama.cpp/build" -DCMAKE_BUILD_TYPE=Release >/dev/null
    cmake --build "$DIR/llama.cpp/build" --target llama-server -j "$(sysctl -n hw.ncpu)" >/dev/null
fi
"$SERVER" --version 2>&1 | head -1
echo "PDF chat is ready:  ./scripts/ibeto --pdf FILE --web --voice"
