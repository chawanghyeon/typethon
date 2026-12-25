import argparse
import ast
import keyword
import os
import re
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field

from typethon.diagnostics.errors import CompileError
from typethon.libraries.argparse.collect import Collected
from typethon.libraries.argparse.run import ERRORS, HANG, OPTIONS, SCAN, TOKEN, TYPES, VALUES
from typethon.libraries.argparse.values import (
    CONV_FLOAT,
    CONV_FUNC,
    CONV_INT,
    CONV_PATH,
    CONV_STR,
    PLAIN_SPEC,
    FuncRef,
    HiddenDefault,
    TypeSpec,
    Written,
    fail,
)

KINDS: dict[type, int] = {
    argparse._StoreAction: 0,
    argparse._StoreConstAction: 1,
    argparse._StoreTrueAction: 1,
    argparse._StoreFalseAction: 1,
    argparse._CountAction: 2,
    argparse._HelpAction: 3,
    argparse._VersionAction: 4,
    argparse._AppendAction: 5,
    argparse._ExtendAction: 5,
    argparse._SubParsersAction: 6,
    argparse.BooleanOptionalAction: 7,
}
STORE, CONST, COUNT, HELP, VERSION, APPEND, SUBPARSERS, BOOLEAN = range(8)
NARGS_NAMES = {"?": -2, "*": -3, "+": -4, argparse.PARSER: -5, argparse.REMAINDER: -6, argparse.SUPPRESS: -7}
ENGINE_CONV = {CONV_STR: 0, CONV_INT: 1, CONV_FLOAT: 2, CONV_PATH: 3, CONV_FUNC: 3}
PLACEHOLDERS = {"int": "0", "float": "0.0", "str": '""', "bool": "False"}
SCALARS = (int, float, str)
ANY = -1
ONE = (("-", 0, ANY), ("A", 1, 1), ("-", 0, ANY))
LONGEST_NAME = 60
POSITIONAL_TOKENS = {
    -1: ONE,
    -2: (("-", 0, ANY), ("A", 0, 1), ("-", 0, ANY)),
    -3: (("-", 0, ANY), ("A-", 0, ANY)),
    -4: (("-", 0, ANY), ("A", 1, 1), ("A-", 0, ANY)),
    -5: (("-", 0, ANY), ("A", 1, 1), ("-AO", 0, ANY)),
    -6: (("-AO", 0, ANY),),
    -7: (("-", 0, ANY), ("-", 0, ANY)),
}
OPTIONAL_TOKENS = {
    -1: (("A", 1, 1),),
    -2: (("A", 0, 1),),
    -3: (("A", 0, ANY),),
    -4: (("A", 1, 1), ("A", 0, ANY)),
    -5: (("A", 1, 1), ("AO", 0, ANY)),
    -6: (("AO", 0, ANY),),
    -7: (),
}


@dataclass
class Segment:
    parser: int
    ann: str
    chain: str
    default: str
    value: str
    seen: int | None
    after: tuple[int, ...] = ()

    def given(self) -> str:
        return " and ".join(
            [f"run.seen[{self.seen}] > 0", *(f"run.order[{self.seen}] > run.order[{e}]" for e in self.after)]
        )


@dataclass
class Dest:
    name: str
    ann: str
    segments: list[Segment] = field(default_factory=list)
    others: list["Dest"] = field(default_factory=list)
    of_command: str | None = None

    def hide(self) -> None:
        if self.needed() and any(s.chain and s.default == "None" for s in self.segments):
            self.of_command, self.ann = self.ann, optional(self.ann)

    def needed(self) -> bool:
        return not self.ann.endswith("None") and any(s.default == "None" for s in self.segments)

    def mixed(self) -> bool:
        return any(s.ann != self.ann for s in self.segments)


@dataclass(frozen=True)
class Known:
    field: str
    ann: str
    given: bool


def optional(ann: str) -> str:
    return ann if ann.endswith("| None") else f"{ann} | None"


def given_name(ann: str) -> str:
    return "_argp_given_" + re.sub(r"\W+", "_", ann)


def maybe_none(value: object) -> bool:
    return value is None or (isinstance(value, Written) and value.maybe)


def widened(first: str, second: str) -> str | None:
    for plain in PLACEHOLDERS:
        if {first, second} == {plain, f"{plain} | None"}:
            return f"{plain} | None"
    return first if first == second else None


