import ast
import re
import sys
import warnings
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from importlib import import_module
from math import prod
from types import ModuleType
from typing import AnyStr, Protocol, cast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at


class Named(Protocol):
    @property
    def name(self) -> str: ...


Item = tuple[Named, object]


class State(Protocol):
    flags: int
    groups: int
    groupdict: dict[str, int]


class Body(Iterable[Item], Protocol):
    state: State

    def getwidth(self) -> tuple[int, int]: ...


PARSER: ModuleType = import_module("re._parser")
CASEFIX: ModuleType = import_module("re._casefix")
SRE: ModuleType = import_module("_sre")
MAXREPEAT: int = import_module("re._constants").MAXREPEAT
MAXGROUPS: int = PARSER.MAXGROUPS
EXTRA_CASES: dict[int, tuple[int, ...]] = CASEFIX._EXTRA_CASES

IGNORECASE, MULTILINE, DOTALL = int(re.IGNORECASE), int(re.MULTILINE), int(re.DOTALL)
UNICODE, VERBOSE, ASCII = int(re.UNICODE), int(re.VERBOSE), int(re.ASCII)
FLAG_BITS = IGNORECASE | MULTILINE | DOTALL | UNICODE | VERBOSE | ASCII
TYPE_FLAGS = UNICODE | ASCII

MATCH, CHAR, ANY, ANY_ALL, SET, SPLIT, JMP, AT, MARK = range(9)
REPEAT, MAX_UNTIL, MIN_UNTIL, REP1_MAX, REP1_MIN, BACKREF, COND, ASSERT, ATOMIC, END, FAIL, SEEN = range(9, 21)
HEAD = 10
SET_BITS = (0, 0, 0, 0)
EMPTY_BOUNDARY = 1
LITERAL_ITEM, CATEGORY_ITEM = 0, 1
CATEGORY_BASE = {
    "CATEGORY_DIGIT": 0,
    "CATEGORY_NOT_DIGIT": 1,
    "CATEGORY_SPACE": 2,
    "CATEGORY_NOT_SPACE": 3,
    "CATEGORY_WORD": 4,
    "CATEGORY_NOT_WORD": 5,
}
ASCII_CATEGORY, RUST_CATEGORY = 8, 16
BEGIN, END_EXACT, END_NEWLINE, BEGIN_LINE, END_LINE, BOUNDARY, NOT_BOUNDARY, BOUNDARY_ASCII, NOT_BOUNDARY_ASCII = range(
    9
)
LINE_ANCHORS = {
    "AT_BEGINNING": (BEGIN, BEGIN_LINE),
    "AT_BEGINNING_STRING": (BEGIN, BEGIN),
    "AT_END": (END_NEWLINE, END_LINE),
    "AT_END_STRING": (END_EXACT, END_EXACT),
}
WORD_ANCHORS = {"AT_BOUNDARY": (BOUNDARY, BOUNDARY_ASCII), "AT_NON_BOUNDARY": (NOT_BOUNDARY, NOT_BOUNDARY_ASCII)}
MAX_REPEAT = 1000
MAX_COUNT = 2**31 - 2
MAX_WORDS = 100000
MAX_STATES = 2**31 - 1
CASED_LIMIT = 0x1F000
ASCII_LIMIT = 128
RUN_TIME_COMPILER = "$re_compiled_text"
TEMPLATE_ERRORS = (re.error, IndexError, ValueError)


@dataclass(frozen=True)
class Regex:
    code: tuple[int, ...]
    unicode: bool
    pattern: str | bytes = ""
    flags: int = 0
    groups: int = 0
    names: tuple[str, ...] = ("",)
    linear: tuple[int, ...] = ()
    lowers: bool = False


@cache
def lowered(ascii_only: bool) -> tuple[int, ...]:
    lower = SRE.ascii_tolower if ascii_only else SRE.unicode_tolower
    return tuple(lower(c) for c in range(ASCII_LIMIT if ascii_only else CASED_LIMIT))


@cache
def lowered_from(ascii_only: bool) -> dict[int, list[int]]:
    found: dict[int, list[int]] = defaultdict(list)
    for c, low in enumerate(lowered(ascii_only)):
        found[low].append(c)
    return found


