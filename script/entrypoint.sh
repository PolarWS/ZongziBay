#!/bin/sh

export ZONGZIBAY_DATA_DIR="${ZONGZIBAY_DATA_DIR:-/app/config}"
export ZONGZIBAY_UPDATE_DIR="${ZONGZIBAY_UPDATE_DIR:-$ZONGZIBAY_DATA_DIR/updates}"
mkdir -p "$ZONGZIBAY_DATA_DIR"

# Create an empty config file marker so the Python Config class writes to
# /app/config/config.yml (on the volume) instead of /app/config.yml (in-container).
# The Config class merges this empty file with config_default.yml on startup.
if [ ! -f "$ZONGZIBAY_DATA_DIR/config.yml" ]; then
    touch "$ZONGZIBAY_DATA_DIR/config.yml"
fi

stop_child() {
    if [ -n "${CHILD_PID:-}" ]; then
        kill -TERM "$CHILD_PID" 2>/dev/null
        wait "$CHILD_PID"
    fi
    exit 0
}
trap stop_child TERM INT

while :; do
    APP_ROOT=/app
    SLOT=
    if [ -f "$ZONGZIBAY_UPDATE_DIR/state.json" ]; then
        SLOT=$(python -c 'import json,sys; print(json.load(open(sys.argv[1])).get("active_slot") or "")' "$ZONGZIBAY_UPDATE_DIR/state.json" 2>/dev/null)
        case "$SLOT" in
            release-a|release-b)
                if [ -f "$ZONGZIBAY_UPDATE_DIR/$SLOT/app/main.py" ] && [ -f "$ZONGZIBAY_UPDATE_DIR/$SLOT/VERSION" ]; then
                    APP_ROOT="$ZONGZIBAY_UPDATE_DIR/$SLOT"
                    echo "Starting ZongziBay $(cat "$ZONGZIBAY_UPDATE_DIR/$SLOT/VERSION")..."
                fi
                ;;
        esac
    fi
    cd /app
    PYTHONPATH="$APP_ROOT" uvicorn app.main:app --app-dir "$APP_ROOT" --host 0.0.0.0 --port 8000 &
    CHILD_PID=$!
    wait "$CHILD_PID"
    STATUS=$?
    CHILD_PID=
    if [ "$STATUS" -eq 75 ]; then
        continue
    fi
    if [ "$STATUS" -eq 0 ]; then
        exit 0
    fi
    if [ -n "${SLOT:-}" ]; then
        echo "Updated application exited. Rolling back to the previous version."
        PYTHONPATH=/app python - <<'PY' || exit "$STATUS"
import os
from dataclasses import replace
from pathlib import Path

from app.core.update_state import RELEASE_SLOTS, UPDATE_DIR_ENV, UpdateState

directory = Path(os.environ[UPDATE_DIR_ENV])
state = UpdateState.read(directory)
previous = state.previous_slot if state.previous_slot in RELEASE_SLOTS else None
replace(
    state,
    active_slot=previous,
    previous_slot=None,
    phase="error",
    message="新版本启动失败，已自动恢复上一版本",
).write(directory)
PY
    else
        exit 1
    fi
done
