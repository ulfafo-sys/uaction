#!/usr/bin/env fish

# too few arguments
if test (count $argv) -lt 1
    echo "Not enough arguments"
    echo "usage: remove <filename> [directory]"
    exit 1
end

# file extensions from the uaction config, unless they're for another main language
set sourceExts .cpp
set headerExts .hpp
if test "$UACTION_LANGUAGE" = cxx
    set sourceExts (string split -n ' ' -- $UACTION_SOURCE_EXTENSIONS)
    set headerExts (string split -n ' ' -- $UACTION_HEADER_EXTENSIONS)
end

set name "$argv[1]"
# every configured extension is checked, not only the one new files get
if test (count $argv) -eq 1
    # no directory specifed, remove from src and include directly
    set files src/$name$sourceExts include/$name$headerExts
else
    set dir "$argv[2]"

    set files src/$dir/$name$sourceExts include/$dir/$name$headerExts
end

# reject bad names
if test -z "$name"; or string match -q '*/*' -- $name; or string match -q '*..*' -- "$name$dir"
    echo "invalid name or directory"
    exit 1
end

# remove files if they exist
for file in $files
    if test -f $file
        echo "removing $file"
        rm $file
    else
        echo "$file doesn't exist, skipping"
    end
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
