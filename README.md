# uaction

A small task runner for project scripts. Put scripts in a folder in your project (`.uaction/` by default), then run them by name from anywhere inside the project:

```bash
uaction build
uaction new widget ui        # arguments are passed on to the script
uaction clean, configure, build
```

Scripts can be written in any language. uaction works out how to run each one: it uses the shebang, or the interpreter configured for the file extension. A TOML config file can set the working folder, environment, timeouts, default arguments and descriptions for each action.

## Requirements

- Python 3.11 or newer (it uses `tomllib` from the standard library)
- No third-party packages

## Installation

1. Move program directory to wherever you want to keep it.
2. Change `run.sh`'s `main` variable to point at your `src/main.py`.
2. Install `run.sh` somewhere on your path, renamed to uaction, I recommend  `~/.local/bin`. Remember to make executable.
3. Install the completion for your shell, if desired. Directions per shell below.

### Fish completions

`completions/uaction.fish` completes options and action names, with their descriptions. If your launcher is called `uaction`, link the file into fish's completions folder:

```bash
ln -s /path/to/uaction/completions/uaction.fish ~/.config/fish/completions/uaction.fish
```

The command name is set inside the file. For a launcher with another name, make a copy named after it, and change the name in the `set -l __uaction_cmd "uaction"` line to match. For example, for `uact`:

```bash
sed 's/^set -l __uaction_cmd .*/set -l __uaction_cmd "uact"/' /path/to/uaction/completions/uaction.fish > ~/.config/fish/completions/uact.fish
```

### Bash completions

