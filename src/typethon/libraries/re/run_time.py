import ast
from dataclasses import dataclass, field

from typethon.libraries.re.prelude import ERROR, IMPORTS, matching_source, pattern_source
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import named
from typethon.syntax.names import rebound_name
from typethon.syntax.new_nodes import called, called_method
from typethon.syntax.walk import walk

LOOSE_ERROR = r"""
def ttw__re_lineno(pattern: str | None, pos: int | None) -> int | None:
    if pattern is None or pos is None:
        return None
    return pattern[:pos].count("\n") + 1


def ttw__re_colno(pattern: str | None, pos: int | None) -> int | None:
    if pattern is None or pos is None:
        return None
    return pos - pattern[:pos].rfind("\n")


def ttw__re_fault(msg: str, pattern: str | None, pos: int | None) -> str:
    if pattern is None or pos is None:
        return str(msg)
    where = f"{msg} at position {pos}"
    if "\n" not in pattern:
        return where
    before = pattern[:pos]
    line = before.count("\n") + 1
    column = pos - before.rfind("\n")
    return f"{where} (line {line}, column {column})"


class ReError(Exception):
    def __init__(self, msg: str, pattern: str | None = None, pos: int | None = None) -> None:
        super().__init__(ttw__re_fault(msg, pattern, pos))
        self.msg: str = msg
        self.pattern: str | None = pattern
        self.pos: int | None = pos
        self.lineno: int | None = ttw__re_lineno(pattern, pos)
        self.colno: int | None = ttw__re_colno(pattern, pos)
"""
EXPAND = """
    def expand(self, template: str) -> str:
        parts = ReTemplate(template)
        parts.parse([""] + [self.ttw__name_of(k) for k in range(1, len(self.ttw__spans) // 2)])
        out = [str(parts.lits[0])]
        for k in range(len(parts.refs)):
            out.append(self.ttw__texts[parts.refs[k]])
            out.append(parts.lits[k + 1])
        return "".join(out)
"""
LOOSE_PATTERN = r"""

class RePattern:
    def __init__(self, *, ttw__pid: int) -> None:
        self.ttw__pid: int = ttw__pid
        self.ttw__made: bytes = b""

    def ttw__scan(self, string: str, pos: int, endpos: int, mode: int, limit: int) -> list[int]:
        if self.ttw__pid >= 0:
            return ttw__native_rx_scan(self.ttw__pid, string, pos, endpos, mode, limit)
        return ttw__native_rx_run_made(self.ttw__made, string, pos, endpos, mode, limit)

    @property
    def pattern(self) -> str:
        if self.ttw__pid >= 0:
            return ttw__native_rx_text(self.ttw__pid, 0, 0)
        return ttw__native_rx_made_text(self.ttw__made, -1)

    @property
    def groups(self) -> int:
        if self.ttw__pid >= 0:
            return ttw__native_rx_info(self.ttw__pid, 0)
        return ttw__native_rx_made_info(self.ttw__made, 0)

    @property
    def flags(self) -> int:
        if self.ttw__pid >= 0:
            return ttw__native_rx_info(self.ttw__pid, 1)
        return ttw__native_rx_made_info(self.ttw__made, 1)

    def ttw__names(self) -> list[str]:
        out, held = [""], self.ttw__pid >= 0
        for k in range(1, self.groups + 1):
            text = ttw__native_rx_text(self.ttw__pid, 1, k) if held else ttw__native_rx_made_text(self.ttw__made, k)
            out.append(text)
        return out

    def ttw__found(self, string: str, spans: list[int], at: int) -> ReMatch:
        if self.ttw__pid >= 0:
            return ttw__re_made(self.ttw__pid, string, spans, at)
        count = self.groups + 1
        made = ttw__re_match(-1, count, string, spans, at)
        for k in range(count):
            made.ttw__texts.append(ttw__native_rx_made_text(self.ttw__made, k))
        return made

    def ttw__first(self, string: str, pos: int, endpos: int, mode: int) -> ReMatch | None:
        spans = self.ttw__scan(string, pos, endpos, mode, 1)
        if len(spans) == 0:
            return None
        return self.ttw__found(string, spans, 0)

    def match(self, string: str, pos: int = 0, endpos: int = 9223372036854775807) -> ReMatch | None:
        return self.ttw__first(string, pos, endpos, 0)

    def fullmatch(self, string: str, pos: int = 0, endpos: int = 9223372036854775807) -> ReMatch | None:
        return self.ttw__first(string, pos, endpos, 1)

    def search(self, string: str, pos: int = 0, endpos: int = 9223372036854775807) -> ReMatch | None:
        return self.ttw__first(string, pos, endpos, 2)

    def finditer(self, string: str, pos: int = 0, endpos: int = 9223372036854775807) -> Iterator[ReMatch]:
        spans = self.ttw__scan(string, pos, endpos, 3, 0)
        stride = 2 * self.groups + 3
        at = 0
        while at < len(spans):
            yield self.ttw__found(string, spans, at)
            at += stride

    def findall(self, string: str, pos: int = 0, endpos: int = 9223372036854775807) -> list[str]:
        which = self.groups
        if which > 1:
            raise ReError("findall gives a list of str, and this pattern has more than one group: use finditer")
        spans = self.ttw__scan(string, pos, endpos, 3, 0)
        found: list[str] = []
        at = 2 * which
        while at < len(spans):
            a = spans[at]
            b = spans[at + 1]
            if a < 0 or b < 0:
                found.append("")
            else:
                found.append(string[a:b])
            at += 2 * which + 3
        return found

    def split(self, string: str, maxsplit: int = 0) -> list[str]:
        spans = self.ttw__scan(string, 0, 9223372036854775807, 3, maxsplit)
        count = self.groups
        pieces: list[str] = []
        last = 0
        at = 0
        while at < len(spans):
            pieces.append(string[last:spans[at]])
            last = spans[at + 1]
            for k in range(1, count + 1):
                a = spans[at + 2 * k]
                b = spans[at + 2 * k + 1]
                if a < 0 or b < 0:
                    raise ReError("split gives a list of str, and a group of this pattern took no part in a match")
                pieces.append(string[a:b])
            at += 2 * count + 3
        pieces.append(string[last:])
        return pieces

    def subn(self, repl: Callable[[ReMatch], str], string: str, count: int = 0) -> tuple[str, int]:
        spans = self.ttw__scan(string, 0, 9223372036854775807, 3, count)
        stride = 2 * self.groups + 3
        out: list[str] = []
        last = 0
        at = 0
        made = 0
        while at < len(spans):
            out.append(string[last:spans[at]])
            out.append(repl(self.ttw__found(string, spans, at)))
            last = spans[at + 1]
            at += stride
            made += 1
        out.append(string[last:])
        return ("".join(out), made)

    def sub(self, repl: Callable[[ReMatch], str], string: str, count: int = 0) -> str:
        return self.subn(repl, string, count)[0]

    def ttw__subn_text(self, repl: str, string: str, count: int = 0) -> tuple[str, int]:
        parts = ReTemplate(repl)
        names: list[str] = []
        if "\\" in repl:
            names = self.ttw__names()
        parts.parse(names)
        spans = self.ttw__scan(string, 0, 9223372036854775807, 3, count)
        return ttw__re_filled(string, spans, 2 * self.groups + 3, parts.lits, parts.refs)

    def ttw__sub_text(self, repl: str, string: str, count: int = 0) -> str:
        return self.ttw__subn_text(repl, string, count)[0]


class ReTemplate:
    def __init__(self, text: str) -> None:
        self.text: str = text
        self.at: int = 0
        self.chars: list[str] = []
        self.held: list[str] = []
        self.lits: list[str] = []
        self.refs: list[int] = []

    def cut(self) -> bool:
        return self.at == len(self.chars) - 1 and self.chars[self.at] == "\\"

    def fault(self, msg: str, pos: int) -> ReError:
        if self.cut():
            return ReError("bad escape (end of pattern)", self.text, self.at)
        return ReError(msg, self.text, pos)

    def ahead(self, any_of: str) -> bool:
        return self.at < len(self.chars) and self.chars[self.at] in any_of

    def taken(self: inout[Self]) -> str:
        self.at += 1
        return str(self.chars[self.at - 1])

    def refer(self: inout[Self], group: int) -> None:
        self.lits.append("".join(self.held))
        self.held = []
        self.refs.append(group)

    def checked(self, names: list[str], group: int, pos: int) -> int:
        if group >= len(names):
            raise self.fault(f"invalid group reference {group}", pos)
        return group

    def name(self: inout[Self]) -> str:
        start = self.at
        while self.at < len(self.chars) and self.chars[self.at] != ">":
            self.at += 2 if self.chars[self.at] == "\\" else 1
        end = self.at
        if end > len(self.chars):
            self.at = len(self.chars) - 1
            raise self.fault("", start)
        if end < len(self.chars):
            self.at += 1
        if end == start:
            raise self.fault("missing group name", start)
        if end == len(self.chars):
            raise self.fault("missing >, unterminated name", start)
        return "".join(self.chars[start:end])

    def group(self: inout[Self], names: list[str]) -> int:
        if not self.ahead("<"):
            raise self.fault("missing <", self.at)
        self.at += 1
        start = self.at
        name = self.name()
        if name.isascii() and name.isdecimal():
            digits = name.lstrip("0")
            if len(digits) > 9:
                raise self.fault(f"invalid group reference {digits}", start)
            return self.checked(names, int("0" + digits), start)
        if not name.isidentifier():
            raise self.fault(f"bad character in group name {name!r}", start)
        if name not in names:
            if self.cut():
                raise self.fault("", start)
            raise IndexError(f"unknown group name {name!r}")
        return names.index(name)

    def numbered(self: inout[Self], names: list[str], first: str, start: int) -> None:
        group = int(first)
        if self.ahead("0123456789"):
            second = self.taken()
            if first in "1234567" and second in "01234567" and self.ahead("01234567"):
                third = self.taken()
                code = 64 * group + 8 * int(second) + int(third)
                if code > 255:
                    shown = f"\\{first}{second}{third}"
                    raise self.fault(f"octal escape value {shown} outside of range 0-0o377", start)
                self.held.append(chr(code))
                return
            group = 10 * group + int(second)
        known = self.checked(names, group, start + 1)
        self.refer(known)

    def escape(self: inout[Self], names: list[str]) -> None:
        start = self.at
        if self.cut():
            raise self.fault("", start)
        self.at += 1
        c = self.taken()
        if c == "g":
            group = self.group(names)
            self.refer(group)
        elif c == "0":
            code = 0
            while self.at < start + 4 and self.ahead("01234567"):
                digit = self.taken()
                code = 8 * code + int(digit)
            self.held.append(chr(code))
        elif c in "123456789":
            self.numbered(names, c, start)
        else:
            k = "abfnrtv\\".find(c)
            if k >= 0:
                self.held.append("\a\b\f\n\r\t\v\\"[k])
            elif c.isascii() and c.isalpha():
                raise self.fault(f"bad escape \\{c}", start)
            else:
                self.held.append("\\" + c)

    def parse(self: inout[Self], names: list[str]) -> None:
        if "\\" not in self.text:
            self.lits.append(self.text)
            return
        self.chars = [c for c in self.text]
        while self.at < len(self.chars):
            if self.chars[self.at] == "\\":
                self.escape(names)
            else:
                c = self.taken()
                self.held.append(c)
        self.lits.append("".join(self.held))


def ttw__re_subn_s(pid: int, repl: str, string: str, count: int) -> tuple[str, int]:
    return RePattern(ttw__pid=pid).ttw__subn_text(repl, string, count)
"""
COMPILED = r"""

def ttw__re_compiled(pattern: RePattern, flags: int) -> RePattern:
    if flags != 0:
        raise ValueError("cannot process flags argument with a compiled pattern")
    same = RePattern(ttw__pid=pattern.ttw__pid)
    same.ttw__made = pattern.ttw__made
    return same


def ttw__re_compiled_text(pattern: str, flags: int) -> RePattern:
    made: bytes = ttw__native_rx_compile(pattern, flags)
    problem = ttw__native_rx_problem(made)
    if problem != "":
        place = ttw__native_rx_place(made)
        if place < 0:
            raise ReError(problem)
        raise ReError(problem, pattern, place)
    found = RePattern(ttw__pid=-1)
    found.ttw__made = made
    return found


def ttw__re_iter_of(
    pattern: own[RePattern], string: str, pos: int = 0, endpos: int = 9223372036854775807
) -> Iterator[ReMatch]:
    spans = pattern.ttw__scan(string, pos, endpos, 3, 0)
    stride = 2 * pattern.groups + 3
    at = 0
    while at < len(spans):
        yield pattern.ttw__found(string, spans, at)
        at += stride
"""
COMPILE = "$re_compiled"
ITERATE = "$re_iter_of"
PASSED = ("repl", "string", "maxsplit", "count")


