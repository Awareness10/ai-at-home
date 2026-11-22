#!/usr/bin/env bash
# Build the llama.cpp that run.sh needs: upstream master pinned at BASE plus patches/llama.cpp-inkling.patch,
# on a local branch `inkling` in ./llama.cpp (cloned if missing). The patch is, in order:
#   - PR #32740 at be0bf1fb: flash attention with a compact indexed bias (CUDA) + the Inkling 2 graph using it.
#     Without it Inkling builds its relative-position bias as a dense tensor of ~200 B x context x ubatch
#     (51 GB at 128K / ubatch 2048), and 64K context cannot load on 16 GB. Later versions of the PR moved the
#     CUDA kernel and the Inkling wiring to a follow-up PR, so this exact commit is pinned.
#   - PR #32218 at 5ca78f59: Inkling 2 DSpark drafter (llama.cpp side + convert_hf_to_gguf.py --dspark).
#   - One line in src/models/dspark.cpp: size markov_w1 from the tensor, which is padded to 201024 rows
#     while the vocabulary has 200058 tokens.
# When both PRs are merged upstream, drop the patch and build plain master.
#
# Usage: scripts/build-llama.sh            (CUDA_ARCH=89 for RTX 40; JOBS=$(nproc))
#        REGEN=1 scripts/build-llama.sh    (rewrite the patch from the current `inkling` branch instead)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
BASE=8d60873dfb8619f2b5ed31adfbab07cccb40db5c
PATCH=$ROOT/patches/llama.cpp-inkling.patch
[[ -d /opt/cuda/bin ]] && export PATH=/opt/cuda/bin:$PATH

if [[ ! -d llama.cpp/.git ]]; then
  git clone https://github.com/ggml-org/llama.cpp llama.cpp
fi
cd llama.cpp

if [[ ${REGEN:-0} == 1 ]]; then
  git diff --binary "$BASE" inkling > "$PATCH"
  echo "wrote $PATCH from branch inkling"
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
if [[ $(git rev-parse -q --verify "inkling^{tree}" || true) != "$want" ]]; then
  git checkout -q -B inkling "$BASE"
  git apply --index "$PATCH"
  git -c user.name=ai-at-home -c user.email=ai-at-home@localhost commit -q \
    -m "ai-at-home: PR #32740 @be0bf1fb + PR #32218 @5ca78f59 + dspark padded-vocab fix"
  echo "branch inkling = $BASE + $(basename "$PATCH")"
else
  git checkout -q inkling
  echo "branch inkling is up to date"
fi

cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES="${CUDA_ARCH:-89}" -DCMAKE_BUILD_TYPE=Release >/dev/null
cmake --build build -j "${JOBS:-$(nproc)}" --target llama-server llama-quantize llama-bench
echo "built $(./build/bin/llama-server --version 2>&1 | grep -m1 version)"
