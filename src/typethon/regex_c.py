import ast
import re
from collections.abc import Iterable
from dataclasses import dataclass
from importlib import import_module
from types import ModuleType
from typing import Protocol, cast

from typethon.codes import Code
from typethon.errors import CompileError, error_at
from typethon.unicode import ranges


class Named(Protocol):
    @property
    def name(self) -> str: ...


Item = tuple[Named, object]
PARSER: ModuleType = import_module("re._parser")
MAXREPEAT: int = import_module("re._constants").MAXREPEAT

MATCH, CHAR, ANY, SET, SPLIT, JMP, AT = range(7)
LITERAL_ITEM, CATEGORY_ITEM = 0, 1
CATEGORIES = {
    "CATEGORY_DIGIT": 0,
    "CATEGORY_NOT_DIGIT": 1,
    "CATEGORY_SPACE": 2,
    "CATEGORY_NOT_SPACE": 3,
    "CATEGORY_WORD": 4,
    "CATEGORY_NOT_WORD": 5,
}
ANCHORS = {
    "AT_BEGINNING": 0,
    "AT_BEGINNING_STRING": 0,
    "AT_END": 1,
    "AT_END_STRING": 1,
    "AT_BOUNDARY": 4,
    "AT_NON_BOUNDARY": 5,
}
MAX_REPEAT = 1000
MAX_WORDS = 20000
UNICODE_TABLES = "tt_re_unicode_tables"


@dataclass(frozen=True)
class Regex:
    code: tuple[int, ...]
    unicode: bool


class Emitter:
    def __init__(self, node: ast.AST, pattern: str) -> None:
        self.node = node
        self.pattern = pattern
        self.code: list[int] = [0]
        self.unicode = False

    def unsupported(self, what: str) -> CompileError:
        return error_at(
            self.node, Code.UNSUPPORTED_SYNTAX, f"the pattern {self.pattern!r} uses {what}, which is not supported"
        )

    def emit(self, *words: int) -> int:
        at = len(self.code)
        self.code.extend(words)
        if len(self.code) > MAX_WORDS:
            raise self.unsupported("more than it can be compiled to")
        return at

    def items(self, body: Iterable[Item]) -> None:
        for op, argument in list(body):
            step = getattr(self, f"op_{op.name}", None)
            if step is None:
                raise self.unsupported(f"`{op.name}`")
            step(argument)

    def op_LITERAL(self, argument: object) -> None:
        self.emit(CHAR, cast(int, argument))

    def op_NOT_LITERAL(self, argument: object) -> None:
        code = cast(int, argument)
        self.emit(SET, 1, 1, LITERAL_ITEM, code, code)

    def op_ANY(self, argument: object) -> None:
        self.emit(ANY)

    def set_item(self, op: Named, argument: object) -> tuple[int, int, int]:
        if op.name == "LITERAL":
            return (LITERAL_ITEM, cast(int, argument), cast(int, argument))
        if op.name == "RANGE":
            low, high = cast(tuple[int, int], argument)
            return (LITERAL_ITEM, low, high)
        if op.name == "CATEGORY" and cast(Named, argument).name in CATEGORIES:
            self.unicode = True
            return (CATEGORY_ITEM, CATEGORIES[cast(Named, argument).name], 0)
        raise self.unsupported(f"`{op.name}` in a set")

    def op_IN(self, argument: object) -> None:
        members = list(cast(Iterable[Item], argument))
        negated = bool(members) and members[0][0].name == "NEGATE"
        found = [self.set_item(op, a) for op, a in members[int(negated) :]]
        self.emit(SET, int(negated), len(found), *(word for item in found for word in item))

    def op_AT(self, argument: object) -> None:
        name = cast(Named, argument).name
        if name not in ANCHORS:
            raise self.unsupported(f"`{name}`")
        self.emit(AT, ANCHORS[name])

    def op_SUBPATTERN(self, argument: object) -> None:
        _, added, removed, body = cast(tuple[object, int, int, Iterable[Item]], argument)
        if added or removed:
            raise self.unsupported("flags inside a group")
        self.items(body)

    def op_BRANCH(self, argument: object) -> None:
        _, branches = cast(tuple[object, list[Iterable[Item]]], argument)
        jumps: list[int] = []
        for k, branch in enumerate(branches):
            split = -1 if k == len(branches) - 1 else self.emit(SPLIT, 0, 0)
            self.items(branch)
            if split >= 0:
                jumps.append(self.emit(JMP, 0))
                self.split_to(split, len(self.code), True)
        for jump in jumps:
            self.code[jump + 1] = len(self.code)

    def split_to(self, split: int, target: int, greedy: bool) -> None:
        enter = split + 3
        self.code[split + 1], self.code[split + 2] = (enter, target) if greedy else (target, enter)

    def repeat(self, argument: object, greedy: bool) -> None:
        low, high, body = cast(tuple[int, int, Iterable[Item]], argument)
        unbounded = high == MAXREPEAT
        if low > MAX_REPEAT or (not unbounded and high > MAX_REPEAT):
            raise self.unsupported(f"a repetition of more than {MAX_REPEAT}")
        for _ in range(low):
            self.items(body)
        if unbounded:
            start = self.emit(SPLIT, 0, 0)
            self.items(body)
            self.emit(JMP, start)
            self.split_to(start, len(self.code), greedy)
            return
        splits = []
        for _ in range(high - low):
            splits.append(self.emit(SPLIT, 0, 0))
            self.items(body)
        for split in splits:
            self.split_to(split, len(self.code), greedy)

    def op_MAX_REPEAT(self, argument: object) -> None:
        self.repeat(argument, True)

    def op_MIN_REPEAT(self, argument: object) -> None:
        self.repeat(argument, False)


def compile_regex(pattern: str, node: ast.AST) -> Regex:
    try:
        parsed = PARSER.parse(pattern)
    except re.error as e:
        raise error_at(
            node, Code.INVALID_CONSTANT, f"the pattern {pattern!r} is not a regular expression: {e}"
        ) from None
    emitter = Emitter(node, pattern)
    if parsed.state.flags & ~int(re.UNICODE):
        raise emitter.unsupported("flags")
    emitter.items(cast(Iterable[Item], parsed))
    emitter.emit(MATCH)
    emitter.code[0] = len(emitter.code)
    return Regex(tuple(emitter.code), emitter.unicode)


def code_table(regex: Regex) -> str:
    return f"static const int32_t code[] = {{{', '.join(map(str, regex.code))}}};"


def flat(prop: str) -> str:
    return ", ".join(str(v) for pair in ranges(prop) for v in pair)


def unicode_definition() -> str:
    tables = " ".join(
        f"static const uint32_t {n}[] = {{{flat(p)}}};"
        for n, p in (("d", "isdecimal"), ("s", "isspace"), ("w", "isalnum"))
    )
    pick = "const uint32_t *r = category == 0 ? d : category == 2 ? s : w; "
    count = "int64_t n = category == 0 ? TT_LEN(d) / 2 : category == 2 ? TT_LEN(s) / 2 : TT_LEN(w) / 2; "
    head = f"static bool {UNICODE_TABLES}(int category, uint32_t c)"
    return f"{head} {{ {tables} {pick}{count}return tt_in_ranges(c, r, n); }}"