`completions/uaction.bash` completes options, action names and option values (bash can't show the descriptions). With bash-completion installed, name the copy or symlink after your launcher and it is loaded on demand:

```bash
ln -s /path/to/uaction/completions/uaction.bash ~/.local/share/bash-completion/completions/uaction
```

Without bash-completion, source it from `~/.bashrc`. It then completes `uaction`; add other launcher names with `complete -F _uaction uact`.

### Zsh completions

`completions/_uaction` completes options, and action names with their descriptions. Put it in a folder on your `fpath` before `compinit` runs, for example in `~/.zshrc`:

```zsh
fpath=(/path/to/uaction/completions $fpath)
autoload -Uz compinit && compinit
compdef _uaction uact    # only if your launcher has another name
```

## Quick start

```bash
cd my-project
uaction --init cxx  # creates uaction.toml and .uaction/ with the C++ actions
uaction             # lists the available actions
uaction build
```

`--init` never overwrites anything. It copies only the files the folder doesn't have yet. The template actions are the scripts in this repository's own `.uaction/` folder, so edit or replace them to suit your project.

Each subfolder there is a language. The first language you give is the main one: its scripts are unpacked straight into the project's `.uaction/`. Other languages keep their subfolder:

```bash
uaction --init cxx           # C++ actions: `uaction build`
uaction --init cxx python    # also Python ones, in a subfolder: `uaction python/build`
uaction --init               # everything, with every language in its subfolder
```

An unknown language is an error that lists the available ones. The main language is also set as `runner.language` in the new `uaction.toml`.

You can run `--init` again later to add another language. A config that already exists is left alone, and if it sets `runner.language`, that stays the main language, so new ones go in subfolders. A template is skipped if the project already has an action with that name, even with another extension.

### Template languages

The templates are meant as a starting point. Each language assumes one standard setup instead of trying to support them all, so if your project works differently, edit the copies in its `.uaction/`. They are fish scripts unless noted, so they need `fish`.

| Language | Actions | Assumes |
|---|---|---|
| `cxx` | `configure`, `build`, `clean`, `new`, `remove`, `reverse` (Python) | CMake with `clang++`, output in `build/`, code in `src/` and `include/` |
| `python` | `setup`, `build`, `test`, `clean` | `pyproject.toml`, code in `src/`, a virtualenv in `.venv/`, pytest |
| `rust` | `build`, `run`, `test`, `check`, `clean` | Cargo, with rustfmt and Clippy |
| `go` | `build`, `run`, `test`, `check`, `clean` | Go modules; `build` puts programs in `bin/`, `run` uses the main package in the project root |
| `javascript` | `setup`, `build`, `run`, `test`, `clean` | npm, with `build`, `start` and `test` scripts in `package.json`, output in `dist/` |

Arguments are passed on to the underlying tool, or to your program for `run`. In a Rust project, for example, `uaction build --release` runs `cargo build --release`.

To add templates for a new language, put its scripts in a new subfolder; `--init` and the shell completions list every subfolder there. Add its file extensions as `[extensions.<language>]` in this repository's `config.toml` too. Scripts put directly in the template folder, outside any subfolder, are shared: they are copied whatever the language, unless the main language has its own action with that name.

## Usage

```
uaction [options] <action> [args...] [, <action> [args...]]...
```

| Option | Description |
|---|---|
| `-l`, `--list` | List the available actions and their descriptions |
| `-v`, `--verbose` | Show the command that runs, and how long it took |
| `-n`, `--dry-run` | Show what would run (command, cwd, timeout, env) without running it |
| `-k`, `--keep-going` | When running several actions, keep going after one fails |
| `-t`, `--timeout SECONDS` | Stop the action after this many seconds |
| `-c`, `--config FILE` | Use this config file instead of searching for one |
| `-i`, `--init [LANGUAGE...]` | Set up the current folder with a config and the template actions, optionally only those for some languages |
| `-N`, `--new NAME` | Create a new action script in the action folder |
| `-r`, `--remove NAME` | Delete an action script from the action folder, after asking |
| `--as-root` | Run the actions as root with `sudo`, after asking |
| `--yes` | Don't ask for confirmation (`--remove` and `--as-root`) |

Run with no action to list the available actions.

### Naming actions

An action is named after its file, without the extension: `.uaction/build.fish` is `build`. If subfolders are allowed (the default), `.uaction/ci/test.sh` is `ci/test`.

If two files share a name (`build.sh` and `build.py`), name the file in full: `uaction build.sh`. Files starting with `.`, and backup or editor files (`~`, `.bak`, `.swp`, `.orig`, …), are ignored. If you mistype a name, uaction suggests the closest matches.

### Creating actions

```bash
uaction --new deploy.sh       # .uaction/deploy.sh, with #!/usr/bin/env sh
uaction -N ci/test.py         # .uaction/ci/test.py, with #!/usr/bin/env python3
uaction -N release            # no extension: an sh script
```

The new script is created in the current workspace's action folder, along with any missing folders, and is made executable. The interpreter in its shebang comes from `[interpreters]` for its extension. uaction won't overwrite an existing file, and it refuses a name that an action already has, since two files with one name would make the action ambiguous.
By convention, write scripts with the intent to run them from your workspace directory. A script should either assume your running from `WORKSPACE`, or use full paths.

### Removing actions

```bash
uaction --remove deploy       # or -r
```

This shows the full path and asks before permanently deleting the script. Add `--dry-run` to only see which file it would delete. If two files share the name, give the file name (`deploy.sh`). Settings for the action in your config are left alone.

### Running as root

```bash
uaction --as-root install
```

This is meant to be hard to do by accident:

- It has no short flag, no abbreviation and no config option.
- It shows the exact commands and asks before running them. `sudo` then asks for your password as usual.
- Without a terminal to ask in, it refuses to run unless you add `--yes`.

`--as-root` must come before the action name, since anything after the name is passed to the script. It applies to every action in a comma-separated list. Use `--dry-run` to see the commands without running them.

`sudo` resets the environment, so the action only gets what `sudo` keeps, plus your configured `[env]` and action `env` entries and the `UACTION_*` variables. `sudo` may also replace `PATH`. A time limit with `--as-root` needs the `timeout` command from GNU coreutils.

### Running several actions

Separate actions with a comma:

```bash
uaction clean all, build --release, test
```

A separator is a word that is just `,` or ends in `,`. Commas inside a word (`--only=a,b`) are left alone. To pass an argument that ends in a comma, end it with `,,`.

Every action in the list is checked before the first one starts, so a typo in the last action is reported before anything runs. By default the list stops at the first failure. With `--keep-going` (or `keep_going = true`) the rest still run. Ctrl-C always stops the whole list.

### How a script is run

In order of preference:

1. `interpreter` set for the action in the config
2. The file directly, if it is executable and has a shebang (or is a compiled program)
3. The shebang's interpreter, if the file has a shebang but isn't executable
4. The interpreter for its extension under `[interpreters]`

If none of these apply, uaction tells you how to fix it. It also reports missing interpreters, Windows line endings in shebangs, and missing execute permissions, each with a hint.

## Configuration

uaction looks for a workspace config in the current folder and then in each parent folder. It accepts these names: `uaction.toml` or `.uaction.toml`. The folder holding the config is the workspace root. Any option the workspace config leaves out uses the value from [`config.toml`](config.toml) in this repository, which documents every option.

```toml
[runner]
workspacefolder = "${CONFIG_DIR}"   # project root; actions run here by default
actionfolder = ".uaction"          # relative to the workspace
timeout = 0                         # seconds, 0 = no limit
inherit_env = true                  # pass your environment on to actions
verbose = false
allow_subfolders = true
keep_going = false
language = "cxx"                    # passed to actions; empty means "cxx"

[interpreters]                      # for scripts without a usable shebang
".py" = "python3"
".sh" = "sh"

[extensions.cxx]                    # file extensions per language
sources = [".cpp"]
headers = [".hpp"]

[extensions.python]
sources = [".py"]

[vars]                              # your own variables
BUILD_DIR = "${WORKSPACE}/build"

[env]                               # extra environment for every action
CMAKE_BUILD_DIR = "$BUILD_DIR"

[actions.build]
description = "Build the project"   # shown by --list and in completions
args = ["--parallel"]               # placed before the arguments you type
timeout = 300
cwd = "${WORKSPACE}/src"
interpreter = "fish"                # always run the script with this
env = { CC = "clang" }
```

uaction warns about unknown options, so typos are easy to spot. Values of the wrong type are reported as errors.

### Language and file extensions

`runner.language` tells actions which language the project uses, so that one script can serve several languages. `[extensions.<language>]` lists that language's file extensions, split into `sources` and `headers`. Actions read both from the environment (see below).

Languages you add are used alongside the defaults. A list you give replaces the default one, and a list you leave out keeps it: `sources = [".cc"]` under `[extensions.cxx]` replaces `.cpp` but keeps `.hpp`. The order is kept. Leave out `headers` for a language without header files. uaction warns if the chosen language has no `[extensions.<language>]` section; an empty section is enough if it doesn't need one.

These extensions are for the files your scripts work on. How a script itself is run is set by `[interpreters]`.

### Variable expansion

Any string value can use:

| Syntax | Meaning |
|---|---|
| `$NAME`, `${NAME}` | A built-in, a `[vars]` entry or an environment variable, looked up in that order |
| `${NAME:-fallback}` | `fallback` if `NAME` is unset or empty |
| `${NAME:?message}` | Stop with `message` if `NAME` is unset or empty |
| `${runner.timeout}` | Any other config value, by its dotted path |
| `$$` | A literal `$` |
| `~` at the start | Your home folder |

Built-ins: `CONFIG_DIR`, `WORKSPACE`, `ACTIONS` (the resolved action folder) and `PWD`. While an action runs, `ACTION` (its name) and `SCRIPT` (its full path) are also available. Variables can refer to each other, and uaction reports reference loops as errors.

### Environment given to actions

Besides your own `[env]` entries, every action gets:

- `UACTION_WORKSPACE`: the workspace root
- `UACTION_ACTION`: the action's name
- `UACTION_SCRIPT`: the script's full path
- `UACTION_ACTION_FOLDER`: the action folder
- `UACTION_LANGUAGE`: the project's language, from `runner.language` (`cxx` unless set)
- `UACTION_SOURCE_EXTENSIONS`: that language's source file extensions, separated by spaces (`.cpp`)
- `UACTION_HEADER_EXTENSIONS`: its header file extensions (`.hpp`), empty if it has none

The C++ `new`, `remove` and `reverse` use these: `new` creates files with the first extension of each kind, while the other two look for all of them. In a project with another main language they use `.cpp` and `.hpp`.

In fish, split a list with `string split -n ' ' -- $UACTION_SOURCE_EXTENSIONS`.

With `inherit_env = false`, only `PATH`, `HOME`, `USER`, `LOGNAME`, `LANG`, `TERM`, `SHELL` and `TMPDIR` are passed on from your environment.

## Exit codes

uaction exits with the action's own exit code. For a list of actions, that is the code of the first action that failed. The runner uses its own codes for these cases:

| Code | Meaning |
|---|---|
| 1 | Confirmation declined, or not possible |
| 2 | Action not found or ambiguous, or wrong command-line usage |
| 3 | Config error |
| 124 | Action timed out |
| 126 | Script can't be run |
| 127 | Interpreter not found |
| 130 | Interrupted with Ctrl-C |
| 128 + n | Action was killed by signal n |

When an action times out or is interrupted, it gets 5 seconds to clean up before it is killed.

## Project layout

```
config.toml          default config, also the template for --init
src/main.py          entry point and command-line handling
src/parse.py         argument parsing, config loading and validation
src/expand.py        variable expansion
src/find.py          finding and listing actions
src/run.py           working out how to run a script, and running it
src/init.py          --init
src/newaction.py     --new
src/removeaction.py  --remove
src/confirm.py       confirmation prompt
src/constants.py     shared constants, exit codes and the error type
.uaction/           template actions copied by --init
completions/         fish, bash and zsh completions
```
