import errno
import os
import shlex
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from constants import (
    UActionError, EXIT_CANNOT_EXECUTE, EXIT_CONFIG_ERROR, EXIT_INTERPRETER_MISSING,
    EXIT_INTERRUPTED, EXIT_TIMEOUT,
)
from parse import LoadedConfig

# Kept even when runner.inherit_env = false, since almost nothing works without them.
ESSENTIAL_ENV = ("PATH", "HOME", "USER", "LOGNAME", "LANG", "TERM", "SHELL", "TMPDIR")

# How long to wait after SIGTERM / SIGINT before using SIGKILL.
KILL_GRACE_SECONDS = 5


@dataclass
class Plan:
    """Everything needed to run one action, worked out before anything is started."""
    name: str
    script: Path
    command: list[str]
    cwd: Path
    env: dict[str, str]
    timeout: float | None
    extra_env: dict[str, str] = field(default_factory=dict[str, str]) # only for display
    how: str = ""                                            # why this command was chosen
    sudo: bool = False                                       # command goes through sudo


# --- working out the command ---------------------------------------------

def _split_command(value: str | list[str], where: str) -> list[str]:
    if isinstance(value, list):
        parts = [str(v) for v in value]
    else:
        try:
            parts = shlex.split(value)
        except ValueError as err:
            raise UActionError(f"Can't parse {where} {value!r}: {err}", EXIT_CONFIG_ERROR) from err
    if not parts:
        raise UActionError(f"{where} is empty", EXIT_CONFIG_ERROR)
    return parts


def _read_head(script: Path) -> bytes:
    try:
        with open(script, "rb") as f:
            return f.read(256)
    except PermissionError as err:
        raise UActionError(f"No permission to read {script}", EXIT_CANNOT_EXECUTE,
                            f"Try `chmod u+r {script}`.") from err
    except OSError as err:
        raise UActionError(f"Can't read {script}: {err.strerror}", EXIT_CANNOT_EXECUTE) from err


def _shebang(head: bytes, script: Path) -> list[str] | None:
    if not head.startswith(b"#!"):
        return None
    line = head[2:].split(b"\n", 1)[0]
    if line.endswith(b"\r"):
        raise UActionError(
            f"{script.name} has Windows (CRLF) line endings, so its shebang line can't work",
            EXIT_CANNOT_EXECUTE, f"Convert it with `dos2unix {script}`.",
        )
    try:
        parts = line.decode().split()
    except UnicodeDecodeError:
        return None
    return parts or None


def _command_for(script: Path, settings: dict[str, Any], config: LoadedConfig) -> tuple[list[str], str]:
    """Pick how to run the script. Returns (command without user args, explanation)."""
    if "interpreter" in settings:
        return _split_command(
            settings["interpreter"], f"actions.{script.stem}.interpreter"
        ) + [str(script)], "interpreter set in config"

    head = _read_head(script)
    if not head.strip():
        raise UActionError(f"{script.name} is empty", EXIT_CANNOT_EXECUTE,
                            "Add some code, starting with a shebang like `#!/usr/bin/env bash`.")

    executable = os.access(script, os.X_OK)
    shebang = _shebang(head, script)
    is_binary = head.startswith(b"\x7fELF")

    if executable and (shebang or is_binary):
        return [str(script)], "executable"
    if shebang:
        # Not executable, but the shebang says what to use. Run it through that,
        # so a missing `chmod +x` isn't fatal.
        return shebang + [str(script)], "shebang (file is not executable)"

    interpreters = config.data["interpreters"]
    ext = script.suffix.lower()
    if ext in interpreters:
        return _split_command(interpreters[ext], f'interpreters."{ext}"') + [str(script)], \
            f"no shebang, using interpreter for {ext}"

    if is_binary:
        raise UActionError(f"{script.name} is a program but is not executable", EXIT_CANNOT_EXECUTE,
                            f"Run `chmod +x {script}`.")
    raise UActionError(
        f"Don't know how to run {script.name}: it has no shebang line and no interpreter is set for "
        f"'{ext or '(no extension)'}'", EXIT_CANNOT_EXECUTE,
        "Add a shebang such as `#!/usr/bin/env bash` as its first line, or add the extension "
        "under [interpreters] in your config.",
    )


