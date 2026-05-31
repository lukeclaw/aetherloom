#!/bin/bash
# Launch aetherloom — closes both terminals on quit

DEBUG_LOG=~/.aetherloom_debug.log
DEV_MODE=${1:-}

# Clear old debug log
> "$DEBUG_LOG"

if [ "$DEV_MODE" = "--dev" ]; then
    # Open debug terminal in a separate window
    osascript <<EOF &
tell application "Terminal"
    activate
    do script "tail -f $DEBUG_LOG; exit"
end tell
EOF
    sleep 2
fi

source .venv/bin/activate
python -m rpg_framework.main

# --- Cleanup after app quits ---

if [ "$DEV_MODE" = "--dev" ]; then
    osascript -e 'tell application "Terminal" to close (every window whose name contains "tail")' 2>/dev/null
fi
osascript -e 'tell application "Terminal" to close front window' 2>/dev/null