def merged(points: list[int]) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    for c in points:
        if runs and runs[-1][1] + 1 == c:
            runs[-1] = (runs[-1][0], c)
        else:
            runs.append((c, c))
    return runs


def grown(members: set[int], more: Mapping[int, Iterable[int]]) -> set[int]:
    return {c for m in members for c in more.get(m, ())}


def fold_ranges(ranges: list[tuple[int, int]], ascii_only: bool) -> list[tuple[int, int]] | None:
    table = lowered(ascii_only)
    iscased = SRE.ascii_iscased if ascii_only else SRE.unicode_iscased
    fixes = {} if ascii_only else EXTRA_CASES
    limit = len(table)
    members: set[int] = set()
    plain: list[tuple[int, int]] = []
    cased = False
    for low, high in ranges:
        below = range(low, min(high + 1, limit))
        cased = cased or any(map(iscased, below))
        members.update(table[c] for c in below)
        if high >= limit:
            plain.append((max(low, limit), high))
    if not cased:
        return None
    members |= grown(members, fixes)
    spread = grown(members, lowered_from(ascii_only))
    return merged(sorted(spread)) + plain


@cache
def cased_ranges() -> list[tuple[int, int]]:
    return merged([c for c in range(CASED_LIMIT) if SRE.unicode_iscased(c)])


@cache
def lower_pairs() -> list[tuple[int, int]]:
    return [(c, low) for c, low in enumerate(lowered(False)) if c >= ASCII_LIMIT and c != low]


@cache
def case_folds() -> tuple[tuple[int, int], ...]:
    folded = ((c, min((low, *EXTRA_CASES.get(low, ())))) for c, low in enumerate(lowered(False)))
    return tuple((c, letter) for c, letter in folded if letter != c)


@cache
def case_partners() -> list[tuple[int, int]]:
    spread = lowered_from(False)
    found: list[tuple[int, int]] = []
    for c, low in enumerate(lowered(False)):
        same = grown({low, *EXTRA_CASES.get(low, ())}, spread) - {c}
        found += [(c, other) for other in sorted(same)]
    return found


def subpattern(argument: object) -> tuple[int | None, int, int, Iterable[Item]]:
    return cast(tuple[int | None, int, int, Iterable[Item]], argument)


def combined(flags: int, added: int, removed: int) -> int:
    if added & TYPE_FLAGS:
        flags &= ~TYPE_FLAGS
    return (flags | added) & ~removed


