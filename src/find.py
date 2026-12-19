import difflib
from pathlib import Path

from constants import UActionError, IGNORED_SUFFIXES, EXIT_ACTION_NOT_FOUND

SKIPPED_DIRS = {"__pycache__", "node_modules"}


def _is_candidate(path: Path) -> bool:
    name = path.name
    if name.startswith(".") or name.endswith(IGNORED_SUFFIXES):
        return False
    return path.is_file()  # follows symlinks; broken links are skipped


def action_name(rel: Path) -> str:
    """'ci/test.sh' -> 'ci/test'. Only the last suffix is dropped, so 'build.release.sh' -> 'build.release'."""
    return rel.with_suffix("").as_posix() if rel.suffix else rel.as_posix()


def list_actions(folder: Path, allow_subfolders: bool = True) -> dict[str, list[Path]]:
    """Map action names to the files providing them, sorted by name."""
    if not folder.is_dir():
        raise UActionError(
            f"Action folder does not exist: {folder}", EXIT_ACTION_NOT_FOUND,
            "Create it, or point runner.actionfolder somewhere else.",
        )

    found: dict[str, list[Path]] = {}

    def walk(directory: Path) -> None:
        try:
            entries = sorted(directory.iterdir())
        except PermissionError:
            return
        for entry in entries:
            if entry.is_dir():
                if allow_subfolders and not entry.name.startswith(".") and entry.name not in SKIPPED_DIRS:
                    walk(entry)
            elif _is_candidate(entry):
                name = action_name(entry.relative_to(folder))
                found.setdefault(name, []).append(entry)

    walk(folder)
    return dict(sorted(found.items()))


def find_action(name: str, folder: Path, allow_subfolders: bool = True) -> Path:
    """Find the script for an action, by name ('build') or exact file name ('build.sh')."""
    name = name.strip().strip("/")
    if not name:
        raise UActionError("Empty action name", EXIT_ACTION_NOT_FOUND)

    actions = list_actions(folder, allow_subfolders)

    # 1. Exact file name, e.g. `uaction build.sh` when build.sh and build.py both exist.
    #    Matched against the listing, so names like '../x' can never escape the folder.
    for files in actions.values():
        for f in files:
            if f.relative_to(folder).as_posix() == name:
                return f

    # 2. Name without extension.
    matches = actions.get(name, [])
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        options = ", ".join(m.relative_to(folder).as_posix() for m in matches)
        raise UActionError(
            f"Action '{name}' is ambiguous, it matches: {options}", EXIT_ACTION_NOT_FOUND,
            f"Run it by its file name, e.g. `uaction {matches[0].relative_to(folder).as_posix()}`.",
        )

    # 3. Nothing found: suggest something useful.
    if not actions:
        hint = f"The action folder {folder} is empty."
    else:
        close = difflib.get_close_matches(name, actions.keys(), n=3, cutoff=0.6)
        if close:
            hint = "Did you mean: " + ", ".join(close) + "?"
        else:
            hint = "Available actions: " + ", ".join(actions.keys())
    raise UActionError(f"Action '{name}' not found in {folder}", EXIT_ACTION_NOT_FOUND, hint)
