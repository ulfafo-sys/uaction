#!/usr/bin/env fish

# too few arguments
if test (count $argv) -lt 1
    echo "Not enough arguments"
    echo "usage: remove <filename> [directory]"
    exit 1
end

set name "$argv[1]"
if test (count $argv) -eq 1
    # no directory specifed, remove from src and include directly
    set sourceFile "src/$name.cpp"
    set headerFile "include/$name.hpp"
else
    set dir "$argv[2]"

    set sourceFile "src/$dir/$name.cpp"
    set headerFile "include/$dir/$name.hpp"
end

# reject bad names
if test -z "$name"; or string match -q '*/*' -- $name; or string match -q '*..*' -- "$name$dir"
    echo "invalid name or directory"
    exit 1
end

# remove files if they exist
if test -f $sourceFile
    echo "removing $sourceFile"
    rm $sourceFile
else
    echo "$sourceFile doesn't exist, skipping"
end
if test -f $headerFile
    echo "removing $headerFile"
    rm $headerFile
else
    echo "$headerFile doesn't exist, skipping"
end

# remove the directories if that left them empty (never src/ or include/ themselves)
if set -q dir; and test -n "$dir"
    for folder in "src/$dir" "include/$dir"
        if test -d $folder; and test (count (find $folder -mindepth 1)) -eq 0
            echo "$folder is empty, removing"
            rmdir $folder
        end
    end
end