def plain_functions(tree: ast.Module) -> set[str]:
    defined: set[str] = set()
    rebound: set[str] = set()
    for n in walk(tree):
        if isinstance(n, ast.FunctionDef):
            defined.add(n.name)
        elif isinstance(n, ast.arg):
            rebound.add(n.arg)
        elif rebound_name(n):
            rebound.add(n.id)
    return defined - rebound


@dataclass
class RunTime:
    functions: set[str]
    compiled: bool = False
    objects: bool = False
    texts: bool = False
    methods: set[str] = field(default_factory=set)

    def replaces(self, repl: ast.expr) -> None:
        if not (isinstance(repl, ast.Lambda) or named(repl, self.functions)):
            self.texts = True

    def calls(self, node: ast.Call, method: str) -> None:
        if method in ("findall", "sub", "subn") or (method == "split" and node.args):
            self.methods.add(method)
        self.texts = self.texts or method == "expand"

    def source(self) -> str:
        if not (self.compiled or self.texts or (self.objects and self.methods)):
            return IMPORTS + ERROR + matching_source() + pattern_source()
        loose = LOOSE_ERROR + matching_source(EXPAND) + LOOSE_PATTERN
        return IMPORTS + loose + (COMPILED if self.compiled else "")

    def call(self, node: ast.Call, name: str, given: dict[str, ast.expr]) -> ast.expr:
        self.compiled = True
        flags = given.get("flags", placed(ast.Constant(0), node))
        made = called(COMPILE, [given["pattern"], flags], node)
        if name == "compile":
            return made
        parts = [given[p] for p in PASSED if p in given]
        return owned_iterator(called_method(made, name, parts, node))


def owned_iterator(node: ast.Call) -> ast.Call:
    func = node.func
    if not (isinstance(func, ast.Attribute) and func.attr == "finditer" and isinstance(func.value, ast.Call)):
        return node
    if named(func.value.func, (COMPILE,)):
        node.func, node.args = placed(ast.Name(ITERATE, ast.Load()), func), [func.value, *node.args]
    return node
