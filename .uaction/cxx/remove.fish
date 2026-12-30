#!/usr/bin/env fish

# too few arguments
if test (count $argv) -lt 1
    echo "usage: remove <filename> [directory]" >&2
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
set dir "$argv[2]" # empty if not given: use src and include directly

# reject bad names
if test -z "$name"; or string match -q '*/*' -- $name; or string match -q '*..*' -- "$name$dir"
    echo "invalid name or directory" >&2
    exit 1
end

# every configured extension is checked, not only the one new files get
set files (path normalize "src/$dir/$name"$sourceExts "include/$dir/$name"$headerExts)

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
if test -n "$dir"
    for folder in (path normalize "src/$dir" "include/$dir")
        contains -- $folder src include; and continue
        if test -d $folder; and test (count (find $folder -mindepth 1)) -eq 0
            echo "$folder is empty, removing"
            rmdir $folder
        end
    end
end
