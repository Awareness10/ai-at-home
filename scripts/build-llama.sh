#!/usr/bin/env bash
# Build the llama.cpp that run.sh needs: upstream master pinned at BASE plus patches/llama.cpp-dspark-vocab.patch,
# on a local branch `ai-at-home` in ./llama.cpp (cloned if missing).
#   - BASE has Qwen4 (PR #33626 + MTP fixes, sparse-attention CUDA kernels), the GPU expert cache
#     (--moe-cache-mib) and everything Inkling 2 needs (indexed flash-attention bias, DSpark drafter).
#   - The patch is one line in src/models/dspark.cpp: size markov_w1 from the tensor, which is padded to 201024
#     rows while Inkling's vocabulary has 200058 tokens. Without it our DSpark drafter (scripts/make-drafter.sh)
#     fails to load. Only MODEL=inkling needs it.
# The previous build (Nov 22: 8d60873d + PRs #32740/#32218 as a patch) is tag pre-qwen4-2026-12-09 in ./llama.cpp.
#
# Usage: scripts/build-llama.sh            (CUDA_ARCH=89 for RTX 40; JOBS=$(nproc))
#        REGEN=1 scripts/build-llama.sh    (rewrite the patch from the current `ai-at-home` branch instead)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
BASE=5e01c729d7460409158a8b3c7e97c2056106d4de
PATCH=$ROOT/patches/llama.cpp-dspark-vocab.patch
[[ -d /opt/cuda/bin ]] && export PATH=/opt/cuda/bin:$PATH

if [[ ! -d llama.cpp/.git ]]; then
  git clone https://github.com/ggml-org/llama.cpp llama.cpp
fi
cd llama.cpp

if [[ ${REGEN:-0} == 1 ]]; then
  git diff --binary "$BASE" ai-at-home > "$PATCH"
  echo "wrote $PATCH from branch ai-at-home"
  exit 0
fi

if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "llama.cpp has uncommitted changes; commit or stash them first" >&2
  exit 1
fi
git cat-file -e "$BASE^{commit}" 2>/dev/null || git fetch origin "$BASE"
# Rebuild the branch only when it differs from BASE + patch (so reruns don't touch the build)
want=$(git rev-parse "$BASE^{tree}")
tmp_index=$(mktemp); trap 'rm -f "$tmp_index"' EXIT
GIT_INDEX_FILE=$tmp_index git read-tree "$BASE"
GIT_INDEX_FILE=$tmp_index git apply --cached "$PATCH"
want=$(GIT_INDEX_FILE=$tmp_index git write-tree)
if [[ $(git rev-parse -q --verify "ai-at-home^{tree}" || true) != "$want" ]]; then
  git checkout -q -B ai-at-home "$BASE"
  git apply --index "$PATCH"
  git -c user.name=ai-at-home -c user.email=ai-at-home@localhost commit -q \
    -m "ai-at-home: dspark padded-vocab fix"
  echo "branch ai-at-home = $BASE + $(basename "$PATCH")"
else
  git checkout -q ai-at-home
  echo "branch ai-at-home is up to date"
fi

cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES="${CUDA_ARCH:-89}" -DCMAKE_BUILD_TYPE=Release >/dev/null
cmake --build build -j "${JOBS:-$(nproc)}" --target llama-server llama-quantize llama-bench llama-gguf-split
echo "built $(./build/bin/llama-server --version 2>&1 | grep -m1 version)"
