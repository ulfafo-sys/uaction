"""`uaction --init`: set up a workspace with the default config and template actions."""

import json
import re
import shutil
import stat
import sys
import tomllib
from pathlib import Path

from constants import (
    UActionError, DEFAULT_CONFIG_PATH, DEFAULT_LANGUAGE, WORKSPACE_CONFIG_NAMES, INIT_CONFIG_NAME,
    IGNORED_SUFFIXES, EXIT_OK, EXIT_CONFIG_ERROR,
)
import find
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


def _language(rel: Path) -> str | None:
    """The language a template belongs to: its top folder, or None for the shared ones."""
    return rel.parts[0] if len(rel.parts) > 1 else None


def template_languages() -> list[str]:
    """Languages `--init` accepts: the subfolders of the template action folder."""
    source = INSTALL_DIR / _default_action_folder()
    if not source.is_dir():
        return []
    return sorted(path.name for path in source.iterdir()
                  if path.is_dir() and not path.name.startswith(".") and path.name not in SKIPPED_NAMES)


def _configured_language(config_path: Path) -> str | None:
    """runner.language as written in an existing config, or None if it isn't set there."""
    runner = parse.read_toml(config_path).get("runner")
    value = runner.get("language") if isinstance(runner, dict) else None
    return value.strip() or None if isinstance(value, str) else None


def _place_templates(templates: list[Path], source: Path, languages: list[str],
                     main: str | None) -> list[tuple[Path, Path]]:
    """Pick the templates to copy, each with its path inside the new action folder.

    The main language's actions go directly in the folder, next to the shared ones. If both have
    an action of the same name, the language's own one is used.
    """
    shared: list[tuple[Path, Path]] = []
    placed: list[tuple[Path, Path]] = []
    for src in templates:
        rel = src.relative_to(source)
        language = _language(rel)
        if language is None:
            shared.append((src, rel))
        elif not languages or language in languages:
            placed.append((src, rel.relative_to(language) if language == main else rel))
    names = {find.action_name(rel) for _, rel in placed}
    return placed + [(src, rel) for src, rel in shared if find.action_name(rel) not in names]


def _set_language(config_text: str, language: str) -> str:
    """Set runner.language in the text of the default config, keeping its comments."""
    line = f"language = {json.dumps(language)}"  # a JSON string is also a valid TOML string
    text, count = re.subn(r"^language\s*=.*$", lambda _: line, config_text, count=1, flags=re.MULTILINE)
    if not count:
        # The default config leaves it out, so add it at the top of [runner].
        text, count = re.subn(r"^\[runner\].*$", lambda m: f"{m[0]}\n{line}", config_text,
                              count=1, flags=re.MULTILINE)
    return text if count else f"{config_text.rstrip()}\n\n[runner]\n{line}\n"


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


def init_workspace(target: Path, languages: list[str]) -> int:
    """Copy the default config and template actions into target. Never overwrites anything.

    With languages given, only their actions and the shared ones are copied; otherwise all are.
    The first is the main language: its actions go directly in the action folder instead of a
    subfolder, and it becomes runner.language in a newly created config. If an existing config
    already sets a language, that one stays the main language.
    """
    target = target.resolve()
    if target == INSTALL_DIR.resolve():
        raise UActionError(
            "This is uaction' own folder; its config and actions are the templates",
            EXIT_CONFIG_ERROR, "Run --init from the project you want to set up.",
        )

    # Checked before anything is written, so a typo doesn't leave a half set up folder.
    available = template_languages()
    unknown = [lang for lang in languages if lang not in available]
    if unknown:
        raise UActionError(
            f"No template actions for: {', '.join(unknown)}", EXIT_CONFIG_ERROR,
            f"Available languages: {', '.join(available) or 'none'}",
        )

    main = languages[0] if languages else None
    created: list[str] = []
    skipped: list[str] = []

    # 1. Config file, unless the folder already has one under any accepted name.
    existing = [n for n in WORKSPACE_CONFIG_NAMES if (target / n).is_file()]
    if existing:
        skipped.append(existing[0])
        configured = _configured_language(target / existing[0])
        if main and configured:
            main = configured
        elif main and main != DEFAULT_LANGUAGE:
            print(f'uaction: note: {existing[0]} sets no language, so actions are told "{DEFAULT_LANGUAGE}". '
                  f'Add `language = "{main}"` under [runner] to change that.', file=sys.stderr)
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
        text = "".join(lines).lstrip("\n")
        if main:
            text = _set_language(text, main)
        _write_new(target / INIT_CONFIG_NAME, CONFIG_HEADER + text)
        created.append(INIT_CONFIG_NAME)

    # 2. Template actions, file by file, so an existing action folder only gets what it's missing.
    folder_name = _default_action_folder()
    source = INSTALL_DIR / folder_name
    dest_folder = target / folder_name
    templates = _template_files(source)
    if not templates:
        print(f"uaction: note: no template actions found in {source}", file=sys.stderr)
    filled = {_language(path.relative_to(source)) for path in templates}
    for lang in dict.fromkeys(languages):
        if lang not in filled:
            print(f"uaction: note: there are no template actions for {lang} yet", file=sys.stderr)
    # Actions the folder already has. Another file with the same name would make them ambiguous.
    present = find.list_actions(dest_folder) if dest_folder.is_dir() else {}
    for src, rel in _place_templates(templates, source, languages, main):
        dest = dest_folder / rel
        shown = (Path(folder_name) / rel).as_posix()
        same_name = present.get(find.action_name(rel), [])
        if dest.exists() or same_name:
            kept = [shown] if dest.exists() else [f.relative_to(target).as_posix() for f in same_name]
            skipped += [name for name in kept if name not in skipped]
            continue
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            make_executable_if_script(dest)
        except OSError as err:
            raise UActionError(f"Can't create {dest}: {err.strerror}", EXIT_CONFIG_ERROR) from err
        created.append(shown)
    dest_folder.mkdir(exist_ok=True)  # even if there was nothing to copy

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
