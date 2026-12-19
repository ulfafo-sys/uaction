"""Variable expansion for config values.

Syntax inside any string:
    $NAME, ${NAME}       built-in, [vars] entry, or environment variable
    ${NAME:-fallback}    fallback if NAME is unset or empty (fallback is expanded too)
    ${NAME:?message}     error with message if NAME is unset or empty
    ${section.key}       another config value, by dotted path
    $$                   a literal $
    ~ or ~/...           at the very start of a string: the home folder

Lookup order for a plain name: built-ins, then [vars], then the environment.
Variables may refer to each other; reference loops are reported as errors.
"""

import os
import re
from pathlib import Path
from typing import Any, Callable, cast

from constants import Config, UActionError, EXIT_CONFIG_ERROR

_NAME_START = re.compile(r"[A-Za-z_]")
_BARE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_BRACE_BODY = re.compile(r"([A-Za-z_][A-Za-z0-9_.\-]*)(?:(:-|:\?)(.*))?", re.DOTALL)

# A built-in is a fixed string, or a function computing it. The function gets an
# `expand(text)` helper so it can expand config strings while loops are still detected.
Builtin = str | Callable[[Callable[[str], str]], str]


class Expander:
    def __init__(self, config: Config, builtins: dict[str, Builtin] | None = None):
        self.config = config
        self.builtins: dict[str, Builtin] = dict(builtins or {})
        self._cache: dict[str, str] = {}

    # --- public API -------------------------------------------------------

    def with_builtins(self, **extra: Builtin) -> "Expander":
        """A copy with extra built-ins, e.g. ACTION while running one action."""
        return Expander(self.config, {**self.builtins, **extra})

    def expand(self, value: Any, where: str = "") -> Any:
        """Expand every string in value (recursing into lists and tables)."""
        if isinstance(value, str):
            return self._expand_str(value, stack=(), where=where)
        if isinstance(value, list):
            items = cast(list[Any], value)
            return [self.expand(v, f"{where}[{i}]") for i, v in enumerate(items)]
        if isinstance(value, dict):
            table = cast(Config, value)
            return {k: self.expand(v, f"{where}.{k}" if where else k) for k, v in table.items()}
        return value

    # --- internals --------------------------------------------------------

    def _error(self, message: str, where: str, hint: str | None = None) -> UActionError:
        location = f" (in {where})" if where else ""
        return UActionError(f"{message}{location}", EXIT_CONFIG_ERROR, hint)

    def _expand_str(self, s: str, stack: tuple[str, ...], where: str) -> str:
        if s == "~" or s.startswith("~/"):
            s = str(Path.home()) + s[1:]

        out: list[str] = []
        i, n = 0, len(s)
        while i < n:
            ch = s[i]
            if ch != "$":
                out.append(ch)
                i += 1
                continue

            nxt = s[i + 1] if i + 1 < n else ""
            if nxt == "$":
                out.append("$")
                i += 2
            elif nxt == "{":
                end = self._matching_brace(s, i + 1)
                if end == -1:
                    raise self._error(f"Unclosed '${{' in {s!r}", where,
                                        "Close it with '}', or write $$ for a literal $.")
                out.append(self._expand_brace(s[i + 2:end], stack, where))
                i = end + 1
            elif _NAME_START.match(nxt):
                m = _BARE_NAME.match(s, i + 1)
                assert m is not None
                name = m.group(0)
                value = self._lookup(name, stack, where)
                if value is None:
                    raise self._error(f"Variable ${name} is not set", where,
                                        f"Define it under [vars], or use ${{{name}:-default}}.")
                out.append(value)
                i = m.end()
            else:
                out.append("$")  # a lone $ followed by nothing special is kept as is
                i += 1
        return "".join(out)

    @staticmethod
    def _matching_brace(s: str, open_index: int) -> int:
        depth = 0
        for j in range(open_index, len(s)):
            if s[j] == "{":
                depth += 1
            elif s[j] == "}":
                depth -= 1
                if depth == 0:
                    return j
        return -1

    def _expand_brace(self, body: str, stack: tuple[str, ...], where: str) -> str:
        m = _BRACE_BODY.fullmatch(body)
        if not m:
            raise self._error(f"Bad variable reference ${{{body}}}", where,
                                "Use ${NAME}, ${NAME:-default}, ${NAME:?message} or ${section.key}.")
        name, op, arg = m.group(1), m.group(2), m.group(3)
        value = self._lookup(name, stack, where)

        if op == ":-":
            if not value:
                return self._expand_str(arg, stack, where)
            return value
        if op == ":?":
            if not value:
                message = self._expand_str(arg, stack, where) if arg else f"{name} is not set"
                raise self._error(message, where)
            return value
        if value is None:
            raise self._error(f"Variable ${{{name}}} is not set", where,
                                f"Define it under [vars], or use ${{{name}:-default}}.")
        return value

    def _lookup(self, name: str, stack: tuple[str, ...], where: str) -> str | None:
        if name in stack:
            loop = " -> ".join((*stack[stack.index(name):], name))
            raise self._error(f"Variable reference loop: {loop}", where)
        if name in self._cache:
            return self._cache[name]

        inner = (*stack, name)
        value: str | None

        if "." in name:
            raw = self._config_path(name)
            value = None if raw is None else self._to_str(raw, inner, name)
        elif name in self.builtins:
            b = self.builtins[name]
            if callable(b):
                value = b(lambda text: self._expand_str(text, inner, name))
            else:
                value = b
        elif name in self.config.get("vars", {}):
            value = self._to_str(self.config["vars"][name], inner, f"vars.{name}")
        else:
            value = os.environ.get(name)

        if value is not None and "." not in name:
            self._cache[name] = value
        return value

    def _config_path(self, dotted: str) -> Any:
        node: Any = self.config
        for part in dotted.split("."):
            if not isinstance(node, dict):
                return None
            table = cast(Config, node)
            if part not in table:
                return None
            node = table[part]
        return node

    def _to_str(self, raw: Any, stack: tuple[str, ...], where: str) -> str:
        if isinstance(raw, str):
            return self._expand_str(raw, stack, where)
        if isinstance(raw, bool):
            return "true" if raw else "false"
        if isinstance(raw, (int, float)):
            return str(raw)
        if isinstance(raw, list):
            items = cast(list[Any], raw)
            if all(isinstance(x, (str, int, float)) for x in items):
                return " ".join(self._to_str(x, stack, where) for x in items)
        raise self._error(f"{where} is a table and can't be used inside a string", where)
