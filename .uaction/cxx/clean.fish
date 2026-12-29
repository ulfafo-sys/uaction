#!/usr/bin/env fish
if test -d "./build"
    rm -rI --verbose ./build
end
if test -e "./main"
    rm -I --verbose ./main
end
