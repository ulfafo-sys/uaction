#!/usr/bin/env fish

# too few arguments
if test (count $argv) -lt 1
    echo "Not enough arguments"
    echo "usage: new <filename> [directory]"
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
# new files get the first extension of each kind (no file if there is none)
if test (count $argv) -eq 1
    # no directory specifed, create in src and include directly
    set sourceFile src/$name$sourceExts[1]
    set headerFile include/$name$headerExts[1]
else
    set dir "$argv[2]"

    set sourceFile src/$dir/$name$sourceExts[1]
    set headerFile include/$dir/$name$headerExts[1]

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
for file in $sourceFile $headerFile
    if test -f $file
        echo "$file already exists, skipping"
    else
        echo "creating file $file"
        touch $file
    end
end
