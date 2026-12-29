#!/usr/bin/env bash
# Jump straight to lesson 13 (Agent Teams).
#
#   ./run_s13.sh            full demo
#   ./run_s13.sh 6a|6b|6c   guided labs with ready-made tasks and prompts
#   ./run_s13.sh 3 en       offline exercise from GUIDE.md (1-5, 7)
#   ./run_s13.sh 3          same, from the Vietnamese README.vi.md
#   ./run_s13.sh watch      watch the task board of the latest demo
#
# Demos use MODEL_ID from .env. To override the model for 6a|6b|6c:
#   MODEL=claude-sonnet-5-6 ./run_s13.sh 6a
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
LESSON="$REPO/s13_agent_teams"
PY="$REPO/.venv/bin/python"
DEMOS="$HOME/s13-demos"
cd "$REPO"

setup_venv() {
    if [ ! -x "$PY" ]; then
        echo "Creating .venv..."
        local base=python3
        command -v python3.14 >/dev/null && base=python3.14
        "$base" -m venv .venv
    fi
    if ! "$PY" -c "import anthropic, dotenv" 2>/dev/null; then
        echo "Installing dependencies..."
        "$PY" -m pip install -q -r requirements.txt
    fi
}

run_practice() {
    local block doc=README.vi.md
    [ "${2:-}" = en ] && doc=GUIDE.md
    block="$(awk -v mark="<!-- practice:$1 -->" '
        $0 == mark { found = 1; next }
        found && /^```sh$/ { copy = 1; next }
        copy && /^```$/ { exit }
        copy { print }' "$LESSON/$doc")"
    if [ -z "$block" ]; then
        echo "Exercise $1 not found in $doc" >&2
        exit 1
    fi
    bash -c "$block"
}

# Create a new demo directory (a git repo with one commit) and enter it.
enter_demo_dir() {
    if [ ! -f .env ]; then
        echo "No .env found. Run: cp .env.example .env, then fill in your API key." >&2
        exit 1
    fi
    if ! grep -qE '^ANTHROPIC_API_KEY=.+' .env; then
        echo "No API key set. Open $REPO/.env, paste your key after ANTHROPIC_API_KEY= and save." >&2
        exit 1
    fi
    local dir
    dir="$DEMOS/$(date +%Y%m%d-%H%M%S)"
    mkdir -p "$DEMOS"
    mkdir "$dir"
    cd "$dir"
    git init -q
    echo "# demo" > README.md
    git add README.md
    git commit -qm init
    echo "Demo directory: $dir"
    echo "Watch the task board from another terminal: \"$REPO/run_s13.sh\" watch"
    # Keep agents from installing packages into the system Python.
    export PIP_REQUIRE_VIRTUALENV=1
}

run_lab() {
    enter_demo_dir
    exec "$PY" "$LESSON/lab_runner.py" "$1" "$REPO/.env" "${MODEL:-}"
}

run_demo() {
    enter_demo_dir
    cat <<'EOF'

Enter these one at a time, waiting for Lead to finish before the next:
  1. Create two independent Python modules, calc.py and convert.py, each with its own unittest file. Use a team of two, one module each. Add a final task for USAGE.md that depends on both. Do not install packages.
  2. Go ahead.
  3. Shut down all teammates.
  4. q

EOF
    exec "$PY" "$LESSON/demo_log.py"
}

watch_board() {
    local dir
    dir="$(ls -d "$DEMOS"/*/ 2>/dev/null | tail -1 || true)"
    if [ -z "$dir" ]; then
        echo "No demo found. Run ./run_s13.sh first." >&2
        exit 1
    fi
    while true; do
        clear
        echo "$dir  (Ctrl+C to exit)"
        grep -rhE '"(subject|status|owner)"' "$dir.tasks" 2>/dev/null || echo "No tasks yet"
        sleep 1
    done
}

case "${1:-demo}" in
    demo) setup_venv; run_demo ;;
    6a|6b|6c) setup_venv; run_lab "$1" ;;
    [1-57]) setup_venv; run_practice "$@" ;;
    watch) watch_board ;;
    *) sed -n '2,11s/^# \{0,1\}//p' "$0"; exit 1 ;;
esac
