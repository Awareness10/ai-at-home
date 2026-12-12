#!/usr/bin/env bash
# Write the machine-specific configs from their templates (*.in): absolute paths to this
# checkout (@ROOT@) and to node (@NODE@). Re-run after moving the repo or changing node.
#   ./setup.sh            # NODE defaults to `command -v node`
#   NODE=/path/to/node ./setup.sh
# Also links opencode.json, cli.json and AGENTS.md in ~/.config/opencode to opencode/ (LINK_OPENCODE=0 to skip).
set -euo pipefail
cd "$(dirname "$0")"
ROOT=$(pwd)
NODE=${NODE:-$(command -v node || true)}
[[ -x $NODE ]] || { echo "node not found; install it or run NODE=/path/to/node ./setup.sh" >&2; exit 1; }
for f in mcp/mcp.json opencode/opencode.json; do
  sed "s|@ROOT@|$ROOT|g; s|@NODE@|$NODE|g" "$f.in" > "$f"
  echo "wrote $f"
done
if [[ ${LINK_OPENCODE:-1} == 1 ]]; then
  mkdir -p ~/.config/opencode
  ln -sfn "$ROOT/opencode/opencode.json" ~/.config/opencode/opencode.json
  ln -sfn "$ROOT/opencode/cli.json" ~/.config/opencode/cli.json
  # A global AGENTS.md also keeps opencode from loading ~/.claude/CLAUDE.md instead
  if [[ -e ~/.config/opencode/AGENTS.md && ! ~/.config/opencode/AGENTS.md -ef opencode/AGENTS.md ]]; then
    echo "kept your own ~/.config/opencode/AGENTS.md: the model does not get the rules in opencode/AGENTS.md (copy what you want)" >&2
  else
    ln -sfn "$ROOT/opencode/AGENTS.md" ~/.config/opencode/AGENTS.md
  fi
  echo "linked ~/.config/opencode/{opencode.json,cli.json,AGENTS.md}"
fi
