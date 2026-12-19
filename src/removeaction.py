"""`uaction --remove NAME`: delete an action script from the workspace's action folder."""

from constants import UActionError, EXIT_OK, EXIT_CANNOT_EXECUTE
from confirm import confirm
import find
import parse


def remove_action(name: str, config: parse.LoadedConfig, assume_yes: bool, dry_run: bool) -> int:
    folder = config.action_folder
    # Only finds files listed as actions, so nothing outside the action folder can match.
    path = find.find_action(name, folder, config.runner("allow_subfolders"))
    if dry_run:
        print(f"Would remove {path}")
        return EXIT_OK

    confirm(f"Permanently delete {path}?", assume_yes)
    try:
        path.unlink()  # for a symlink, this removes the link and not its target
    except OSError as err:
        raise UActionError(f"Can't remove {path}: {err.strerror}", EXIT_CANNOT_EXECUTE) from err
    print(f"Removed {path}")
    return EXIT_OK
