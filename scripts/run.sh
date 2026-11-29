#!/bin/bash
# Run one agent system on one LiveCraft setting with the exact Harbor configuration of the paper.
#
#   scripts/run.sh --agent claude-code|codex --model <model> --setting <setting> [--tasks <set>] [options]
#
# Settings:
#   screen-rt   screenshots + keyboard/mouse, the world runs in real time
#   screen-tb   screenshots + keyboard/mouse, the world pauses between actions
#   basic-rt    Basic tools (what a player can see / do), real time
#   basic-tb    Basic tools, the world pauses while the model thinks
#   macro-rt    Macro tools (full mine-ai MCP: pathfinding, mining, crafting ...)
#   macro-tb    Macro tools, the world pauses while the model thinks
# Task sets (--tasks): stages (survival stages A-H, default), lite (20 Lite maps), full (70 maps),
#   long-horizon (the continuous mainline, 10 h), or a task-name glob such as 'scene-maze-*'.
# Options: --concurrency N (parallel trials, default 8; long-horizon defaults to 1), --attempts K (Harbor -k),
#   --jobs-dir DIR (default ./jobs), --job-name NAME, --effort LEVEL (default medium, as in the paper);
#   anything after -- is passed to `harbor run` unchanged.
#
# Model access comes from your environment (never stored in the tasks): Claude Code reads ANTHROPIC_API_KEY or
# ANTHROPIC_AUTH_TOKEN [+ ANTHROPIC_BASE_URL]; Codex reads OPENAI_API_KEY [+ OPENAI_BASE_URL]. Optional:
# API_ENV=<file> is sourced first. Rendering: LIVECRAFT_GL=auto|egl|software, LIVECRAFT_GPUS=0,1 (visual tasks).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
AGENT= MODEL= SETTING= TASKS=stages N= K= JOBS="$PWD/jobs" NAME= EFFORT=medium EXTRA=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --agent) AGENT=$2; shift 2 ;;
        --model) MODEL=$2; shift 2 ;;
        --setting) SETTING=$2; shift 2 ;;
        --tasks) TASKS=$2; shift 2 ;;
        --concurrency) N=$2; shift 2 ;;
        --attempts) K=$2; shift 2 ;;
        --jobs-dir) JOBS=$2; shift 2 ;;
        --job-name) NAME=$2; shift 2 ;;
        --effort) EFFORT=$2; shift 2 ;;
        --) shift; EXTRA=("$@"); break ;;
        -h|--help) sed -n '2,24p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1 (see --help)" >&2; exit 2 ;;
    esac
done
[[ -n $AGENT && -n $MODEL && -n $SETTING ]] || { echo "Need --agent, --model and --setting (see --help)" >&2; exit 2; }

# Setting -> environment of `harbor run` (read by the task's docker-compose.yaml), as in the paper's run scripts.
case "$SETTING" in
    screen-rt) ENVS=(LIVECRAFT_TIMING=realtime LIVECRAFT_VISUAL_STATE=0); IFACE=visual ;;
    screen-tb) ENVS=(LIVECRAFT_TIMING=step LIVECRAFT_VISUAL_STATE=0); IFACE=visual ;;
    basic-rt)  ENVS=(LIVECRAFT_CODE_TOOLS=limited LIVECRAFT_CODE_TIMING=realtime); IFACE=code ;;
    basic-tb)  ENVS=(LIVECRAFT_CODE_TOOLS=limited LIVECRAFT_CODE_TIMING=step); IFACE=code ;;
    macro-rt)  ENVS=(LIVECRAFT_CODE_TOOLS=full LIVECRAFT_CODE_TIMING=realtime); IFACE=code ;;
    macro-tb)  ENVS=(LIVECRAFT_CODE_TOOLS=full LIVECRAFT_CODE_TIMING=step); IFACE=code ;;
    *) echo "Unknown setting: $SETTING (screen-rt screen-tb basic-rt basic-tb macro-rt macro-tb)" >&2; exit 2 ;;
esac
SUFFIX=; [[ $IFACE == code ]] && SUFFIX=-code
# MCP tool-call timeout: 10 min for the visual tools, 30 min for the code tools (paper values).
if [[ $IFACE == visual ]]; then TOOL_MS=600000; else TOOL_MS=1800000; fi