@dataclass
class Generated:
    known: list[dict[str, Known]]
    commands: dict[tuple[str, str], set[int]]
    source: str
    indices: dict[int, int]
    namespaces: list[str]
    dests: list[dict[str, Dest]]
    dispatch: dict[str, list[str]]
    uses_prog: bool


@contextmanager
def plain_terminal() -> Generator[None]:
    names = ("COLUMNS", "NO_COLOR", "FORCE_COLOR")
    saved = {name: os.environ.get(name) for name in names}
    os.environ["COLUMNS"] = "80"
    os.environ["NO_COLOR"] = "1"
    os.environ.pop("FORCE_COLOR", None)
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def nargs_code(a: argparse.Action) -> int:
    n = a.nargs
    if n is None:
        return -1
    return n if isinstance(n, int) else NARGS_NAMES[n]


def tokens_of(a: argparse.Action) -> tuple[tuple[str, int, int], ...]:
    n = nargs_code(a)
    if n >= 0:
        return ((("A", 1, 1),) * n) if a.option_strings else (("-", 0, ANY), *(("A", 1, 1), ("-", 0, ANY)) * n)
    return (OPTIONAL_TOKENS if a.option_strings else POSITIONAL_TOKENS)[n]


def text_list(items: Sequence[object]) -> str:
    return "[" + ", ".join(repr(i) for i in items) + "]"


def usage_for(parser: argparse.ArgumentParser, width: int) -> str:
    named = parser.prog
    parser.prog = named.replace(TOKEN, "\0" * width)
    around = len("usage: ") + len(parser.prog) + 1
    try:
        lines = parser.format_usage().split("\n")
    finally:
        parser.prog = named
    hung = [HANG + line[width:] if line.startswith(" " * around) else line for line in lines]
    return "\n".join(hung).replace("\0" * width, TOKEN)


def usages_by_width(parser: argparse.ArgumentParser) -> list[tuple[int, str]]:
    if TOKEN not in parser.prog:
        return [(LONGEST_NAME, parser.format_usage())]
    longest = usage_for(parser, LONGEST_NAME)
    if longest.count("\n") == 1:
        return [(LONGEST_NAME, longest)]
    found: list[tuple[int, str]] = []
    for width in range(1, LONGEST_NAME + 1):
        text = usage_for(parser, width)
        if found and found[-1][1] == text:
            found.pop()
        found.append((width, text))
    return found


def indent(lines: list[str], by: int = 4) -> list[str]:
    return [" " * by + line for line in lines]


