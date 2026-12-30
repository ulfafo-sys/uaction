#!/usr/bin/env fish
# extra arguments go to cmake, e.g. -DCMAKE_BUILD_TYPE=Debug
cmake -S . -B build \
    -DCMAKE_CXX_COMPILER=clang++ $argv