# Task selection: the task folders of this interface, filtered by name.
DATASET="$ROOT/tasks/$IFACE"
SELECT=()
if [[ -f "$ROOT/tasks/sets/$TASKS.txt" ]]; then
    mapfile -t names < "$ROOT/tasks/sets/$TASKS.txt"
    for t in "${names[@]}"; do SELECT+=(-i "$t$SUFFIX"); done
else
    SELECT=(-i "$TASKS$SUFFIX")
fi
[[ $TASKS == long-horizon ]] && N=${N:-1}
N=${N:-8}
[[ $N =~ ^[1-9][0-9]*$ ]] || { echo "--concurrency must be a positive integer" >&2; exit 2; }

# Map tasks need their worlds (scripts/fetch_maps.py).
missing=0
for t in "$DATASET"/scene-*; do
    [[ -f $t/environment/scene/world.zip ]] || missing=$((missing + 1))
done
if (( missing )) && [[ $TASKS != stages && $TASKS != long-horizon ]]; then
    echo "$missing map tasks have no world yet: run scripts/fetch_maps.py first." >&2; exit 2
fi
for image in livecraft-agent:v2 livecraft-game:v2 livecraft-code:v2; do
    docker image inspect "$image" > /dev/null 2>&1 || { echo "Missing image $image: run scripts/build_images.sh" >&2; exit 2; }
done

H=${HARBOR_BIN:-harbor}
command -v "$H" > /dev/null || { echo "Harbor not found: pip install harbor==0.24.0 (or set HARBOR_BIN)" >&2; exit 2; }
version=$("$H" --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)
[[ $version == 0.24.0 ]] || echo "warning: the paper used Harbor 0.24.0, found ${version:-unknown}" >&2

if [[ -n ${API_ENV:-} ]]; then set -a; source "$API_ENV"; set +a; fi
export PYTHONPATH="$ROOT/harbor${PYTHONPATH:+:$PYTHONPATH}"
C=(--verifier-timeout-multiplier 5 -o "$JOBS" -n "$N" -p "$DATASET" "${SELECT[@]}")
[[ -n $EFFORT && $AGENT != idle ]] && C+=(--ak "reasoning_effort=$EFFORT")
[[ -n $K ]] && C+=(-k "$K")
case "$AGENT" in
    claude-code)
        C=(-a harbor_agents.claude:LiveCraftClaude -m "$MODEL" "${C[@]}"
           --ae ENABLE_TOOL_SEARCH=false --ae API_TIMEOUT_MS=180000 --ae CLAUDE_CODE_MAX_OUTPUT_TOKENS=32768
           --ae CLAUDE_CODE_DISABLE_1M_CONTEXT=1       # the same 200K context window for every model
           --ae "MCP_TOOL_TIMEOUT=$TOOL_MS" --ae "CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT=$TOOL_MS") ;;
    codex)
        export OPENAI_API_KEY=${OPENAI_API_KEY:-${ANTHROPIC_AUTH_TOKEN:-}}
        export LIVECRAFT_CONTEXT_WINDOW=${LIVECRAFT_CONTEXT_WINDOW:-200000}      # the same 200K context window for every model
        export LIVECRAFT_MCP_TOOL_TIMEOUT_SEC=$((TOOL_MS / 1000))
        C=(-a harbor_agents.codex:LiveCraftCodex -m "$MODEL" "${C[@]}" --ak version=0.165.0) ;;
    idle)   # do-nothing agent (lower bound): plays nothing until the time limit; every task should score 0. For a quick
            # pipeline check shorten the limit: scripts/run.sh --agent idle ... -- --agent-timeout-multiplier 0.02
        C=(-a harbor_agents.idle:LiveCraftIdle -m none "${C[@]}") ;;
    *) echo "Unknown agent: $AGENT (claude-code, codex, idle)" >&2; exit 2 ;;
esac
NAME=${NAME:-$AGENT-${MODEL//[\/.]/-}-$SETTING-$TASKS-$(date +%m%d-%H%M)}
NAME=${NAME//\*/x}
mkdir -p "$JOBS"
echo "Job $NAME: $SETTING, tasks '$TASKS', up to $N trials at a time -> $JOBS/$NAME"
exec env "${ENVS[@]}" "$H" run "${C[@]}" --job-name "$NAME" "${EXTRA[@]}"
