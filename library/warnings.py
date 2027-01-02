import re
import sys
from collections.abc import Callable, Iterator
from typing import Literal

from _warned import made, place_file, place_line, raw_caller, raw_caller_above
from typethon import borrow, inout, own

__all__ = [
    "WarningMessage",
    "catch_warnings",
    "filterwarnings",
    "formatwarning",
    "resetwarnings",
    "simplefilter",
    "warn",
    "warn_explicit",
]
__lacks__ = {
    "deprecated": "write `warnings.warn(text, DeprecationWarning, stacklevel=2)` as the first line of the function",
    "filters": "write `with warnings.catch_warnings():` around the filters that should end",
    "showwarning": "write `with warnings.catch_warnings(record=True) as caught:` and go through `caught`",
}

ACTIONS = ("default", "error", "ignore", "always", "all", "module", "once")


@handle
class Filter:
    def __init__(self, action: str, lineno: int, shown: str, covers: own[Callable[[Warning], bool]]) -> None:
        self.action: str = action
        self.lineno: int = lineno
        self.key: str = f"{action}\n{lineno}\n{shown}"
        self.covers: Callable[[Warning], bool] = covers


class WarningMessage:
    message: Warning
    filename: str
    lineno: int

    def __init__(self, message: own[Warning], filename: str, lineno: int) -> None:
        self.message = message
        self.filename = filename
        self.lineno = lineno

    @property
    @class_part
    def category(self) -> borrow[Warning]:
        return self.message


class Shared:
    def __init__(self) -> None:
        self.filters: list[Filter] = first_filters()
        self.saved: list[list[Filter]] = []
        self.records: list[Cell[list[WarningMessage]] | None] = []
        self.version: int = 1
        self.seen: dict[str, int] = {}
        self.once: dict[str, int] = {}


def ignores[W: Warning](category: type[W], key: str) -> Filter:
    return Filter("ignore", 0, key, lambda error: isinstance(error, W))


def first_filters() -> list[Filter]:
    return [
        Filter("default", 0, "main", lambda error: isinstance(error, DeprecationWarning)),
        ignores(PendingDeprecationWarning, "pending"),
        ignores(ImportWarning, "import"),
        ignores(ResourceWarning, "resource"),
    ]


shared = Shared()


def added(one: Filter, append: bool) -> None:
    global shared
    if one.action not in ACTIONS:
        raise ValueError(f"invalid action: {one.action!r}")
    if one.lineno < 0:
        raise ValueError("lineno must be an int >= 0")
    shared.version += 1
    same = [at for at, other in enumerate(shared.filters) if other.key == one.key]
    if len(same) > 0:
        if append:
            return
        shared.filters.pop(same[0])
    shared.filters.insert(len(shared.filters) if append else 0, one)


def simplefilter[W: Warning = Warning](action: str, category: type[W] = None, lineno: int = 0, append: bool = False) -> None:
    added(Filter(action, lineno, W.__name__, lambda error: isinstance(error, W)), append)


def filterwarnings[W: Warning = Warning](
    action: str, message: str = "", category: type[W] = None, module: str = "", lineno: int = 0, append: bool = False
) -> None:
    text = re.compile(message, re.I)
    fits = re.compile(module).match("__main__") is not None
    shown = f"{W.__name__}\n{message}\n{module}"
    added(
        Filter(
            action, lineno, shown, lambda error: fits and isinstance(error, W) and text.match(str(error)) is not None
        ),
        append,
    )


def resetwarnings() -> None:
    global shared
    shared.version += 1
    shared.filters.clear()


def line_of(filename: str, lineno: int) -> str:
    try:
        with open(filename, encoding="utf-8", errors="replace") as file:
            for at, line in enumerate(file, 1):
                if at == lineno:
                    return line.strip()
    except OSError:
        pass
    return ""


