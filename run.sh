#!/bin/sh

main=$HOME/projects/uaction/src/main.py
if [ ! -e "$main" ]; then
    echo "uaction not found at $main" >&2
    exit 1
fi

if [ ! -x "$main" ]; then
    echo "warning: $main not executable" >&2
    echo "fix with: chmod +x $main" >&2
    exec python3 "$main" "$@"
fi

exec "$main" "$@"
