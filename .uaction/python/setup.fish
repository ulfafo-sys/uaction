#!/usr/bin/env fish
# create .venv and install the project into it, with the tools the other scripts use
# extra arguments go to pip, e.g. -r requirements.txt
if not test -d .venv
    python3 -m venv .venv; or exit 1
end
.venv/bin/python -m pip install --editable . build pytest $argv
