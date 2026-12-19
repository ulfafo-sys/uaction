#!/usr/bin/env fish

# too few arguments
if test (count $argv) -lt 1
    echo "Not enough arguments"
    echo "usage: new <filename> [directory]"
    exit 1
end

set name "$argv[1]"
if test (count $argv) -eq 1
    # no directory specifed, create in src and include directly
    set sourceFile "src/$name.cpp"
    set headerFile "include/$name.hpp"
else
    set dir "$argv[2]"

    set sourceFile "src/$dir/$name.cpp"
    set headerFile "include/$dir/$name.hpp"

    # ensure directories exist
    if not test -d "src/$dir"
        echo "directory not found in src, creating"
        mkdir -p "src/$dir"
    end
    if not test -d "include/$dir"
        echo "directory not found in include, creating"
        mkdir -p "include/$dir"
    end

    if test $name = ""
        echo "no file specifed, only creating directory"
        exit 0
    end
end

# reject bad names
if test -z "$name"; or string match -q '*/*' -- $name; or string match -q '*..*' -- "$name$dir"
    echo "invalid name or directory"
    exit 1
end

# create files if they don't exist
if test -f $sourceFile
    echo "$sourceFile already exists, skipping"
else
    echo "creating file $sourceFile"
    touch $sourceFile
end

if test -f $headerFile
    echo "$headerFile already exists, skipping"
else
    echo "creating file $headerFile"
    touch $headerFile
end