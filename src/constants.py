from pathlib import Path
from typing import Any, TypeAlias

Config: TypeAlias = dict[str, Any]

# Shipped defaults, used for any option the workspace config leaves out.
DEFAULT_CONFIG_PATH: Path = Path(__file__).resolve().parent.parent / "config.toml"

# Workspace config file names, searched for from the current directory upwards.
WORKSPACE_CONFIG_NAMES: tuple[str, ...] = ("uaction.toml", ".uaction.toml")

# Name of the config file `--init` creates.
INIT_CONFIG_NAME = "uaction.toml"

# Used when runner.language is empty.
DEFAULT_LANGUAGE = "cxx"

# Files in the action folder that are never treated as actions.
IGNORED_SUFFIXES: tuple[str, ...] = ("~", ".bak", ".swp", ".swo", ".orig", ".pyc")

# Exit codes used by the runner itself (actions return their own codes).
EXIT_OK = 0
EXIT_CANCELLED = 1          # the user said no to a confirmation
EXIT_ACTION_NOT_FOUND = 2
EXIT_CONFIG_ERROR = 3
EXIT_CANNOT_EXECUTE = 126   # same meaning as in POSIX shells
EXIT_INTERPRETER_MISSING = 127
EXIT_TIMEOUT = 124          # same as GNU `timeout`
EXIT_INTERRUPTED = 130      # 128 + SIGINT


class UActionError(Exception):
    """An error the runner reports to the user and exits on, with an exit code."""

    def __init__(self, message: str, exit_code: int = 1, hint: str | None = None):
        super().__init__(message)
        self.exit_code = exit_code
        self.hint = hint