def plan_action(name: str, script: Path, user_args: list[str], config: LoadedConfig,
                timeout_override: float | None = None) -> Plan:
    expander = config.expander.with_builtins(ACTION=name, SCRIPT=str(script))
    # Settings can be keyed by the plain name or the file name.
    raw = config.action_settings(name) or config.action_settings(script.name)
    settings = expander.expand(raw, f"actions.{name}")

    command, how = _command_for(script, settings, config)

    preset = settings.get("args", [])
    preset = _split_command(preset, f"actions.{name}.args") if isinstance(preset, str) and preset else preset
    command += [str(a) for a in preset] + list(user_args)

    # Interpreter must exist (a script run directly is checked by the OS when started).
    if command[0] != str(script) and shutil.which(command[0]) is None:
        raise UActionError(
            f"Interpreter '{command[0]}' for {script.name} was not found", EXIT_INTERPRETER_MISSING,
            f"Install it, or check that it is on your PATH.",
        )

    cwd = Path(settings.get("cwd") or config.workspace).expanduser()
    if not cwd.is_absolute():
        cwd = config.workspace / cwd
    if not cwd.is_dir():
        raise UActionError(f"Working folder for '{name}' does not exist: {cwd}", EXIT_CONFIG_ERROR)

    if config.runner("inherit_env"):
        env = dict(os.environ)
    else:
        env = {k: os.environ[k] for k in ESSENTIAL_ENV if k in os.environ}
    global_env = expander.expand(config.data["env"], "env")
    extra = {k: str(v) for k, v in {**global_env, **settings.get("env", {})}.items()}
    extra.update({
        "UACTION_ACTION": name,
        "UACTION_SCRIPT": str(script),
        "UACTION_ACTION_FOLDER": str(config.action_folder),
        "UACTION_LANGUAGE": config.language,
        "UACTION_SOURCE_EXTENSIONS": " ".join(config.extensions("sources")),
        "UACTION_HEADER_EXTENSIONS": " ".join(config.extensions("headers")),
    })
    env.update(extra)

    if timeout_override is not None:
        timeout = timeout_override
    else:
        timeout = settings.get("timeout", config.runner("timeout"))
    return Plan(name, script, command, cwd, env, timeout or None, extra, how)


def plan_as_root(plan: Plan) -> Plan:
    """The same plan, run as root through sudo."""
    if os.geteuid() == 0:
        return plan
    sudo = shutil.which("sudo")
    if sudo is None:
        raise UActionError("--as-root needs sudo, which was not found", EXIT_INTERPRETER_MISSING)

    command = list(plan.command)
    if "/" not in command[0]:
        # sudo may use its own PATH; keep to the interpreter that was found here.
        command[0] = os.path.abspath(shutil.which(command[0]) or command[0])

    if plan.timeout:
        # We aren't allowed to signal a root process, so the time limit has to run as root too.
        timeout = shutil.which("timeout")
        if timeout is None:
            raise UActionError("A time limit with --as-root needs the `timeout` command, which was not found",
                                EXIT_INTERPRETER_MISSING, "Install GNU coreutils, or use `--timeout 0`.")
        command = [timeout, "--foreground", f"--kill-after={KILL_GRACE_SECONDS}", str(plan.timeout), *command]

    # sudo clears the environment. Pass on the configured variables by name, which keeps
    # their values out of the process list and sudo's log.
    prefix = [sudo]
    if plan.extra_env:
        prefix.append("--preserve-env=" + ",".join(plan.extra_env))
    return replace(plan, command=[*prefix, "--", *command], how=f"{plan.how}, as root", sudo=True)


# --- running --------------------------------------------------------------

