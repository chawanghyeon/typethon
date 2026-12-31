from typing import Self

from typethon import inout, own

__all__ = ["ExceptionGroup"]


class ExceptionGroup(Exception):
    message: str
    exceptions: tuple[Exception, ...]

    def __init__(self, message: str, exceptions: own[list[Exception]]) -> None:
        count = len(exceptions)
        if count == 0:
            raise ValueError("second argument (exceptions) must be a non-empty sequence")
        super().__init__(f"{message} ({count} sub-exception{'' if count == 1 else 's'})")
        self.message = message
        self.exceptions = tuple_of(exceptions)

    @property
    def args(self) -> tuple[str, ...]:
        raise NotImplementedError("read `message` and `exceptions` of a group in place of its args")

    def derive(self, exceptions: own[list[Exception]]) -> ExceptionGroup:
        return ExceptionGroup(self.message, exceptions)

    @inner
    def _BaseException__shown_args(self) -> str:
        return f"({self.message!r}, {list(self.exceptions)!r})"

    def __repr__(self) -> str:
        return f"{raw_name(self)}({self.message!r}, {list(self.exceptions)!r})"


def only_errors(errors: list[BaseException]) -> list[Exception]:
    found: list[Exception] = []
    for error in errors:
        if isinstance(error, Exception):
            found.append(error)
    return found


def group_nodes(error: Exception) -> list[Exception]:
    found = [error]
    if isinstance(error, ExceptionGroup):
        for part in error.exceptions:
            found.extend(group_nodes(part))
    return found


def group_leaves(error: Exception) -> list[Exception]:
    return [one for one in group_nodes(error) if not isinstance(one, ExceptionGroup)]


def group_like(group: ExceptionGroup, parts: own[list[Exception]]) -> Exception | None:
    if not parts:
        return None
    made = ExceptionGroup(group.message, parts)
    made.__cause__ = group.__cause__
    made.__context__ = group.__context__
    made.__suppress_context__ = group.__suppress_context__
    for note in group._BaseException__notes:
        made.add_note(note)
    return made


def as_group(error: Exception | None) -> ExceptionGroup | None:
    return error if isinstance(error, ExceptionGroup) else None


def same_cause(one: BaseException, other: BaseException) -> bool:
    first, second = one.__cause__, other.__cause__
    if first is None or second is None:
        return first is None and second is None
    return raw_is(first, second)


class Clauses:
    def __init__(self, caught: Exception) -> None:
        self.caught: Exception = caught
        self.rest: Exception | None = caught
        self.part: Exception | None = None
        self.nodes: list[Exception] = []
        self.hits: list[bool] = []
        self.at: int = 0
        self.is_again: bool = False
        self.again: list[Exception] = []
        self.raised: list[Exception] = []

    def starts(self: inout[Self]) -> int:
        rest = self.rest
        self.nodes = [] if rest is None else group_nodes(rest)
        self.hits = []
        return len(self.nodes)

    def node(self, at: int) -> Exception:
        return self.nodes[at]

    def tells(self: inout[Self], hit: bool) -> None:
        self.hits.append(hit)

    def takes(self: inout[Self]) -> bool:
        rest = self.rest
        self.is_again = False
        if rest is None or True not in self.hits:
            return False
        self.at = 0
        self.part, self.rest = self.parted(rest)
        if not isinstance(rest, ExceptionGroup):
            self.part = ExceptionGroup("", [rest])
        return True

    def parted(self: inout[Self], error: Exception) -> tuple[Exception | None, Exception | None]:
        here = self.at
        self.at += 1
        if self.hits[here]:
            self.at = here + len(group_nodes(error))
            return error, None
        if not isinstance(error, ExceptionGroup):
            return None, error
        inside: list[Exception] = []
        outside: list[Exception] = []
        for one in error.exceptions:
            hit, other = self.parted(one)
            if hit is not None:
                inside.append(hit)
            if other is not None:
                outside.append(other)
        return group_like(error, inside), group_like(error, outside)

    def whole(self: inout[Self]) -> tuple[ExceptionGroup | None, ExceptionGroup | None]:
        self.at = 0
        caught = self.caught
        inside, outside = self.parted(caught)
        return as_group(inside), as_group(outside)

    def current(self) -> ExceptionGroup:
        part = self.part
        if isinstance(part, ExceptionGroup):
            return part
        raise RuntimeError("no clause runs")

    def raises_again(self: inout[Self]) -> None:
        self.is_again = True

    def keeps(self: inout[Self], error: Exception) -> None:
        if self.is_again and raw_is(error, self.current()) and same_cause(error, self.caught):
            self.again.append(error)
        else:
            self.raised.append(error)

    def left(self) -> Exception | None:
        rest, caught = self.rest, self.caught
        if not isinstance(caught, ExceptionGroup):
            if self.raised:
                return self.raised[0]
            return self.again[0] if self.again else rest
        wanted = [] if rest is None else group_leaves(rest)
        for one in self.again:
            wanted.extend(group_leaves(one))
        left = picked_from(caught, wanted) if wanted else None
        if not self.raised:
            return left
        found = list(self.raised)
        if left is not None:
            found.append(left)
        return found[0] if len(found) == 1 else ExceptionGroup("", found)

    def surely_left(self) -> Exception:
        left = self.left()
        return self.caught if left is None else left


def picked_from(error: Exception, wanted: list[Exception]) -> Exception | None:
    if isinstance(error, ExceptionGroup):
        found: list[Exception] = []
        for one in error.exceptions:
            part = picked_from(one, wanted)
            if part is not None:
                found.append(part)
        return group_like(error, found)
    for one in wanted:
        if raw_is(one, error):
            return error
    return None
