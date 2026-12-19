"""`uaction --new NAME`: create a new action script in the workspace's action folder."""

import shlex
from pathlib import Path, PurePosixPath

from constants import UActionError, IGNORED_SUFFIXES, EXIT_OK, EXIT_CONFIG_ERROR
import find
import parse
from init import make_executable_if_script

# Interpreter for a new script whose name has no extension.
DEFAULT_INTERPRETER = "sh"


def _shebang_for(ext: str, config: parse.LoadedConfig) -> str:
    """A shebang line running the interpreter configured for ext."""
    if not ext:
        command = [DEFAULT_INTERPRETER]
    else:
        interpreters = config.data["interpreters"]
        if ext not in interpreters:
            known = ", ".join(sorted(interpreters)) or "none"
            raise UActionError(
                f"No interpreter is set for '{ext}' files", EXIT_CONFIG_ERROR,
                f"Add it under [interpreters] in your config, or use one of: {known}.",
            )
        value = interpreters[ext]
        command = [str(v) for v in value] if isinstance(value, list) else shlex.split(value)
        if not command:
            raise UActionError(f'interpreters."{ext}" is empty', EXIT_CONFIG_ERROR)

    if command[0].startswith("/"):
        return "#!" + " ".join(command)
    # `env -S` is needed to pass more than one word through a shebang.
    return "#!/usr/bin/env " + ("-S " if len(command) > 1 else "") + " ".join(command)


def _check_name(name: str, allow_subfolders: bool) -> PurePosixPath:
    rel = PurePosixPath(name.strip())
    if not rel.parts or rel.is_absolute():
        raise UActionError(f"Invalid action name {name!r}", EXIT_CONFIG_ERROR,
                            "Give a name such as `deploy.sh` or `ci/test.py`.")
    if any(part in (".", "..") or part.startswith(".") for part in rel.parts):
        raise UActionError(f"Invalid action name {name!r}: parts can't be '..' or start with '.'",
                            EXIT_CONFIG_ERROR)
    if rel.name.endswith(IGNORED_SUFFIXES):
        raise UActionError(f"'{rel.name}' would be ignored as a backup or editor file",
                            EXIT_CONFIG_ERROR, "Choose a different extension.")
    if len(rel.parts) > 1 and not allow_subfolders:
        raise UActionError("Subfolders are turned off (runner.allow_subfolders = false)",
                            EXIT_CONFIG_ERROR, "Give a name without a '/'.")
    return rel


def new_action(name: str, config: parse.LoadedConfig) -> int:
    folder = config.action_folder
    allow_subfolders = config.runner("allow_subfolders")
    rel = _check_name(name, allow_subfolders)
    path = folder / rel
    action = find.action_name(Path(rel))

    if path.exists():
        raise UActionError(f"{path} already exists", EXIT_CONFIG_ERROR)
    if folder.is_dir():
        existing = find.list_actions(folder, allow_subfolders).get(action, [])
        if existing:
            raise UActionError(
                f"Action '{action}' already exists: {existing[0].relative_to(folder).as_posix()}",
                EXIT_CONFIG_ERROR,
                "Two files with the same name would make the action ambiguous; pick another name.",
            )

    text = f"{_shebang_for(rel.suffix.lower(), config)}\n\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "x") as f:
            f.write(text)
        make_executable_if_script(path)
    except FileExistsError as err:
        raise UActionError(f"{path} already exists", EXIT_CONFIG_ERROR) from err
    except OSError as err:
        raise UActionError(f"Can't create {path}: {err.strerror}", EXIT_CONFIG_ERROR) from err

    print(f"Created action '{action}': {path}")
    return EXIT_OK
