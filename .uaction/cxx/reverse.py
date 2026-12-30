#!/usr/bin/env python3

from pathlib import Path
import os
import sys

# file extensions from the uaction config, unless they're for another main language
SOURCE_EXTS = [".cpp"]
HEADER_EXTS = [".hpp"]
if os.environ.get("UACTION_LANGUAGE") == "cxx":
    SOURCE_EXTS = os.environ.get("UACTION_SOURCE_EXTENSIONS", "").split()
    HEADER_EXTS = os.environ.get("UACTION_HEADER_EXTENSIONS", "").split()

def get_cat(file: Path) -> str:
    return file.parent.stem

def print_file_list(file_list: list[Path]) -> None:
    last_cat = ""
    for file in file_list:
        this_cat = get_cat(file)
        if last_cat == "":
            print(f"    {file}")
            last_cat = this_cat
        elif this_cat == last_cat:
            print(f"    {file}")
        else:
            print(f"\n    {file}")
            last_cat = this_cat

def main() -> int:
    argv: list[str] = []
    if not sys.stdin.isatty():
        argv = [line.strip() for line in sys.stdin if line.strip()]
    else:
        argv = sys.argv[1:]

    lines = [Path(line) for line in argv]
    if len(lines) == 0:
        return 0

    source = list(filter(lambda l: l.suffix in SOURCE_EXTS, lines))
    headers = list(filter(lambda l: l.suffix in HEADER_EXTS, lines))
    source.reverse()
    headers.reverse()

    print("    # source")
    print_file_list(source)
    print("\n    # headers")
    print_file_list(headers)

    return 0

if __name__ == "__main__":
    sys.exit(main())