def formatted(name: str, message: str, filename: str, lineno: int, line: str | None) -> str:
    source = line_of(filename, lineno) if line is None else line.strip()
    below = f"  {source}\n" if source != "" else ""
    return f"{filename}:{lineno}: {name}: {message}\n{below}"


def formatwarning[W: Warning](
    message: str | Warning, category: type[W], filename: str, lineno: int, line: str | None = None
) -> str:
    return formatted(W.__name__, str(message), filename, lineno, line)


def was_seen(seen: inout[dict[str, int]], key: str, version: int) -> bool:
    if seen.get(key, 0) == version:
        return True
    seen[key] = version
    return False


def action_for(error: Warning, lineno: int) -> str:
    for one in shared.filters:
        if one.lineno in (0, lineno) and one.covers(error):
            return one.action
    return "default"


def told(error: own[Warning], filename: str, lineno: int, is_kept: bool = True) -> None:
    global shared
    name = type(error).__name__
    text = str(error)
    key = f"{name}\n{text}"
    here = f"{filename}\n{lineno}\n{key}"
    if is_kept and shared.seen.get(here, 0) == shared.version:
        return
    action = action_for(error, lineno)
    if action == "error":
        raise error
    if action == "ignore":
        return
    if is_kept and action not in ("always", "all"):
        shared.seen[here] = shared.version
    if action == "once" and was_seen(shared.once, key, 1):
        return
    if action == "module" and was_seen(shared.seen, f"{filename}\n0\n{key}", shared.version):
        return
    kept = shared.records[-1] if len(shared.records) > 0 else None
    if kept is not None:
        kept.at().append(WarningMessage(error, filename, lineno))
        return
    print(formatted(name, text, filename, lineno, None), end="", file=sys.stderr)


def warn[W: Warning = UserWarning](message: own[str | Warning], category: type[W] = None, stacklevel: Literal[1] = 1) -> None:
    at = raw_caller()
    told(made(message, W), place_file(at), place_line(at))


def warn__stacklevel[W: Warning = UserWarning](message: own[str | Warning], category: type[W] = None, stacklevel: Literal[1, 2] = 1) -> None:
    at = raw_caller_above()
    told(made(message, W), place_file(at), place_line(at))


def warn_explicit[W: Warning](message: own[str | Warning], category: type[W], filename: str, lineno: int) -> None:
    told(made(message, W), filename, lineno, False)


@handle
class Records:
    def __init__(self, kept: Cell[list[WarningMessage]]) -> None:
        self.kept: Cell[list[WarningMessage]] = kept

    def __len__(self) -> int:
        return len(self.kept.at())

    def __getitem__(self, index: int) -> borrow[WarningMessage]:
        return self.kept.at()[index]

    def __iter__(self) -> Iterator[Lent[WarningMessage]]:
        at = 0
        while at < len(self):
            yield self.kept.at()[at]
            at += 1

    def clear(self) -> None:
        self.kept.at().clear()


class catch_warnings:
    def __init__(self, record: bool, first: own[list[Filter]], append: bool) -> None:
        self.record: bool = record
        self.first: list[Filter] = first
        self.append: bool = append

    def __enter__(self) -> Records:
        global shared
        shared.version += 1
        shared.saved.append(shared.filters.copy())
        kept: list[WarningMessage] = []
        records = cell(kept)
        above = shared.records[-1] if len(shared.records) > 0 else None
        shared.records.append(records if self.record else above)
        for one in self.first:
            added(one, self.append)
        return Records(records)

    def __exit__(self) -> None:
        global shared
        shared.version += 1
        shared.filters = shared.saved.pop()
        shared.records.pop()


def catch_warnings__made[W: Warning = Warning](
    *,
    record: bool = False,
    action: str | None = None,
    category: type[W] = None,
    lineno: int = 0,
    append: bool = False,
) -> catch_warnings:
    first: list[Filter] = []
    if action is not None:
        first.append(Filter(action, lineno, W.__name__, lambda error: isinstance(error, W)))
    return catch_warnings(record, first, append)
