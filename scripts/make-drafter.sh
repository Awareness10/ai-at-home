#!/usr/bin/env bash
# Make the DSpark drafter GGUF that run.sh uses (models/inkling-2-mini/dspark-Inkling-2-Mini-Q4_0.gguf).
#
# Why not download one: the published drafter GGUFs (unsloth, drofn, IsValorum) were converted with an
# older version of llama.cpp PR #32218 and lack `markov_w2`, so the current PR refuses to load them.
# This converts Thinking Machines' original drafter (mtp.safetensors) with the PR's own script. The
# conversion folds the drafter's output head into the target's unembedding, so it also needs that one
# tensor (and embed_norm) from the 19.5 GB checkpoint; scripts/fetch_tensors.py gets only those bytes.
#
# Needs: the patched llama.cpp (scripts/build-llama.sh), uv, ~2 GB of downloads, ~3 GB of temp space.
# Q4_0 accepts drafts as well as Q8_0 (43% vs 45% in bench/speed.py) at half the size (220 vs 404 MB).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
REV=b85c3cfa615fc413cc9af3379f491b963f3b586a    # thinkingmachines/Inkling-2-Mini, pinned
URL=https://huggingface.co/thinkingmachines/Inkling-2-Mini/resolve/$REV
OUT=$ROOT/models/inkling-2-mini/dspark-Inkling-2-Mini-${QUANT:-Q4_0}.gguf
WORK=$(mktemp -d "${TMPDIR:-/tmp}/inkling-drafter.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
[[ -x llama.cpp/build/bin/llama-quantize ]] || { echo "build llama.cpp first: scripts/build-llama.sh" >&2; exit 1; }

echo "== downloading config, tokenizer and mtp.safetensors"
mkdir -p "$WORK/Inkling-2-Mini/tiktoken"
for f in config.json generation_config.json chat_template.jinja special_tokens_map.json tokenizer.json \
         tokenizer_config.json processor_config.json hf_quant_config.json mtp.safetensors tiktoken/tokenizer.model; do
  curl -sfL -o "$WORK/Inkling-2-Mini/$f" "$URL/$f"
done
echo "7c3b651317f01f73bcf4e1dceba66ef8b7e1a1eac6bc171e882e690a4b10a1d2  $WORK/Inkling-2-Mini/mtp.safetensors" | sha256sum -c --quiet

echo "== fetching the target's unembedding and embed_norm (range requests)"
python3 -I scripts/fetch_tensors.py "$URL/model-00001-of-00001.safetensors" \
  "$WORK/Inkling-2-Mini/model-00001-of-00001.safetensors" model.llm.unembed.weight model.llm.embed_norm.weight

echo "== converting (CPU-only torch, venv in scripts/.venv)"
VENV=$ROOT/scripts/.venv
if [[ ! -x $VENV/bin/python ]]; then
  uv venv -q -p 3.12 "$VENV"
  uv pip install -q -p "$VENV/bin/python" --index-url https://download.pytorch.org/whl/cpu \
    --extra-index-url https://pypi.org/simple torch numpy safetensors sentencepiece transformers tiktoken protobuf
fi
"$VENV/bin/python" llama.cpp/convert_hf_to_gguf.py "$WORK/Inkling-2-Mini" --dspark --outtype f16 \
  --outfile "$WORK/dspark-f16.gguf" 2>&1 | grep -E "successfully|Error" || true
[[ -s $WORK/dspark-f16.gguf ]] || { echo "conversion failed" >&2; exit 1; }

echo "== quantizing to ${QUANT:-Q4_0}"
mkdir -p "$(dirname "$OUT")"
llama.cpp/build/bin/llama-quantize "$WORK/dspark-f16.gguf" "$OUT" "${QUANT:-Q4_0}" 2>&1 | tail -1
ls -l "$OUT"
