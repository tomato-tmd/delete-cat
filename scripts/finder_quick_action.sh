#!/bin/bash
# Automator: Run Shell Script /bin/bash, pass input "as arguments".
# Set E01_APP_PATH to the actual .app location before pasting into Automator.
set -e
E01_APP_PATH="${E01_APP_PATH:-$HOME/Applications/E01MonsterDeleter.app}"
if [ ! -d "$E01_APP_PATH" ]; then
    /usr/bin/osascript -e 'display alert "请先设置 E01_APP_PATH 为小猫应用的实际路径"'
    exit 1
fi
if [ "$#" -gt 0 ]; then
    # Finder FileOpen events are coalesced by the application. All paths stay quoted.
    /usr/bin/open -a "$E01_APP_PATH" "$@"
else
    /usr/bin/open "$E01_APP_PATH"
fi
