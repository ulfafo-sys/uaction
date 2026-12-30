#!/usr/bin/env fish
# extra arguments go to pytest, e.g. -k name
if not test -x .venv/bin/python
    echo "no .venv, run the setup action first" >&2
    exit 1
end
.venv/bin/python -m pytest $argv
