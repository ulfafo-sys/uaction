#!/usr/bin/env fish
# build the sdist and wheel into dist/
if not test -x .venv/bin/python
    echo "no .venv, run the setup action first" >&2
    exit 1
end
.venv/bin/python -m build $argv
