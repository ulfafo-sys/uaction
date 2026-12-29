#!/usr/bin/env fish
# check formatting, then lint
set unformatted (gofmt -l .)
if test (count $unformatted) -gt 0
    echo "not formatted, fix with gofmt -w:" >&2
    printf '    %s\n' $unformatted >&2
    exit 1
end
go vet $argv ./...
