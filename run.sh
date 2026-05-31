#!/bin/bash
# Launch aetherloom — both terminals close cleanly on quit

DEBUG_LOG=~/.aetherloom_debug.log
DEV_MODE=${1:-}

> "$DEBUG_LOG"

if [ "$DEV_MODE" = "--dev" ]; then
    osascript -e "tell application \"Terminal\" to do script \"tail -f $DEBUG_LOG\"" > /dev/null 2>&1
    sleep 2
fi

source .venv/bin/activate

if [ "$DEV_MODE" = "--dev" ]; then
    (
        while kill -0 $PPID 2>/dev/null; do sleep 1; done
        osascript -e "tell application \"Terminal\" to close (every window whose name contains \"tail\")" 2>/dev/null
    ) &
fi

exec python -m rpg_framework.main
