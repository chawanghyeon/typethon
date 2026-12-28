from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from typing import Final

from typethon import own

PYTHON: Final = 311


class Filter:
    def __init__(self, action: str, lineno: int, key: str, covers: own[Callable[[Exception, str], bool]]) -> None:
        self.action: str = action
        self.lineno: int = lineno
        self.key: str = key
        self.covers: Callable[[Exception, str], bool] = covers


class WarningMessage:
    def __init__(self, *, ttw__message: own[Exception], ttw__filename: str, ttw__lineno: int) -> None:
        self.message: Exception = ttw__message
        self.filename: str = ttw__filename
        self.lineno: int = ttw__lineno


FILTERS: list[Filter] = []
SAVED: list[list[Filter]] = []
RECORDS: list[list[WarningMessage]] = []
TARGETS: list[int] = []
VERSION: list[int] = []
SEEN: dict[str, int] = {}


class Records:
    def __init__(self, number: int) -> None:
        self.ttw__number: int = number

    def __len__(self) -> int:
        return len(RECORDS[self.ttw__number])

    def __getitem__(self, index: int) -> WarningMessage:
        return RECORDS[self.ttw__number][index]

    def __iter__(self) -> Iterator[WarningMessage]:
        i = 0
        while i < len(self):
            yield self[i]
            i += 1

    def clear(self) -> None:
        RECORDS[self.ttw__number].clear()


def prepare() -> None:
    if len(VERSION) > 0:
        return
    VERSION.append(1)
    FILTERS.append(
        Filter("default", 0, "main", lambda error, name: isinstance(error, DeprecationWarning) and name == "__main__")
    )
    FILTERS.append(Filter("ignore", 0, "1", lambda error, name: isinstance(error, DeprecationWarning)))
    FILTERS.append(Filter("ignore", 0, "2", lambda error, name: isinstance(error, PendingDeprecationWarning)))
    FILTERS.append(Filter("ignore", 0, "3", lambda error, name: isinstance(error, ImportWarning)))
    FILTERS.append(Filter("ignore", 0, "4", lambda error, name: isinstance(error, ResourceWarning)))


def check_filter(action: str, lineno: int) -> None:
    known = action in ("error", "ignore", "always", "default", "module", "once")
    problem = "" if known or (PYTHON >= 314 and action == "all") else f"invalid action: {action!r}"
    if problem == "" and lineno < 0:
        problem = "lineno must be an int >= 0"
    if problem != "" and PYTHON < 313:
        raise AssertionError(problem)
    if problem != "":
        raise ValueError(problem)


def simplefilter(
    action: str, shown: str, covers: own[Callable[[Exception, str], bool]], lineno: int, append: bool
) -> None:
    check_filter(action, lineno)
    prepare()
    VERSION[0] += 1
    key = f"{action}\n{lineno}\n{shown}"
    for i in range(len(FILTERS)):
        if FILTERS[i].key == key:
            if append:
                return
            FILTERS.pop(i)
            break
    if append:
        FILTERS.append(Filter(action, lineno, key, covers))
    else:
        FILTERS.insert(0, Filter(action, lineno, key, covers))


def resetwarnings() -> None:
    prepare()
    VERSION[0] += 1
    FILTERS.clear()


class catch_warnings:
    def __init__(self, record: bool) -> None:
        self.ttw__record: bool = record

    def __enter__(self) -> Records:
        prepare()
        VERSION[0] += 1
        SAVED.append(FILTERS.copy())
        target = TARGETS[-1] if len(TARGETS) > 0 else -1
        if self.ttw__record:
            target = len(RECORDS)
            RECORDS.append([])
        TARGETS.append(target)
        return Records(target)

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        VERSION[0] += 1
        FILTERS.clear()
        FILTERS.extend(SAVED.pop())
        TARGETS.pop()


def action_for(message: Exception, lineno: int, module: str) -> str:
    for entry in FILTERS:
        if (entry.lineno == 0 or entry.lineno == lineno) and entry.covers(message, module):
            return entry.action
    return "default"


def marked(key: str) -> bool:
    if SEEN.get(key, 0) == VERSION[0]:
        return True
    SEEN[key] = VERSION[0]
    return False


def warn(message: own[Exception], at: tuple[str, int, str, str]) -> None:
    if not isinstance(message, Warning):
        warn(UserWarning(str(message)), at)
        return
    prepare()
    path, lineno, line, module = at
    text = f"{type(message).__name__}: {message}"
    key = f"{lineno}\n{path}\n{text}"
    if SEEN.get(key, 0) == VERSION[0]:
        return
    action = action_for(message, lineno, module)
    if action == "error":
        raise message
    if action == "ignore":
        return
    if action not in ("always", "all"):
        SEEN[key] = VERSION[0]
    if (action == "once" and marked(f"once\n{text}")) or (action == "module" and marked(f"module\n{path}\n{text}")):
        return
    target = TARGETS[-1] if len(TARGETS) > 0 else -1
    if target >= 0:
        RECORDS[target].append(WarningMessage(ttw__message=message, ttw__filename=path, ttw__lineno=lineno))
        return
    source = f"  {line}\n" if line != "" else ""
    print(f"{path}:{lineno}: {text}\n{source}", end="", file=sys.stderr)


def warn__text(message: str, at: tuple[str, int, str, str]) -> None:
    warn(UserWarning(message), at)


__all__ = ["WarningMessage", "catch_warnings", "resetwarnings", "simplefilter", "warn", "warn__text"]
