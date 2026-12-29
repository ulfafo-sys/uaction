#!/usr/bin/env fish
# remove build output and caches, but keep .venv
set targets
for dir in build dist .pytest_cache src/*.egg-info (find src tests -name __pycache__ -type d 2>/dev/null)
    test -d $dir; and set -a targets $dir
end
if test (count $targets) -gt 0
    rm -rI --verbose $targets
end
