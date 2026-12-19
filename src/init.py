"""`uaction --init`: set up a workspace with the default config and template actions."""

import shutil
import stat
import sys
import tomllib
from pathlib import Path

from constants import (
    UActionError, DEFAULT_CONFIG_PATH, WORKSPACE_CONFIG_NAMES, INIT_CONFIG_NAME,
    IGNORED_SUFFIXES, EXIT_OK, EXIT_CONFIG_ERROR,
)
import parse

INSTALL_DIR = DEFAULT_CONFIG_PATH.parent
SKIPPED_NAMES = {"__pycache__", ".git", ".DS_Store"}

CONFIG_HEADER = """\
# uaction workspace config, created by `uaction --init`.
# Anything you delete from here falls back to the defaults in uaction' own config.toml.

"""


def _default_action_folder() -> str:
    """The action folder name from the default config (literal value, e.g. ".uaction")."""
    try:
        with open(DEFAULT_CONFIG_PATH, "rb") as f:
            value = tomllib.load(f).get("runner", {}).get("actionfolder", ".uaction")
    except (OSError, tomllib.TOMLDecodeError):
        return ".uaction"
    # A value with variables in it can't be used as a plain folder name here.
    return value if isinstance(value, str) and value and "$" not in value else ".uaction"


def _template_files(folder: Path) -> list[Path]:
    """Files to copy from the template action folder, skipping editor and cache junk."""
    if not folder.is_dir():
        return []
    files: list[Path] = []
    for path in sorted(folder.rglob("*")):
        rel = path.relative_to(folder)
        if any(part in SKIPPED_NAMES or part.startswith(".") for part in rel.parts):
            continue
        if path.name.endswith(IGNORED_SUFFIXES) or not path.is_file():
            continue
        files.append(path)
    return files


def make_executable_if_script(path: Path) -> None:
    """Scripts with a shebang get execute permission wherever they're readable."""
    with open(path, "rb") as f:
        if f.read(2) != b"#!":
            return
    mode = path.stat().st_mode
    if mode & stat.S_IRUSR:
        mode |= stat.S_IXUSR
    if mode & stat.S_IRGRP:
        mode |= stat.S_IXGRP
    if mode & stat.S_IROTH:
        mode |= stat.S_IXOTH
    path.chmod(mode)


def init_workspace(target: Path) -> int:
    """Copy the default config and template actions into target. Never overwrites anything."""
    target = target.resolve()
    if target == INSTALL_DIR.resolve():
        raise UActionError(
            "This is uaction' own folder; its config and actions are the templates",
            EXIT_CONFIG_ERROR, "Run --init from the project you want to set up.",
        )

    created: list[str] = []
    skipped: list[str] = []

    # 1. Config file, unless the folder already has one under any accepted name.
    existing = [n for n in WORKSPACE_CONFIG_NAMES if (target / n).is_file()]
    if existing:
        skipped.append(existing[0])
    else:
        try:
            default_text = DEFAULT_CONFIG_PATH.read_text()
        except OSError as err:
            raise UActionError(f"Can't read the default config {DEFAULT_CONFIG_PATH}: {err.strerror}",
                                EXIT_CONFIG_ERROR) from err
        # Drop the default file's own opening line(s) describing itself as the default config.
        lines = default_text.splitlines(keepends=True)
        while lines and (lines[0].lower().startswith("# default config") or lines[0].strip() == "#"):
            lines.pop(0)
        _write_new(target / INIT_CONFIG_NAME, CONFIG_HEADER + "".join(lines).lstrip("\n"))
        created.append(INIT_CONFIG_NAME)

    # 2. Template actions, file by file, so an existing action folder only gets what it's missing.
    folder_name = _default_action_folder()
    source = INSTALL_DIR / folder_name
    dest_folder = target / folder_name
    templates = _template_files(source)
    if not templates:
        print(f"uaction: note: no template actions found in {source}", file=sys.stderr)
    for src in templates:
        rel = src.relative_to(source)
        dest = dest_folder / rel
        shown = (Path(folder_name) / rel).as_posix()
        if dest.exists():
            skipped.append(shown)
            continue
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            make_executable_if_script(dest)
        except OSError as err:
            raise UActionError(f"Can't create {dest}: {err.strerror}", EXIT_CONFIG_ERROR) from err
        created.append(shown)
    if not templates:
        dest_folder.mkdir(exist_ok=True)

    # 3. Report.
    print(f"Initialised uaction workspace in {target}")
    for name in created:
        print(f"  created  {name}")
    for name in skipped:
        print(f"  kept     {name} (already exists)")
    if not created:
        print("Nothing new to add; this folder was already set up.")

    parent_config = parse.find_workspace_config(target.parent) if target.parent != target else None
    if parent_config is not None:
        print(f"Note: this is inside the workspace of {parent_config}. "
              f"From here on, this folder's own config is used instead.")
    return EXIT_OK


def _write_new(path: Path, text: str) -> None:
    """Create a file, failing instead of overwriting if it appeared in the meantime."""
    try:
        with open(path, "x") as f:
            f.write(text)
    except FileExistsError as err:
        raise UActionError(f"{path} already exists", EXIT_CONFIG_ERROR) from err
    except OSError as err:
        raise UActionError(f"Can't create {path}: {err.strerror}", EXIT_CONFIG_ERROR) from err
