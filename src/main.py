#!/usr/bin/env python3

import shlex
import sys
from pathlib import Path

from constants import UActionError, EXIT_OK, EXIT_INTERRUPTED, EXIT_ACTION_NOT_FOUND
import find
import parse
import run
from init import init_workspace, template_languages
from newaction import new_action
from removeaction import remove_action
from confirm import confirm

# One entry of an action list: its name, and either a ready plan or the error that
# stops it from starting (kept only with keep_going, so it can fail on its own turn).
Step = tuple[str, run.Plan | UActionError]


def print_actions(config: parse.LoadedConfig) -> None:
    actions = find.list_actions(config.action_folder, config.runner("allow_subfolders"))
    if not actions:
        print(f"No actions in {config.action_folder}")
        return
    width = max(len(name) for name in actions)
    print(f"Actions in {config.action_folder}:")
    for name, files in actions.items():
        description = config.action_settings(name).get("description", "")
        if len(files) > 1:
            description = f"(ambiguous: {', '.join(f.name for f in files)}) {description}"
        print(f"  {name.ljust(width)}  {description}".rstrip())


def print_completions(config_path: Path | None) -> None:
    """Action names for shell completion, as `name<TAB>description`. Prints nothing on any error,
    since completion output goes straight into the user's prompt."""
    try:
        config = parse.load_config(config_path)
        actions = find.list_actions(config.action_folder, config.runner("allow_subfolders"))
    except Exception:
        return
    for name, files in actions.items():
        description = config.action_settings(name).get("description", "")
        if len(files) > 1:
            # Ambiguous: offer each file name instead, so the completion actually runs.
            for f in files:
                print(f"{f.relative_to(config.action_folder).as_posix()}\t{description}".rstrip("\t"))
        else:
            print(f"{name}\t{description}".rstrip("\t"))


def main() -> int:
    args = parse.parse_argv()
    if args.complete:
        print_completions(args.config)
        return EXIT_OK
    if args.complete_languages:
        for language in template_languages():
            print(language)
        return EXIT_OK

    if args.as_root and not args.action:
        raise UActionError("--as-root needs an action to run", EXIT_ACTION_NOT_FOUND,
                            "Use it like `uaction --as-root install`.")

    # Before load_config: a folder being set up has no config yet.
    if args.init is not None:
        if args.action:
            raise UActionError("--init doesn't take an action", EXIT_ACTION_NOT_FOUND,
                                "Run `uaction --init [LANGUAGE...]` on its own, then run actions.")
        return init_workspace(Path.cwd(), args.init)

    config = parse.load_config(args.config)

    if args.new is not None:
        if args.action:
            raise UActionError("--new doesn't take an action", EXIT_ACTION_NOT_FOUND,
                                "Run `uaction --new NAME` on its own.")
        return new_action(args.new, config)

    if args.remove is not None:
        if args.action:
            raise UActionError("--remove doesn't take an action to run", EXIT_ACTION_NOT_FOUND,
                                "Run `uaction --remove NAME` on its own.")
        return remove_action(args.remove, config, args.yes, args.dry_run)

    verbose = args.verbose or config.runner("verbose")

    if verbose and config.path is None:
        print("uaction: no .uaction.toml found, using defaults", file=sys.stderr)

    if args.list_actions or not args.action:
        if not args.action and not args.list_actions:
            print("usage: uaction [options] <action> [args...] [, <action> [args...]]...   (see --help)\n")
        print_actions(config)
        return EXIT_OK

    keep_going: bool = args.keep_going or config.runner("keep_going")

    # Find and plan every action before running any, so a typo in the last action
    # is reported before the first one has done anything.
    steps: list[Step] = []
    for action, *action_args in parse.split_chain([args.action, *args.args]):
        # An unknown action name always stops everything: it's almost always a typo.
        script = find.find_action(action, config.action_folder, config.runner("allow_subfolders"))
        name = find.action_name(script.relative_to(config.action_folder))
        try:
            plan = run.plan_action(name, script, action_args, config, args.timeout)
            steps.append((name, run.plan_as_root(plan) if args.as_root else plan))
        except UActionError as err:
            # The action exists but can't be started (empty, no interpreter, bad cwd...).
            # With keep_going that only fails this action; otherwise stop before running any.
            if not keep_going:
                raise
            steps.append((name, err))

    if args.dry_run:
        for i, (name, step) in enumerate(steps):
            if i:
                print()
            if isinstance(step, UActionError):
                print(f"action:  {name}\nerror:   {step}  (would fail)")
            else:
                print(run.describe_plan(step))
        return EXIT_OK

    plans = [step for _, step in steps if isinstance(step, run.Plan)]
    if args.as_root and plans:
        print("uaction: about to run as ROOT:", file=sys.stderr)
        for plan in plans:
            print(f"  {shlex.join(plan.command)}  (in {plan.cwd})", file=sys.stderr)
        confirm("Continue?", args.yes)

    return run_chain(steps, verbose, keep_going)


def report_error(err: UActionError) -> None:
    print(f"uaction: error: {err}", file=sys.stderr)
    if err.hint:
        print(f"  hint: {err.hint}", file=sys.stderr)


def run_chain(steps: list[Step], verbose: bool, keep_going: bool) -> int:
    """Run actions in order. Returns 0 if all succeeded, else the first failing exit code."""
    if len(steps) == 1:
        name, step = steps[0]
        if isinstance(step, UActionError):
            raise step
        return run.run_action(step, verbose)

    first_failure = EXIT_OK
    failed: list[str] = []
    for index, (name, step) in enumerate(steps):
        if isinstance(step, UActionError):
            report_error(step)
            code = step.exit_code
        else:
            code = run.run_action(step, verbose)
        if code == EXIT_OK:
            continue
        failed.append(f"{name} (exit {code})")
        if first_failure == EXIT_OK:
            first_failure = code
        # Ctrl-C always stops the whole list, even with --keep-going.
        if code == EXIT_INTERRUPTED or not keep_going:
            skipped = [n for n, _ in steps[index + 1:]]
            if skipped:
                print(f"uaction: skipped {', '.join(skipped)} because {name} failed",
                      file=sys.stderr)
            break

    if failed:
        print(f"uaction: failed: {', '.join(failed)}", file=sys.stderr)
    elif verbose:
        print(f"✔ all {len(steps)} actions finished", file=sys.stderr)
    return first_failure


if __name__ == "__main__":
    try:
        sys.exit(main())
    except UActionError as err:
        report_error(err)
        sys.exit(err.exit_code)
    except KeyboardInterrupt:
        sys.exit(130)
