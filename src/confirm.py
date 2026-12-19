"""Yes/no question before doing something risky."""

import sys

from constants import UActionError, EXIT_CANCELLED


def confirm(question: str, assume_yes: bool) -> None:
    """Return if the user agrees, raise otherwise. Anything but an explicit yes is a no."""
    if assume_yes:
        return
    if not sys.stdin.isatty():
        raise UActionError("Can't ask for confirmation: input is not a terminal", EXIT_CANCELLED,
                            "Add --yes to go ahead without being asked.")
    print(f"{question} [y/N] ", end="", file=sys.stderr, flush=True)
    try:
        answer = input()
    except EOFError:
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        raise UActionError("Cancelled", EXIT_CANCELLED)
