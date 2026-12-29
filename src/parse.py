import sys
import copy
import argparse
import tomllib
from pathlib import Path
from typing import Any, Callable, cast
from dataclasses import dataclass, field

from constants import (
    Config, UActionError, DEFAULT_CONFIG_PATH, DEFAULT_LANGUAGE, WORKSPACE_CONFIG_NAMES,
    EXIT_CONFIG_ERROR,
)
from expand import Expander


# --- command line ---------------------------------------------------------

@dataclass
class Args:
    action: str | None
    args: list[str] = field(default_factory=list[str])
    config: Path | None = None
    list_actions: bool = False
    verbose: bool = False
    dry_run: bool = False
    timeout: float | None = None
    complete: bool = False
    complete_languages: bool = False
    keep_going: bool = False
    init: list[str] | None = None  # languages to copy; empty means all
    new: str | None = None
    remove: str | None = None
    as_root: bool = False
    yes: bool = False


def parse_argv(argv: list[str] | None = None) -> Args:
    parser = argparse.ArgumentParser(
        prog="uaction",
        allow_abbrev=False,  # so that e.g. `--as` can never mean --as-root
        description="Run scripts from the project's action folder.",
        epilog="Everything after the action name is passed to the action. Run several actions by "
                "separating them with a comma: `uaction clean all, build`. A comma inside a word is "
                "kept, and a word ending in ',,' passes a literal ',' to the action.",
    )
    parser.add_argument("-c", "--config", type=Path, help="use this config file instead of searching for one")
    parser.add_argument("-l", "--list", dest="list_actions", action="store_true", help="list available actions")
    parser.add_argument("-v", "--verbose", action="store_true", help="show what is run and how long it takes")
    parser.add_argument("-n", "--dry-run", action="store_true", help="show what would run, without running it")
    parser.add_argument("-k", "--keep-going", action="store_true",
                        help="when running several actions, run the rest even if one fails")
    parser.add_argument("-t", "--timeout", type=float, help="kill the action after this many seconds")
    # No short flag and no config option, so it can only be asked for deliberately.
    parser.add_argument("--as-root", action="store_true",
                        help="run the action(s) as root using sudo, after asking for confirmation. "
                             "Must come before the action name")
    parser.add_argument("--yes", action="store_true",
                        help="don't ask for confirmation (for --remove and --as-root)")
    manage = parser.add_mutually_exclusive_group()
    manage.add_argument("-i", "--init", nargs="*", metavar="LANGUAGE",
                        help="set up the current folder: copy in the default config (uaction.toml) "
                             "and the template actions (.uaction/). With LANGUAGE, e.g. `cxx`, copy only "
                             "the actions for that language. The first one is the main "
                             "language; the actions of others go in subfolders. Existing files are kept")
    manage.add_argument("-N", "--new", metavar="NAME",
                        help="create a new action script NAME in the action folder, e.g. `deploy.sh`. "
                             "The extension picks the interpreter for its shebang (none: sh)")
    manage.add_argument("-r", "--remove", metavar="NAME",
                        help="delete the action script NAME from the action folder, after asking for confirmation")
    # For shell completion: print "name<TAB>description" per action, never errors.
    parser.add_argument("--complete", action="store_true", help=argparse.SUPPRESS)
    # The same for the languages --init accepts, one per line.
    parser.add_argument("--complete-languages", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("action", nargs="?", help="name of the action to run")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="arguments for the action")
    ns = parser.parse_args(sys.argv[1:] if argv is None else argv)
    return Args(**vars(ns))


def split_chain(tokens: list[str]) -> list[list[str]]:
    """Split `clean all, build` into [["clean", "all"], ["build"]].

    A separator is a word that is just "," or a word ending in ",". Commas inside a word
    (`--only=a,b`) are left alone, and a word ending in ",," keeps one literal comma.
    """
    groups: list[list[str]] = [[]]
    for token in tokens:
        if token == ",":
            groups.append([])
        elif token.endswith(",,"):
            groups[-1].append(token[:-1])
        elif token.endswith(","):
            groups[-1].append(token[:-1])
            groups.append([])
        else:
            groups[-1].append(token)

    for i, group in enumerate(groups):
        if not group or not group[0]:
            where = "at the end" if i == len(groups) - 1 else f"in position {i + 1}"
            raise UActionError(
                f"Empty action {where} of the action list", EXIT_CONFIG_ERROR,
                "Separate actions with a single comma, like `uaction clean all, build`.",
            )
    return groups


