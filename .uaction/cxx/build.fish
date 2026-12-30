#!/usr/bin/env fish
# extra arguments go to cmake, e.g. --target main
if not test -d build
    echo "no build directory, run the configure action first" >&2
    exit 1
end
cmake --build build --parallel (nproc) $argv