def _stop(proc: "subprocess.Popen[bytes]", first_signal: int) -> None:
    """Ask the process to stop, and kill it if it doesn't within the grace period."""
    if proc.poll() is not None:
        return
    try:
        proc.send_signal(first_signal)
        proc.wait(timeout=KILL_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    except ProcessLookupError:
        pass
    except PermissionError:
        # Running as root, so we can't signal it. Ctrl-C in the terminal reached it already.
        proc.wait()


def _start_error(err: OSError, plan: Plan) -> UActionError:
    """Turn an error from starting the process into a helpful message."""
    target = plan.command[0]
    direct = target == str(plan.script)

    if isinstance(err, FileNotFoundError):
        if direct and plan.script.exists():
            # The script exists, so it's the interpreter in its shebang that is missing.
            shebang = _shebang(_read_head(plan.script), plan.script) or ["?"]
            return UActionError(
                f"The interpreter in {plan.script.name}'s shebang was not found: {' '.join(shebang)}",
                EXIT_INTERPRETER_MISSING, "Install it, or fix the first line of the script.",
            )
        return UActionError(f"Not found: {target}", EXIT_INTERPRETER_MISSING)
    if isinstance(err, PermissionError):
        return UActionError(
            f"Permission denied running {target}", EXIT_CANNOT_EXECUTE,
            f"Run `chmod +x {target}`. If it already is executable, the drive may be mounted noexec.",
        )
    if err.errno == errno.ENOEXEC:
        return UActionError(
            f"Exec format error: the system can't run {plan.script.name} directly", EXIT_CANNOT_EXECUTE,
            "Add a shebang line, or if it's a compiled program, check it was built for this "
            "CPU and OS (`file " + str(plan.script) + "`).",
        )
    if err.errno == errno.E2BIG:
        return UActionError("Too many or too long arguments for the action", EXIT_CANNOT_EXECUTE)
    return UActionError(f"Could not start {target}: {err.strerror or err}", EXIT_CANNOT_EXECUTE)


def run_action(plan: Plan, verbose: bool = False) -> int:
    """Run a planned action and return its exit code (shell-style for signals and timeouts)."""
    if verbose:
        print(f"▶ {plan.name}: {shlex.join(plan.command)}  ({plan.how}, in {plan.cwd})", file=sys.stderr)

    started = time.monotonic()
    try:
        proc = subprocess.Popen(plan.command, cwd=plan.cwd, env=plan.env)
    except OSError as err:
        raise _start_error(err, plan) from err

    try:
        code = proc.wait(timeout=None if plan.sudo else plan.timeout)
    except subprocess.TimeoutExpired:
        _stop(proc, signal.SIGTERM)
        print(f"uaction: '{plan.name}' timed out after {plan.timeout:g}s and was stopped", file=sys.stderr)
        return EXIT_TIMEOUT
    except KeyboardInterrupt:
        # Ctrl-C already reached the action (same process group). Give it time to clean up.
        _stop(proc, signal.SIGINT)
        print(f"\nuaction: '{plan.name}' interrupted", file=sys.stderr)
        return EXIT_INTERRUPTED

    elapsed = time.monotonic() - started
    # With sudo, `timeout` enforces the limit: it exits with 124, or 137 if it had to use SIGKILL.
    if plan.sudo and plan.timeout and elapsed >= plan.timeout and code in (EXIT_TIMEOUT, 137, -signal.SIGKILL):
        print(f"uaction: '{plan.name}' timed out after {plan.timeout:g}s and was stopped", file=sys.stderr)
        return EXIT_TIMEOUT
    if code < 0:
        sig = -code
        try:
            sig_name = signal.Signals(sig).name
        except ValueError:
            sig_name = f"signal {sig}"
        print(f"uaction: '{plan.name}' was killed by {sig_name}", file=sys.stderr)
        code = 128 + sig
    elif verbose:
        mark = "✔" if code == 0 else "✘"
        status = "finished" if code == 0 else f"failed with exit code {code}"
        print(f"{mark} {plan.name} {status} in {elapsed:.2f}s", file=sys.stderr)
    return code


def describe_plan(plan: Plan) -> str:
    lines = [
        f"action:  {plan.name}",
        f"script:  {plan.script}",
        f"command: {shlex.join(plan.command)}  ({plan.how})",
        f"cwd:     {plan.cwd}",
        f"timeout: {f'{plan.timeout:g}s' if plan.timeout else 'none'}",
    ]
    if plan.extra_env:
        lines.append("env:")
        lines += [f"  {k}={shlex.quote(v)}" for k, v in plan.extra_env.items()]
    return "\n".join(lines)
