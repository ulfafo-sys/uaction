#!/usr/bin/env fish
# remove build output, but keep node_modules
if test -d dist
    rm -rI --verbose dist
end
