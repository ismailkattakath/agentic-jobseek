#!/usr/bin/env bash
# Setup script for the claude.ai cloud environment `evidence-refresh`, which runs the weekly
# evidence-discover routine (routines/evidence-discover.md, docs/adr/0006 § 4b and § 4f).
#
# This file is the environment's setup script AS CODE. The environment's own "setup script" field
# holds ONE line that runs it, from wherever the session clones this repo:
#
#   bash "$(find / -path '*/agentic-jobseek/routines/setup.sh' -print -quit 2>/dev/null)"
#
# Rebuilt 2026-11-29 from ADR-0006 and the routine. The UI copy was the only one, so compare it
# with this file once, then replace it with the line above.
#
# What it sets up (each step is idempotent, so a re-run is safe):
#   1. /opt/fe: a venv with fastembed. The routine runs `--match-python /opt/fe/bin/python`.
#   2. /opt/fastembed-cache: nomic-embed-text-v1.5 (about 523 MB). This is FASTEMBED_CACHE_PATH.
#      The first run took 2 min 56 s (ADR-0006 § 4b), under the ~5 min snapshot limit.
#   3. ~/.claude/agents/evidence-group.md: a SYMLINK to the repo's agent definition, so the cached
#      snapshot never holds a stale copy (ADR-0006 § 4f).
#
# The environment's network allowlist and variables live in the UI. Their one documented home is
# routines/evidence-discover.md § Environment.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
venv=/opt/fe
cache="${FASTEMBED_CACHE_PATH:-/opt/fastembed-cache}"

# 1. fastembed in its own venv (never the system Python), at the version whose vectors were proven
#    matching the local Ollama ones (cosine 1.000000 on 5 texts with fastembed 0.10.0 + onnxruntime
#    1.31.1, measured 2026-12-21; 0.9.1 gave 0.999999-1.000001 on 2026-11-02; scripts/embed.py).
#    A bump re-measures that parity first.
#    pip is the one the venv's Python bundles (ensurepip): no unpinned `--upgrade pip`.
if [ ! -x "$venv/bin/python" ]; then
  python3 -m venv "$venv"
fi
"$venv/bin/python" -m pip install --quiet fastembed==0.10.0 onnxruntime==1.31.1

# 2. the embedding model, cached where the routine reads it
mkdir -p "$cache"
FASTEMBED_CACHE_PATH="$cache" "$venv/bin/python" - <<'PY'
import os
from fastembed import TextEmbedding

m = TextEmbedding("nomic-ai/nomic-embed-text-v1.5", max_length=2048, cache_dir=os.environ["FASTEMBED_CACHE_PATH"])
v = next(iter(m.embed(["search_query: setup check"])))
print(f"fastembed ok: nomic-embed-text-v1.5, dim {len(v)}")
PY

# 3. the drafter agent at user scope, as a symlink
mkdir -p "$HOME/.claude/agents"
ln -sfn "$repo/.claude/agents/evidence-group.md" "$HOME/.claude/agents/evidence-group.md"
echo "agent linked: $HOME/.claude/agents/evidence-group.md -> $repo/.claude/agents/evidence-group.md"
