#!/usr/bin/env fish

# too few arguments
if test (count $argv) -lt 1
    echo "usage: new <filename> [directory]" >&2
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

# reject bad names, before anything is created
if string match -q '*/*' -- $name; or string match -q '*..*' -- "$name$dir"; or test -z "$name$dir"
    echo "invalid name or directory" >&2
    exit 1
end

# ensure directories exist
for folder in (path normalize "src/$dir" "include/$dir")
    if not test -d $folder
        echo "creating directory $folder"
        mkdir -p $folder; or exit 1
    end
end

if test -z "$name"
    echo "no file specified, only creating directories"
    exit 0
end

# new files get the first extension of each kind (no file if there is none)
set files (path normalize "src/$dir/$name"$sourceExts[1] "include/$dir/$name"$headerExts[1])

# create files if they don't exist
for file in $files
    if test -f $file
        echo "$file already exists, skipping"
    else
        echo "creating file $file"
        touch $file; or exit 1
    end
end
