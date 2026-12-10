#!/bin/sh
# Start (or reuse) the local OpenAI-compatible gateway that reads heterogeneous official pages.
set -eu

PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
CLI2API_REPO=${CLI2API_REPO:-"$PROJECT_DIR/../cli2api"}
MODEL=gpt-6.2-sol-high

if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8003/v1/models \
    | python3 -c 'import json,sys; sys.exit(0 if any(m.get("id")=="'"$MODEL"'" for m in json.load(sys.stdin)["data"]) else 1)' 2>/dev/null; then
  echo "Model gateway is ready: http://127.0.0.1:8003/v1"
  exit 0
fi

if [ ! -f "$CLI2API_REPO/dist/cli.js" ]; then
  echo "cli2api build not found. Set CLI2API_REPO and run npm run build in that repository." >&2
  exit 1
fi

export CLI2API_HOME="$PROJECT_DIR/data/cli2api"
mkdir -p "$PROJECT_DIR/data/llm-workspace"
exec node "$CLI2API_REPO/dist/cli.js" codex gpt-6.2-sol high --port 8003 --name paper-deadlines-gpt62 \
  --workspace "$PROJECT_DIR/data/llm-workspace" -d