class Emitter:
    def __init__(self, node: ast.AST, pattern: str | bytes, rust: bool, linear: bool = False) -> None:
        self.node = node
        self.pattern = pattern
        self.rust = rust
        self.linear = linear
        self.tied = False
        self.around: list[tuple[int, int, int]] = []
        self.states = 0
        self.code: list[int] = [0] * HEAD
        self.loops = 0
        self.sets = 0
        self.unicode = False
        self.lowers = False

    def unsupported(self, what: str) -> CompileError:
        return error_at(
            self.node, Code.UNSUPPORTED_SYNTAX, f"the pattern {self.pattern!r} uses {what}, which is not supported"
        )

    def python_only(self, what: str) -> None:
        self.tied = True
        if self.rust:
            raise self.unsupported(what)

    def emit(self, *words: int) -> int:
        at = len(self.code)
        self.code.extend(words)
        if self.size() > MAX_WORDS and not self.linear:
            raise self.unsupported("more than it can be compiled to")
        return at

    def size(self) -> int:
        return len(self.code) - self.sets * len(SET_BITS)

    def remember(self) -> int:
        at = len(self.code)
        if self.linear:
            self.emit(SEEN, self.states, len(self.around), *(word for loop in self.around for word in loop))
            self.states += prod((most + 1) * (1 + empty) for _, most, empty in self.around)
        return at

    def items(self, body: Iterable[Item], flags: int) -> None:
        for op, argument in list(body):
            step = getattr(self, f"op_{op.name}", None)
            if step is None:
                raise self.unsupported(f"`{op.name}`")
            step(argument, flags)

    def single(self, code: int, flags: int, negated: bool) -> None:
        folded = self.folded([(code, code)], flags)
        if folded is None and not negated:
            self.emit(CHAR, code)
        else:
            self.emit_set(negated, folded if folded is not None else [(code, code)], [])

    def folded(self, ranges: list[tuple[int, int]], flags: int) -> list[tuple[int, int]] | None:
        if not flags & IGNORECASE:
            return None
        return fold_ranges(ranges, bool(flags & ASCII))

    def emit_set(self, negated: bool, ranges: list[tuple[int, int]], categories: list[int]) -> None:
        found = [(LITERAL_ITEM, low, high) for low, high in ranges]
        found += [(CATEGORY_ITEM, c, 0) for c in categories]
        self.sets += 1
        self.emit(SET, int(negated), len(found), *SET_BITS, *(word for item in found for word in item))

    def op_LITERAL(self, argument: object, flags: int) -> None:
        self.single(cast(int, argument), flags, False)

    def op_NOT_LITERAL(self, argument: object, flags: int) -> None:
        self.single(cast(int, argument), flags, True)

    def op_ANY(self, argument: object, flags: int) -> None:
        self.emit(ANY_ALL if flags & DOTALL else ANY)

    def op_FAILURE(self, argument: object, flags: int) -> None:
        self.emit(FAIL)

    def category(self, name: str, flags: int) -> int:
        if name not in CATEGORY_BASE:
            raise self.unsupported(f"`{name}` in a set")
        self.unicode = self.unicode or not flags & ASCII
        return CATEGORY_BASE[name] | (ASCII_CATEGORY if flags & ASCII else 0) | (RUST_CATEGORY if self.rust else 0)

    def member(self, op: Named, argument: object, flags: int, found: tuple[list[tuple[int, int]], list[int]]) -> None:
        ranges, categories = found
        if op.name == "LITERAL":
            ranges.append((cast(int, argument), cast(int, argument)))
        elif op.name == "RANGE":
            ranges.append(cast(tuple[int, int], argument))
        elif op.name == "CATEGORY":
            categories.append(self.category(cast(Named, argument).name, flags))
        else:
            raise self.unsupported(f"`{op.name}` in a set")

    def op_IN(self, argument: object, flags: int) -> None:
        members = list(cast(Iterable[Item], argument))
        negated = bool(members) and members[0][0].name == "NEGATE"
        found: tuple[list[tuple[int, int]], list[int]] = ([], [])
        for op, a in members[int(negated) :]:
            self.member(op, a, flags, found)
        folded = self.folded(found[0], flags)
        self.emit_set(negated, found[0] if folded is None else folded, found[1])

    def anchor(self, name: str, flags: int) -> int:
        if name in WORD_ANCHORS:
            self.unicode = self.unicode or not flags & ASCII
            return WORD_ANCHORS[name][bool(flags & ASCII)]
        if name not in LINE_ANCHORS:
            raise self.unsupported(f"`{name}`")
        if self.rust and name == "AT_END":
            return END_EXACT
        return LINE_ANCHORS[name][bool(flags & MULTILINE)]

    def op_AT(self, argument: object, flags: int) -> None:
        self.emit(AT, self.anchor(cast(Named, argument).name, flags))

    def op_SUBPATTERN(self, argument: object, flags: int) -> None:
        group, added, removed, body = subpattern(argument)
        if self.rust and (added or removed):
            raise self.unsupported("flags inside a group")
        inner = combined(flags, added, removed)
        if group and not self.rust:
            self.emit(MARK, 2 * group)
        self.items(body, inner)
        if group and not self.rust:
            self.emit(MARK, 2 * group + 1)

    def op_BRANCH(self, argument: object, flags: int) -> None:
        _, branches = cast(tuple[object, list[Iterable[Item]]], argument)
        jumps: list[int] = []
        self.remember()
        for k, branch in enumerate(branches):
            split = -1 if k == len(branches) - 1 else self.emit(SPLIT, 0, 0)
            self.items(branch, flags)
            if split >= 0:
                jumps.append(self.emit(JMP, 0))
                self.split_to(split, len(self.code), True)
        for jump in jumps:
            self.code[jump + 1] = len(self.code)

    def split_to(self, split: int, target: int, greedy: bool) -> None:
        enter = split + 3
        self.code[split + 1], self.code[split + 2] = (enter, target) if greedy else (target, enter)

    def unit(self, body: Iterable[Item], flags: int) -> list[int] | None:
        items = list(body)
        if len(items) != 1:
            return None
        op, argument = items[0]
        if op.name == "SUBPATTERN":
            group, added, removed, inner = subpattern(argument)
            return None if group else self.unit(inner, combined(flags, added, removed))
        if op.name not in ("LITERAL", "NOT_LITERAL", "ANY", "IN"):
            return None
        start = len(self.code)
        self.items(items, flags)
        words = self.code[start:]
        del self.code[start:]
        return words

    def checked_counts(self, low: int, high: int, unbounded: bool) -> None:
        limit = MAX_REPEAT if self.rust else MAX_COUNT
        if low > limit or (not unbounded and high > limit):
            raise self.unsupported(f"a repetition of more than {limit}")

    def repeat(self, argument: object, flags: int, greedy: bool) -> None:
        low, high, body = cast(tuple[int, int, Iterable[Item]], argument)
        unbounded = high == MAXREPEAT
        self.checked_counts(low, high, unbounded)
        if self.rust:
            self.unrolled(low, high, body, greedy)
        else:
            self.counted(low, -1 if unbounded else high, body, flags, greedy)

    def unrolled(self, low: int, high: int, body: Iterable[Item], greedy: bool) -> None:
        items = list(body)
        for _ in range(low):
            self.items(items, UNICODE)
        if high == MAXREPEAT:
            start = self.emit(SPLIT, 0, 0)
            self.items(items, UNICODE)
            self.emit(JMP, start)
            self.split_to(start, len(self.code), greedy)
            return
        splits = []
        for _ in range(high - low):
            splits.append(self.emit(SPLIT, 0, 0))
            self.items(items, UNICODE)
        for split in splits:
            self.split_to(split, len(self.code), greedy)

    def counted(self, low: int, high: int, body: Iterable[Item], flags: int, greedy: bool) -> None:
        items = list(body)
        unit = None if self.linear else self.unit(items, flags)
        if unit is not None:
            self.emit(REP1_MAX if greedy else REP1_MIN, low, high, len(unit), *unit)
            return
        loop = self.loops
        self.loops += 1
        start = self.emit(REPEAT, loop, low, high, 0)
        empty = int(cast(Body, body).getwidth()[0] == 0)
        self.around.append((loop, low if high < 0 else high, empty))
        self.items(items, flags)
        self.code[start + 4] = self.remember()
        self.around.pop()
        self.emit(MAX_UNTIL if greedy else MIN_UNTIL, loop, low, high, start + 5)

    def op_MAX_REPEAT(self, argument: object, flags: int) -> None:
        self.repeat(argument, flags, True)

    def op_MIN_REPEAT(self, argument: object, flags: int) -> None:
        self.repeat(argument, flags, False)

    def op_POSSESSIVE_REPEAT(self, argument: object, flags: int) -> None:
        self.python_only("a possessive repeat")
        self.emit(ATOMIC)
        self.repeat(argument, flags, True)
        self.emit(END)

    def op_ATOMIC_GROUP(self, argument: object, flags: int) -> None:
        self.python_only("an atomic group")
        self.emit(ATOMIC)
        self.items(cast(Iterable[Item], argument), flags)
        self.emit(END)

    def look(self, argument: object, flags: int, negated: bool) -> None:
        self.python_only("a look-around")
        direction, body = cast(tuple[int, Body], argument)
        back = 0
        if direction < 0:
            low, high = body.getwidth()
            if low != high:
                raise self.unsupported("a look-behind of variable width")
            back = low
        at = self.emit(ASSERT, int(negated), back, 0)
        self.items(body, flags)
        self.emit(END)
        self.code[at + 3] = len(self.code)

    def op_ASSERT(self, argument: object, flags: int) -> None:
        self.look(argument, flags, False)

    def op_ASSERT_NOT(self, argument: object, flags: int) -> None:
        self.look(argument, flags, True)

    def op_GROUPREF(self, argument: object, flags: int) -> None:
        self.python_only("a back reference")
        folds = (1 if flags & ASCII else 2) if flags & IGNORECASE else 0
        self.lowers = self.lowers or folds == 2
        self.emit(BACKREF, cast(int, argument), folds)

    def op_GROUPREF_EXISTS(self, argument: object, flags: int) -> None:
        self.python_only("a conditional group")
        group, yes, no = cast(tuple[int, Iterable[Item], Iterable[Item] | None], argument)
        cond = self.emit(COND, group, 0)
        self.items(yes, flags)
        if no is None:
            self.code[cond + 2] = len(self.code)
            return
        jump = self.emit(JMP, 0)
        self.code[cond + 2] = len(self.code)
        self.items(no, flags)
        self.code[jump + 1] = len(self.code)