# --- config file ----------------------------------------------------------

@dataclass
class LoadedConfig:
    data: Config               # merged config, with [runner], [interpreters] and [extensions] expanded
    path: Path | None          # workspace config file, if one was found
    expander: Expander
    workspace: Path
    action_folder: Path

    def runner(self, key: str) -> Any:
        return self.data["runner"][key]

    @property
    def language(self) -> str:
        return self.runner("language")

    def extensions(self, kind: str) -> list[str]:
        """The project language's file extensions of one kind: "sources" or "headers"."""
        return self.data["extensions"].get(self.language, {}).get(kind, [])

    def action_settings(self, name: str) -> dict[str, Any]:
        actions = cast(Config, self.data.get("actions", {}))
        return cast(Config, actions.get(name, {}))


# Expected types of known options. Unknown options produce a warning, to catch typos.
RUNNER_SCHEMA: dict[str, tuple[type, ...]] = {
    "workspacefolder": (str,),
    "actionfolder": (str,),
    "timeout": (int, float),
    "inherit_env": (bool,),
    "verbose": (bool,),
    "allow_subfolders": (bool,),
    "keep_going": (bool,),
    "language": (str,),
}
ACTION_SCHEMA: dict[str, tuple[type, ...]] = {
    "description": (str,),
    "args": (list, str),
    "timeout": (int, float),
    "cwd": (str,),
    "interpreter": (str, list),
    "env": (dict,),
}
EXTENSION_SCHEMA: dict[str, tuple[type, ...]] = {
    "sources": (list,),
    "headers": (list,),
}
TOP_LEVEL_TABLES = ("runner", "interpreters", "extensions", "vars", "env", "actions")


def find_workspace_config(start: Path | None = None) -> Path | None:
    """Look for a workspace config in start (default: the current folder) and its parents."""
    folder = (start or Path.cwd()).resolve()
    for candidate in (folder, *folder.parents):
        for name in WORKSPACE_CONFIG_NAMES:
            path = candidate / name
            if path.is_file():
                return path
    return None


def load_config(explicit: Path | None = None) -> LoadedConfig:
    if explicit is not None:
        resolved = explicit.expanduser().resolve()
        if not resolved.is_file():
            raise UActionError(f"Config file not found: {explicit}", EXIT_CONFIG_ERROR)
        path: Path | None = resolved
    else:
        path = find_workspace_config()

    default = read_toml(DEFAULT_CONFIG_PATH)
    user = read_toml(path) if path else {}
    data = _deep_merge(default, user)
    _validate(data, path or DEFAULT_CONFIG_PATH)

    config_dir = path.parent if path else Path.cwd().resolve()

    def workspace_builtin(expand: Callable[[str], str]) -> str:
        raw = expand(str(data["runner"]["workspacefolder"])) or str(config_dir)
        p = Path(raw).expanduser()
        return str((p if p.is_absolute() else config_dir / p).resolve())

    def actions_builtin(expand: Callable[[str], str]) -> str:
        ws = Path(expand("${WORKSPACE}"))
        return str((ws / expand(str(data["runner"]["actionfolder"]))).resolve())

    expander = Expander(data, {
        "CONFIG_DIR": str(config_dir),
        "PWD": str(Path.cwd()),
        "WORKSPACE": workspace_builtin,
        "ACTIONS": actions_builtin,
    })

    # Expand the sections that don't depend on which action runs. [vars] is expanded
    # on use, and [env] / [actions] are expanded at run time, when ACTION is known.
    data["runner"] = expander.expand(data["runner"], "runner")
    data["interpreters"] = expander.expand(data["interpreters"], "interpreters")
    data["extensions"] = expander.expand(data["extensions"], "extensions")

    language = data["runner"]["language"] = data["runner"]["language"].strip() or DEFAULT_LANGUAGE
    if language not in data["extensions"]:
        _warn(f"no file extensions set for language '{language}'; "
              f"add [extensions.{language}] in {path or DEFAULT_CONFIG_PATH}")

    workspace = Path(expander.expand("${WORKSPACE}"))
    if not workspace.is_dir():
        raise UActionError(
            f"Workspace folder does not exist: {workspace}", EXIT_CONFIG_ERROR,
            "Check runner.workspacefolder in your config.",
        )

    return LoadedConfig(
        data=data,
        path=path,
        expander=expander,
        workspace=workspace,
        action_folder=Path(expander.expand("${ACTIONS}")),
    )