class Builder:
    def __init__(self, found: Collected, taken: set[str]) -> None:
        self.found = found
        self.taken = taken
        self.parsers: list[argparse.ArgumentParser] = []
        self.index: dict[int, int] = {}
        self.root_of: list[int] = []
        self.actions: list[argparse.Action] = []
        self.action_index: dict[int, int] = {}
        self.owner: list[int] = []
        self.chains: list[str] = []
        self.wrappers: dict[tuple[str, int], str] = {}
        self.dispatch: dict[str, list[str]] = {}
        self.parents: dict[int, tuple[int, str, list[str]]] = {}
        self.known: dict[int, dict[str, Known]] = {}
        self.commands: dict[tuple[str, str], set[int]] = {}

    def site(self, obj: object) -> ast.AST:
        return self.found.sites.get(id(obj)) or next(iter(self.found.sites.values()))

    def refuse(self, obj: object, message: str, advice: str | None = None) -> CompileError:
        return fail(self.site(obj), message, advice)

    def number(self, parser: argparse.ArgumentParser, root: int, chain: str) -> None:
        index = len(self.parsers)
        self.parsers.append(parser)
        self.index[id(parser)] = index
        self.root_of.append(root)
        self.chains.append(chain)
        for a in parser._actions:
            self.action_index[id(a)] = len(self.actions)
            self.actions.append(a)
            self.owner.append(index)
        for a in parser._actions:
            if isinstance(a, argparse._SubParsersAction):
                self.numbered_children(a, root, chain)

    def numbered_children(self, a: argparse._SubParsersAction, root: int, chain: str) -> None:
        children: dict[int, argparse.ArgumentParser] = {}
        for child in a._name_parser_map.values():
            children[id(child)] = child
        at = self.action_index[id(a)]
        for child in children.values():
            names = [k for k, v in a._name_parser_map.items() if v is child]
            test = " or ".join(f"run.occ[{at}][0][0] == {n!r}" for n in names)
            link = f"run.seen[{at}] > 0 and ({test})"
            self.parents[len(self.parsers)] = (self.owner[at], a.dest, names)
            self.number(child, root, f"{chain} and {link}" if chain else link)

    def line_of(self, p: int) -> list[int]:
        line = [p]
        while line[-1] in self.parents:
            line.append(self.parents[line[-1]][0])
        return line

    def related(self, p: int, dest: Dest) -> list[Segment]:
        line = self.line_of(p)
        return [s for s in dest.segments if s.parser in line or p in self.line_of(s.parser)]

    def strict_fields(self, p: int, dests: dict[str, Dest]) -> dict[str, Known]:
        line, found = self.line_of(p), dict[str, Known]()
        for name, first in dests.items():
            for dest in [first, *first.others]:
                live = self.related(p, dest)
                if not any(s.parser in line for s in live):
                    continue
                given = all(s.ann == live[0].ann != dest.ann for s in live)
                if given or first.others:
                    found[name] = Known(dest.name, live[0].ann if given else dest.ann, given)
        return found

    def record_strict(self, root: int, dests: dict[str, Dest]) -> None:
        for p in [p for p, owner in enumerate(self.root_of) if owner == root]:
            _, command, words = self.parents.get(p, (p, "", []))
            self.known[p] = self.strict_fields(p, dests)
            for word in words:
                self.commands.setdefault((command, word), set()).add(p)

    def strict_source(self, fields: list[dict[str, Dest]]) -> list[str]:
        lines: list[str] = []
        given = {known.ann for found in self.known.values() for known in found.values() if known.given}
        held = [part for dests in fields for dest in dests.values() for part in [dest, *dest.others]]
        for ann in sorted(given | {dest.of_command for dest in held if dest.of_command is not None}):
            lines += needed_source(given_name(ann), f"borrow[{ann}]", f"{ann} | None")
        return lines

    def action_source(self, a: argparse.Action) -> str:
        kind = KINDS.get(type(a))
        if kind is None:
            raise self.refuse(a, "this argparse action is not supported")
        spec = self.found.types.get(id(a), PLAIN_SPEC)
        conv = ENGINE_CONV[spec.conv] if kind != SUBPARSERS else 0
        choices = self.choices(a, conv)
        words, targets = self.subcommands(a)
        version = self.version_text(a) if kind == VERSION else ""
        tokens = tokens_of(a)
        parts = [
            str(self.owner[self.action_index[id(a)]]),
            text_list(list(a.option_strings)),
            str(kind),
            str(nargs_code(a)),
            repr(bool(a.required)),
            repr(argparse._get_action_name(a) or ""),
            str(conv),
            repr(spec.name),
            repr(choices[0]),
            repr(choices[1]),
            text_list(choices[2]),
            text_list(choices[3]),
            "[" + ", ".join(repr(float(f)) for f in choices[4]) + "]",
            text_list([t[0] for t in tokens]),
            text_list([t[1] for t in tokens]),
            text_list([t[2] for t in tokens]),
            text_list(words),
            text_list(targets),
            repr(version),
        ]
        return "_argp_Action(" + ", ".join(parts) + ")"

    def subcommands(self, a: argparse.Action) -> tuple[list[str], list[int]]:
        if not isinstance(a, argparse._SubParsersAction):
            return [], []
        words = list(a._name_parser_map)
        return words, [self.index[id(a._name_parser_map[w])] for w in words]

    def choices(self, a: argparse.Action, conv: int) -> tuple[str, bool, list[str], list[int], list[float]]:
        if isinstance(a, argparse._SubParsersAction):
            words = list(a._name_parser_map)
            return ", ".join(map(repr, words)), True, words, [], []
        if a.choices is None:
            return "", False, [], [], []
        items = list(a.choices)
        shown = ", ".join(map(repr, items))
        if conv == 1 and all(type(x) is int for x in items):
            return shown, True, [], items, []
        if conv == 2 and all(type(x) in (int, float) for x in items):
            return shown, True, [], [], [float(x) for x in items]
        if conv == 0 and all(isinstance(x, str) for x in items):
            return shown, True, items, [], []
        raise self.refuse(a, "the `choices` are of another type than the argument's `type`")

    def version_text(self, a: argparse.Action) -> str:
        version = getattr(a, "version", None)
        if not isinstance(version, str):
            raise self.refuse(a, '`action="version"` takes `version="..."`')
        parser = self.parsers[self.owner[self.action_index[id(a)]]]
        with plain_terminal():
            formatter = parser._get_formatter()
            formatter.add_text(version)
            return formatter.format_help()

    def parser_source(self, p: int) -> str:
        parser = self.parsers[p]
        try:
            with plain_terminal():
                usages, help_text = usages_by_width(parser), parser.format_help()
                help_text = help_text.removeprefix(parser.format_usage())
        except (ValueError, TypeError, KeyError) as e:
            advice = "write that default out, or a `formatter_class` and `help` that do not show it"
            message = f"the help text of this parser cannot be formatted: {e}"
            raise self.refuse(parser, message, advice if isinstance(e, HiddenDefault) else None) from None
        at = self.action_index
        groups = list(parser._mutually_exclusive_groups)
        names = [
            " ".join(argparse._get_action_name(a) or "" for a in g._group_actions if a.help is not argparse.SUPPRESS)
            for g in groups
        ]
        positionals = [at[id(a)] for a in parser._get_positional_actions()]
        options = list(parser._option_string_actions.items())
        parts = [
            repr(parser.prog),
            text_list([width for width, _ in usages]),
            text_list([text for _, text in usages]),
            repr(help_text),
            text_list([at[id(a)] for a in parser._actions]),
            text_list(positionals),
            text_list([o for o, _ in options]),
            text_list([at[id(a)] for _, a in options]),
            "[" + ", ".join(text_list([at[id(a)] for a in g._group_actions]) for g in groups) + "]",
            "[" + ", ".join(repr(bool(g.required)) for g in groups) + "]",
            text_list(names),
            repr(bool(parser._has_negative_number_optionals)),
            repr(bool(parser.allow_abbrev)),
        ]
        return "_argp_Parser(" + ", ".join(parts) + ")"

    def literal_text(self, a: object, value: object) -> str:
        if isinstance(value, bool | int | str):
            return repr(value)
        if isinstance(value, float) and value - value == 0:
            return repr(value)
        raise self.refuse(a, "a default or constant of an argument is a number, text or truth value written out")

    def conversion(self, spec: TypeSpec, expr: str, a: argparse.Action) -> str:
        if spec.conv == CONV_INT:
            return f"int({expr})"
        if spec.conv == CONV_FLOAT:
            return f"float({expr})"
        if spec.conv == CONV_PATH:
            return f"{spec.expr}({expr})"
        if spec.conv == CONV_FUNC:
            return f"{self.wrapper(spec, a)}(run, {expr})"
        return expr

    def wrapper(self, spec: TypeSpec, a: argparse.Action) -> str:
        key = (spec.name, self.action_index[id(a)])
        return self.wrappers.setdefault(key, f"_argp_type_{spec.name}_{key[1]}")

    def placeholder(self, spec: TypeSpec) -> str:
        if spec.conv == CONV_PATH:
            return f'{spec.expr}("")'
        return PLACEHOLDERS.get(spec.ann, "None")

    def wanted(self, spec: TypeSpec) -> type | None:
        if spec.conv == CONV_PATH:
            return None
        return {"int": int, "float": float, "str": str, "bool": bool}.get(spec.ann)

    def scalar(self, a: argparse.Action, spec: TypeSpec, value: object) -> str:
        if value is None or isinstance(value, FuncRef):
            raise self.refuse(a, "this default is not a value of the argument's type")
        if isinstance(value, Written):
            return self.written(a, spec, value)
        if isinstance(value, str):
            return self.string_value(a, spec, value)
        if type(value) is not self.wanted(spec):
            raise self.refuse(a, f"a default or constant of this argument is a `{spec.ann}`, as its `type` gives")
        return self.literal_text(a, value)

    def written(self, a: argparse.Action, spec: TypeSpec, value: Written) -> str:
        if not value.text or spec.conv == CONV_STR:
            return f"({value.source})"
        if not value.maybe:
            return self.conversion(spec, f"({value.source})", a)
        name = f"d{self.action_index[id(a)]}"
        return f"(None if ({name} := {value.source}) is None else {self.conversion(spec, name, a)})"

    def string_value(self, a: argparse.Action, spec: TypeSpec, value: str) -> str:
        try:
            if spec.conv == CONV_INT:
                return repr(int(value))
            if spec.conv == CONV_FLOAT:
                return self.literal_text(a, float(value))
        except ValueError:
            raise self.refuse(a, f"the default {value!r} is not a valid `{spec.name}` value") from None
        return self.conversion(spec, repr(value), a)

    def optional(self, ann: str, none: bool) -> str:
        return optional(ann) if none else ann

    def listed(self, a: argparse.Action, spec: TypeSpec, value: object) -> str:
        if isinstance(value, Written) and not value.text and not value.maybe:
            return f"({value.source})"
        if value in ([], ()):
            return "[]"
        wanted = self.wanted(spec)
        if not isinstance(value, list | tuple) or wanted is None or any(type(v) is not wanted for v in value):
            raise self.refuse(a, f"the default of this argument is a list of `{spec.ann}` written out")
        return "[" + ", ".join(self.literal_text(a, v) for v in value) + "]"

    def shape(self, a: argparse.Action) -> tuple[int, int]:
        return nargs_code(a), self.action_index[id(a)]

    def store(self, a: argparse.Action, spec: TypeSpec) -> tuple[str, str, str]:
        n, idx = self.shape(a)
        last = f"run.occ[{idx}][-1]"
        default = a.default
        if n == -1:
            ann = spec.ann
            init = self.placeholder(spec) if a.required else "None"
            if default is not None:
                init = self.scalar(a, spec, default)
            if maybe_none(default) and not a.required:
                ann = optional(ann)
            return ann, init, self.conversion(spec, f"{last}[0]", a)
        if n == -2:
            return self.single_optional(a, spec, last)
        if n < -4:
            raise self.refuse(a, "this `nargs` is not supported for a stored argument")
        return self.several(a, spec, last)

    def single_optional(self, a: argparse.Action, spec: TypeSpec, last: str) -> tuple[str, str, str]:
        alt = a.default if not a.option_strings else a.const
        alt_text = "None" if alt is None else self.scalar(a, spec, alt)
        default = "None" if a.default is None else self.scalar(a, spec, a.default)
        if default == "None" and a.required:
            default = self.placeholder(spec)
        absent = default == "None" or (maybe_none(a.default) and not a.required)
        ann = self.optional(spec.ann, maybe_none(alt) or absent)
        value = f"{self.conversion(spec, f'{last}[0]', a)} if len({last}) > 0 else {alt_text}"
        return ann, default, value

    def several(self, a: argparse.Action, spec: TypeSpec, last: str) -> tuple[str, str, str]:
        each = self.conversion(spec, "x", a)
        value = f"[{each} for x in {last}]"
        default = a.default
        if default is None:
            keep = bool(a.option_strings) and not a.required
            return self.optional(f"list[{spec.ann}]", keep), "None" if keep else "[]", value
        listed = self.listed(a, spec, default)
        if not a.option_strings and nargs_code(a) == -3:
            value = f"{value} if len({last}) > 0 else {listed}"
        return f"list[{spec.ann}]", listed, value

    def append(self, a: argparse.Action, spec: TypeSpec) -> tuple[str, str, str]:
        n, idx = self.shape(a)
        if n == -2 or n < -4:
            raise self.refuse(a, "`append` takes one value, or a fixed number, `*` or `+` of them")
        inner = self.conversion(spec, "x[0]" if n == -1 else "y", a)
        if n == -1:
            ann, value = f"list[{spec.ann}]", f"[{inner} for x in run.occ[{idx}]]"
        else:
            ann, value = f"list[list[{spec.ann}]]", f"[[{inner} for y in x] for x in run.occ[{idx}]]"
        if n != -1 and a.default is not None:
            raise self.refuse(a, "a default list of an `append` argument with several values is not supported")
        return self.added(a, spec, ann, value)

    def added(self, a: argparse.Action, spec: TypeSpec, ann: str, value: str) -> tuple[str, str, str]:
        if a.default is None:
            return self.optional(ann, not a.required), "None" if not a.required else "[]", value
        listed = self.listed(a, spec, a.default)
        return ann, listed, f"{listed} + {value}" if a.default else value

    def extend(self, a: argparse.Action, spec: TypeSpec) -> tuple[str, str, str]:
        n, idx = self.shape(a)
        if n in (-1, -2) or n < -4:
            raise self.refuse(a, "`extend` takes a fixed number, `*` or `+` of values")
        value = f"[{self.conversion(spec, 'y', a)} for x in run.occ[{idx}] for y in x]"
        return self.added(a, spec, f"list[{spec.ann}]", value)

    def constant(self, a: argparse.Action) -> tuple[str, str, str]:
        const = a.const
        if const is None or isinstance(const, FuncRef):
            raise self.refuse(a, "`store_const` takes a number, text or truth value as `const`")
        name = type(const).__name__
        value = self.literal_text(a, const)
        if a.default is None:
            return f"{name} | None", "None", value
        if isinstance(a.default, Written) and not a.default.text and not a.default.maybe:
            return name, f"({a.default.source})", value
        if type(a.default) is not type(const):
            raise self.refuse(a, f"the default of this argument is a `{name}`, as its `const` is")
        return name, self.literal_text(a, a.default), value

    def counted(self, a: argparse.Action) -> tuple[str, str, str]:
        idx = self.action_index[id(a)]
        if a.default is None:
            return self.optional("int", not a.required), "None" if not a.required else "0", f"run.seen[{idx}]"
        if type(a.default) is not int:
            raise self.refuse(a, "the default of a `count` argument is an `int`")
        return "int", repr(a.default), f"{a.default!r} + run.seen[{idx}]"

    def boolean(self, a: argparse.Action) -> tuple[str, str, str]:
        idx = self.action_index[id(a)]
        value = f'not run.last[{idx}].startswith("--no-")'
        if a.default is None:
            return self.optional("bool", not a.required), "None" if not a.required else "False", value
        if type(a.default) is not bool:
            raise self.refuse(a, "the default of this argument is `True` or `False`")
        return "bool", repr(a.default), value

    def subcommand(self, a: argparse.Action) -> tuple[str, str, str]:
        idx = self.action_index[id(a)]
        required = bool(a.required)
        return ("str" if required else "str | None"), ('""' if required else "None"), f"run.occ[{idx}][0][0]"

    def parts_of(self, a: argparse.Action) -> tuple[str, str, str]:
        kind = KINDS[type(a)]
        spec = self.found.types.get(id(a), PLAIN_SPEC)
        if a.default is argparse.SUPPRESS or isinstance(a.default, FuncRef):
            raise self.refuse(a, "a default of `argparse.SUPPRESS` or a function is not supported for this argument")
        if kind == STORE:
            return self.store(a, spec)
        if kind == APPEND:
            return self.extend(a, spec) if isinstance(a, argparse._ExtendAction) else self.append(a, spec)
        if kind == CONST:
            return self.constant(a)
        if kind == COUNT:
            return self.counted(a)
        if kind == BOOLEAN:
            return self.boolean(a)
        return self.subcommand(a)

    def identifier(self, a: object, name: str) -> str:
        if not name.isidentifier() or name.startswith("_argp") or keyword.iskeyword(name):
            raise self.refuse(a, f"the destination `{name}` of an argument is not a name a program can read")
        return name

    def add(self, dests: dict[str, Dest], name: str, segment: Segment, at: object) -> None:
        first = dests.setdefault(name, Dest(self.identifier(at, name), segment.ann))
        fits = [(dest, widened(dest.ann, segment.ann)) for dest in [first, *first.others]]
        found, wide = next(((dest, ann) for dest, ann in fits if ann is not None), (None, segment.ann))
        if any(self.related(segment.parser, dest) for dest, _ in fits if dest is not found):
            raise self.refuse(
                at,
                f"`{name}` holds `{first.ann}` and `{segment.ann}` for one command",
                f'store one of them under another name: an option with `dest="..."`, and a positional argument written '
                f'with the other name and `metavar="{name}"`',
            )
        if found is None:
            found = Dest(f"_argp_{name}_{len(fits)}", segment.ann)
            first.others.append(found)
        found.ann = wide
        found.segments.append(segment)

    def shared(self, a: argparse.Action, dests: dict[str, Dest]) -> list[Segment]:
        owner = self.owner[self.action_index[id(a)]]
        earlier = [s for s in dests[a.dest].segments if s.parser == owner] if a.dest in dests else []
        kinds = {KINDS[type(self.actions[s.seen])] for s in earlier if s.seen is not None}
        if earlier and not {KINDS[type(a)], *kinds} <= {STORE, CONST, BOOLEAN}:
            raise self.refuse(a, f"two arguments of one parser add to `{a.dest}`")
        return earlier

    def segment_of(self, p: int, a: argparse.Action, dests: dict[str, Dest]) -> Segment:
        idx, earlier, default = self.action_index[id(a)], self.shared(a, dests), a.default
        first = [self.actions[s.seen] for s in earlier if s.seen is not None]
        try:
            a.default = first[0].default if first else default
            ann, start, value = self.parts_of(a)
        finally:
            a.default = default
        return Segment(p, ann, self.chains[p], start, value, idx, tuple(self.action_index[id(e)] for e in first))

    def chosen_by(self, parser: argparse.ArgumentParser) -> set[str]:
        root = self.root_of[self.index[id(parser)]]
        tree = [p for p, r in zip(self.parsers, self.root_of, strict=True) if r == root]
        return {key for p in tree for key, value in p._defaults.items() if isinstance(value, FuncRef)}

    def defaults_of(self, p: int, dests: dict[str, Dest]) -> None:
        parser = self.parsers[p]
        names = {a.dest for a in parser._actions}
        for key, value in parser._defaults.items():
            if key in names:
                continue
            if isinstance(value, FuncRef):
                functions = self.dispatch.setdefault(key, [])
                if value.name not in functions:
                    functions.append(value.name)
                text, ann = str(functions.index(value.name) + 1), "int"
                default = "0" if self.chains[p] else text
            elif value is None and key in self.chosen_by(parser):
                ann, text, default = "int", "0", "0"
            elif isinstance(value, bool | int | float | str):
                text = default = self.literal_text(parser, value)
                ann = type(value).__name__
            else:
                raise self.refuse(parser, f"`set_defaults({key}=...)` takes a number, text, truth value or function")
            self.add(dests, key, Segment(p, ann, self.chains[p], default, text, None), parser)

    def root_fields(self, root: int) -> dict[str, Dest]:
        dests: dict[str, Dest] = {}
        for p, parser in enumerate(self.parsers):
            if self.root_of[p] != root:
                continue
            for a in parser._actions:
                if KINDS.get(type(a)) in (HELP, VERSION) or a.dest == argparse.SUPPRESS:
                    continue
                self.add(dests, a.dest, self.segment_of(p, a, dests), a)
            self.defaults_of(p, dests)
        for dest in dests.values():
            for part in [dest, *dest.others]:
                part.hide()
        self.record_strict(root, dests)
        return dests

    def segment_lines(self, n: int, segment: Segment, first: bool) -> list[str]:
        inner: list[str] = []
        if segment.seen is None:
            if not (first and not segment.chain):
                inner.append(f"v{n} = {segment.value}")
        else:
            if not segment.after and not (first and not segment.chain):
                inner.append(f"v{n} = {segment.default}")
            inner += [f"if {segment.given()}:", f"    v{n} = {segment.value}"]
        if segment.chain:
            return [f"if {segment.chain}:", *indent(inner)]
        return inner

    def build_source(self, root: int, namespace: str, dests: dict[str, Dest]) -> list[str]:
        held = [part for dest in dests.values() for part in [dest, *dest.others]]
        lines = ["@dataclass", f"class {namespace}:"]
        lines += [f"    {d.name}: {d.ann}" for d in held] or ["    pass"]
        lines += ["", "", f"def _argp_build_{root}(run: _argp_Run) -> {namespace}:"]
        for n, dest in enumerate(held):
            ann = optional(dest.ann) if dest.needed() else dest.ann
            lines.append(f"    v{n}: {ann} = {'None' if dest.mixed() else dest.segments[0].default}")
        for n, dest in enumerate(held):
            for k, segment in enumerate(dest.segments):
                lines += indent(self.segment_lines(n, segment, k == 0 and not dest.mixed()))
        names = ", ".join(f"_argp_needed_{root}_{n}(v{n})" if d.needed() else f"v{n}" for n, d in enumerate(held))
        lines += [f"    return {namespace}({names})", ""]
        for n, dest in enumerate(held):
            lines += (
                needed_source(f"_argp_needed_{root}_{n}", dest.ann, f"own[{dest.ann} | None]") if dest.needed() else []
            )
        return lines

    def fail_source(self) -> list[str]:
        written: dict[str, list[int]] = {}
        for p, parser in enumerate(self.parsers):
            name = self.found.own.error_of(parser)
            if name is not None:
                written.setdefault(name, []).append(p)
        lines = ["", "def _argp_fail(parser: int, message: str) -> NoReturn:"]
        for name, numbers in written.items():
            lines += [f"    if {' or '.join(f'parser == {p}' for p in numbers)}:", f"        {name}(parser, message)"]
        return [*lines, "    _argp_usual_error(parser, message)", ""]

    def wrapper_source(self) -> list[str]:
        lines: list[str] = []
        for (name, idx), function in self.wrappers.items():
            a = self.actions[idx]
            spec = self.found.types[id(a)]
            p = self.owner[idx]
            lines += [
                "",
                f"def {function}(run: _argp_Run, text: str) -> {spec.ann}:",
                "    try:",
                f"        return {spec.expr}(text)",
                "    except _argp_ArgumentTypeError as e:",
                f"        _argp_arg_error({p}, {idx}, str(e))",
                "    except (TypeError, ValueError):",
                f'        _argp_arg_error({p}, {idx}, "invalid {name} value: " + repr(text))',
                "",
            ]
        return lines

    def build(self) -> Generated:
        for root, parser in enumerate(self.found.roots):
            self.number(parser, root, "")
        tables = ["_argp_actions: list[_argp_Action] = ["]
        tables += [f"    {self.action_source(a)}," for a in self.actions] + ["]", ""]
        tables += ["_argp_parsers: list[_argp_Parser] = ["]
        tables += [f"    {self.parser_source(p)}," for p in range(len(self.parsers))] + ["]", ""]
        glue: list[str] = []
        namespaces: list[str] = []
        fields: list[dict[str, Dest]] = []
        for root in range(len(self.found.roots)):
            namespace = self.name_for("Namespace")
            fields.append(self.root_fields(root))
            glue += self.build_source(root, namespace, fields[-1])
            first = self.index[id(self.found.roots[root])]
            glue += self.parse_source(root, namespace, first, len(self.actions))
            namespaces.append(namespace)
        uses_prog = TOKEN in "\n".join(tables)
        program = ["def _argp_program() -> str:"]
        program += ["    return os.path.basename(sys.argv[0])" if uses_prog else '    return ""', ""]
        library = ERRORS + OPTIONS + VALUES + SCAN
        later = "\n".join(program + self.fail_source() + self.wrapper_source() + self.strict_source(fields) + glue)
        source = TYPES + "\n".join(tables) + library + "\n" + later
        known = [self.known[p] for p in range(len(self.parsers))]
        return Generated(known, self.commands, source, self.index, namespaces, fields, self.dispatch, uses_prog)

    def name_for(self, base: str) -> str:
        name = base
        while name in self.taken:
            name += "_"
        self.taken.add(name)
        return name

    def parse_source(self, root: int, namespace: str, first: int, count: int) -> list[str]:
        return [
            "",
            f"def _argp_parse_{root}(argv: list[str] | None) -> {namespace}:",
            f"    run = _argp_Run({count}, _argp_program())",
            f"    _argp_parse_args(run, {first}, _argp_argv(argv))",
            f"    return _argp_build_{root}(run)",
            "",
            "",
            f"def _argp_parse_known_{root}(argv: list[str] | None) -> tuple[{namespace}, list[str]]:",
            f"    run = _argp_Run({count}, _argp_program())",
            f"    extras = _argp_parse_known(run, {first}, _argp_argv(argv))",
            f"    return _argp_build_{root}(run), extras",
            "",
        ]


def needed_source(name: str, ann: str, given: str) -> list[str]:
    return [
        "",
        f"def {name}(value: {given}) -> {ann}:",
        "    if value is None:",
        '        raise RuntimeError("an argument that this command requires is missing")',
        "    return value",
        "",
    ]


def generate(found: Collected, taken: set[str]) -> Generated:
    return Builder(found, taken).build()
