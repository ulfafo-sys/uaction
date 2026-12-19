#!/usr/bin/env python

from pathlib import Path
import sys
import os

def get_cat(file: Path) -> str:
    return file.parent.stem

def print_file_list(file_list: list[str]) -> None:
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

    source = list(filter(lambda l: l.suffix == ".cpp", lines))
    source.reverse()

    headers = list(filter(lambda l: l.suffix == ".hpp", lines))
    headers.reverse()

    """
    for line in source:
        print(f"    {line}")
    for line in headers:
        print(f"    {line}")
    """

    print("    # source")
    print_file_list(source)
    print("\n    # headers")
    print_file_list(headers)

    return 0

if __name__ == "__main__":
    sys.exit(main())