def read_toml(path: Path) -> Config:
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as err:
        raise UActionError(f"Invalid TOML in {path}: {err}", EXIT_CONFIG_ERROR) from err
    except OSError as err:
        raise UActionError(f"Can't read config {path}: {err.strerror}", EXIT_CONFIG_ERROR) from err


def _deep_merge(base: Config, override: Config) -> Config:
    """Merge override into a copy of base. Tables merge key by key; anything else is replaced."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        current = result.get(key)
        if isinstance(value, dict) and isinstance(current, dict):
            result[key] = _deep_merge(cast(Config, current), cast(Config, value))
        else:
            result[key] = copy.deepcopy(cast(Any, value))
    return result


def _warn(message: str) -> None:
    print(f"uaction: warning: {message}", file=sys.stderr)


def _check_type(value: Any, expected: tuple[type, ...], where: str, source: Path) -> None:
    # bool is a subclass of int in Python; don't let `timeout = true` through.
    ok = isinstance(value, expected) and not (isinstance(value, bool) and bool not in expected)
    if not ok:
        names = " or ".join(t.__name__ for t in expected)
        raise UActionError(
            f"{where} should be {names}, got {type(value).__name__} ({value!r})",
            EXIT_CONFIG_ERROR, f"Fix it in {source}.",
        )


def _validate(data: Config, source: Path) -> None:
    for key in data:
        if key not in TOP_LEVEL_TABLES:
            _warn(f"unknown config section [{key}] in {source}")
    for key in TOP_LEVEL_TABLES:
        _check_type(data.get(key, {}), (dict,), f"[{key}]", source)

    for key, value in data["runner"].items():
        if key not in RUNNER_SCHEMA:
            _warn(f"unknown option runner.{key} in {source}")
            continue
        _check_type(value, RUNNER_SCHEMA[key], f"runner.{key}", source)
    if data["runner"]["timeout"] < 0:
        raise UActionError("runner.timeout can't be negative", EXIT_CONFIG_ERROR)

    for ext, cmd in data["interpreters"].items():
        _check_type(cmd, (str, list), f'interpreters."{ext}"', source)
        if not ext.startswith("."):
            _warn(f'interpreters key "{ext}" should start with a dot, like ".{ext}"')

    for language, kinds in data["extensions"].items():
        _check_type(kinds, (dict,), f"[extensions.{language}]", source)
        for kind, extensions in kinds.items():
            where = f"extensions.{language}.{kind}"
            if kind not in EXTENSION_SCHEMA:
                _warn(f"unknown option {where} in {source}")
                continue
            _check_type(extensions, EXTENSION_SCHEMA[kind], where, source)
            for ext in extensions:
                _check_type(ext, (str,), f"each entry of {where}", source)
                if not ext.startswith((".", "$")):
                    _warn(f'{where}: "{ext}" should start with a dot, like ".{ext}"')

    for key, value in data["env"].items():
        _check_type(value, (str, int, float, bool), f"env.{key}", source)

    for name, settings in data["actions"].items():
        _check_type(settings, (dict,), f"[actions.{name}]", source)
        for key, value in settings.items():
            if key not in ACTION_SCHEMA:
                _warn(f"unknown option actions.{name}.{key} in {source}")
                continue
            _check_type(value, ACTION_SCHEMA[key], f"actions.{name}.{key}", source)
        if settings.get("timeout", 0) < 0:
            raise UActionError(f"actions.{name}.timeout can't be negative", EXIT_CONFIG_ERROR)