def parse_pattern(pattern: str | bytes, node: ast.AST, flags: int) -> Body:
    if flags & ~FLAG_BITS:
        raise error_at(node, Code.INVALID_CONSTANT, f"the flags of the pattern {pattern!r} are not supported")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            re.compile(pattern, flags)
            return cast(Body, PARSER.parse(pattern, flags))
    except (re.error, ValueError, OverflowError, RecursionError) as e:
        raise error_at(
            node, Code.INVALID_CONSTANT, f"the pattern {pattern!r} is not a regular expression: {e}"
        ) from None


def reading_flags(pattern: str | bytes, flags: int) -> int:
    return flags | ASCII if isinstance(pattern, bytes) else flags


def finished(emitter: Emitter, groups: int) -> tuple[int, ...]:
    emitter.emit(MATCH)
    boundary = EMPTY_BOUNDARY if emitter.rust or sys.version_info >= (3, 14) else 0
    code = emitter.code
    code[:5] = [len(code), 2 * groups, emitter.loops, boundary, (emitter.states + 7) // 8]
    return tuple(code)


def linear_code(parsed: Body, first: Emitter) -> tuple[int, ...]:
    if first.rust or first.tied:
        return ()
    emitter = Emitter(first.node, first.pattern, False, linear=True)
    emitter.items(parsed, reading_flags(first.pattern, parsed.state.flags))
    fits = 0 < emitter.states <= MAX_STATES and emitter.size() <= MAX_WORDS
    return finished(emitter, parsed.state.groups) if fits else ()


def compile_regex(pattern: str | bytes, node: ast.AST, flags: int = 0, rust: bool = True) -> Regex:
    parsed = parse_pattern(pattern, node, flags)
    state = parsed.state
    emitter = Emitter(node, pattern, rust)
    if rust and state.flags & ~UNICODE:
        raise emitter.unsupported("flags")
    emitter.items(parsed, reading_flags(pattern, state.flags))
    names = [""] * state.groups
    for name, index in state.groupdict.items():
        names[index] = name
    code, linear = finished(emitter, state.groups), linear_code(parsed, emitter)
    return Regex(code, emitter.unicode, pattern, state.flags, state.groups - 1, tuple(names), linear, emitter.lowers)


def template_parts(parsed: object, empty: AnyStr) -> tuple[list[AnyStr], list[int]]:
    literals: list[AnyStr] = []
    groups: list[int] = []
    current = empty
    if isinstance(parsed, tuple):
        slots, texts = parsed
        for at, text in enumerate(texts):
            if text is None:
                literals.append(current)
                current = empty
                groups.append(dict(slots)[at])
            else:
                current += text
    else:
        for part in cast(list[AnyStr | int], parsed):
            if isinstance(part, int):
                literals.append(current)
                current = empty
                groups.append(part)
            else:
                current += part
    literals.append(current)
    return literals, groups


def compile_template(template: str | bytes, regex: Regex, node: ast.AST) -> tuple[Sequence[str | bytes], list[int]]:
    compiled = re.compile(regex.pattern, regex.flags)
    try:
        parsed = PARSER.parse_template(template, compiled)
        return template_parts(parsed, "") if isinstance(template, str) else template_parts(parsed, b"")
    except TEMPLATE_ERRORS as e:
        raise error_at(
            node, Code.INVALID_CONSTANT, f"the replacement {template!r} does not fit the pattern {regex.pattern!r}: {e}"
        ) from None
