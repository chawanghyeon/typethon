import argparse
import ast
import keyword
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from typethon.diagnostics.errors import CompileError
from typethon.libraries.argparse.collect import Collected
from typethon.libraries.argparse.layout import EXPANDING, LAYOUT, UNLAID
from typethon.libraries.argparse.run import ERRORS, MADE, OPTIONS, SCAN, TOKEN, TYPES, VALUES
from typethon.libraries.argparse.texts import Part, Texts
from typethon.libraries.argparse.values import (
    CONV_FLOAT,
    CONV_FUNC,
    CONV_INT,
    CONV_PATH,
    CONV_STR,
    PLAIN_SPEC,
    FuncRef,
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
MISSING = 'RuntimeError("an argument that this command requires is missing")'
LIST_OF = re.compile(r"(?:list\[(\w+)\]|tuple\[(\w+), \.\.\.\])")
ONE = (("-", 0, ANY), ("A", 1, 1), ("-", 0, ANY))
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
    starts: bool = True
    absent: bool = False
    filled: bool = False

    def late(self) -> bool:
        return self.seen is not None and "_argp_" in self.default

    def unused(self) -> str:
        test = f"run.seen[{self.seen}] == 0"
        return f"({test} or len(run.occ[{self.seen}][-1]) == 0)" if self.filled else test

    def given(self) -> str:
        later = [f"run.order[{self.seen}] > run.order[{e}]" for e in self.after]
        filled = [f"len(run.occ[{self.seen}][-1]) > 0"] if self.filled else []
        return " and ".join([f"run.seen[{self.seen}] > 0", *later, *filled])


@dataclass
class Dest:
    name: str
    ann: str
    segments: list[Segment] = field(default_factory=list)
    others: list["Dest"] = field(default_factory=list)
    of_command: str | None = None
    plain: str = ""

    def absent(self) -> bool:
        return any(s.absent for s in self.segments) and not self.always_given()

    def always_given(self) -> bool:
        return any(s.starts and not s.chain for s in self.segments)

    def hide(self) -> None:
        if self.absent():
            self.plain, self.ann = self.ann, optional(self.ann)
        elif self.needed() and any(s.chain and s.default == "None" for s in self.segments):
            self.of_command, self.ann = self.ann, optional(self.ann)

    def late(self) -> bool:
        return any(s.late() for s in self.segments)

    def needed(self) -> bool:
        return not self.ann.endswith("None") and (self.late() or any(s.default == "None" for s in self.segments))

    def unset(self, segment: Segment) -> str:
        below = [s for s in self.segments if s.parser != segment.parser and s.chain.startswith(segment.chain or "run")]
        unseen = [s for s in self.segments if s.parser == segment.parser or (s in below and not s.starts)]
        chains = [f"not ({s.chain})" for s in below if s.starts]
        return " and ".join([*(s.unused() for s in unseen), *dict.fromkeys(chains)])

    def left(self) -> bool:
        return self.late() and not self.ann.endswith("None") and all(s.chain for s in self.segments)

    def starts_set(self) -> bool:
        return not self.mixed() and not self.late()

    def mixed(self) -> bool:
        return any(s.ann != self.ann for s in self.segments)


@dataclass(frozen=True)
class Known:
    field: str
    ann: str
    given: bool
    absent: bool = False


def optional(ann: str) -> str:
    return ann if ann.endswith("| None") else f"{ann} | None"


def given_name(ann: str) -> str:
    return "_argp_given_" + re.sub(r"\W", lambda m: f"_{ord(m.group())}_", ann)


def present_name(ann: str, name: str) -> str:
    return f"{given_name(ann)}_as_{name}"


def maybe_none(value: object) -> bool:
    return value is None or (isinstance(value, Written) and value.maybe)


def widened(first: str, second: str) -> str | None:
    if first == second:
        return first
    return optional(first) if optional(first) == optional(second) else None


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


def part_list(parts: list[Part]) -> str:
    return "[" + ", ".join(part.source() for part in parts) + "]"


def indent(lines: list[str], by: int = 4) -> list[str]:
    return [" " * by + line for line in lines]


def picked_field(dest: Dest) -> str:
    return f"$argp_of_{dest.name}"


def picked_value(dest: Dest) -> str:
    tests = [(" or ".join(s.chain or "True" for s in part.segments), n) for n, part in enumerate(dest.others, 1)]
    return "".join(f"{n} if {test} else " for test, n in tests) + "0"


def field_shown(dest: Dest) -> str:
    texts = [f"repr(self.{part.name}) if self.{picked_field(dest)} == {n}" for n, part in enumerate(dest.others, 1)]
    return f"{dest.name}={{{' else '.join([*texts, f'repr(self.{dest.name})'])}}}"


def namespace_lines(name: str, dests: list[Dest], fields: list[tuple[str, str]]) -> list[str]:
    params = ", ".join(f"v{n}: own[{ann}]" for n, (_, ann) in enumerate(fields))
    shown = ", ".join(map(field_shown, dests))
    same = " and ".join([f"isinstance(other, {name})", *(f"self.{field} == other.{field}" for field, _ in fields)])
    return [
        f"class {name}:",
        *([f"    def __init__(self, {params}) -> None:"] if fields else []),
        *(f"        self.{field}: {ann} = v{n}" for n, (field, ann) in enumerate(fields)),
        "    def __repr__(self) -> str:",
        f'        return f"Namespace({shown})"',
        "    def __eq__(self, other: object) -> bool:",
        f"        return {same}",
    ]


class Builder:
    def __init__(self, found: Collected, taken: set[str], runs: bool) -> None:
        self.found = found
        self.taken = taken
        self.runs = runs
        self.parsers: list[argparse.ArgumentParser] = []
        self.index: dict[int, int] = {}
        self.root_of: list[int] = []
        self.actions: list[argparse.Action] = []
        self.action_index: dict[int, int] = {}
        self.owner: list[int] = []
        self.chains: list[str] = []
        self.wrappers: dict[tuple[str, int], str] = {}
        self.made: dict[int, str] = {}
        self.early: dict[tuple[int, int], str] = {}
        self.picked: dict[int, tuple[str, list[str]]] = {}
        self.dispatch: dict[str, list[str]] = {}
        self.parents: dict[int, tuple[int, str, list[str]]] = {}
        self.known: dict[int, dict[str, Known]] = {}
        self.commands: dict[tuple[str, str], set[int]] = {}
        self.texts = Texts(found.written)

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
                absent = dest.absent() and any(s.absent for s in live)
                given = not absent and all(s.ann == live[0].ann != dest.ann for s in live)
                if given or absent or first.others:
                    ann = dest.plain if absent else live[0].ann if given else dest.ann
                    found[name] = Known(dest.name, ann, given, absent)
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
            lines += needed_source(given_name(ann), f"borrow[{ann}]", f"{ann} | None", MISSING)
        named = [(name, part) for dests in fields for name, dest in dests.items() for part in [dest, *dest.others]]
        for ann, name in sorted({(part.plain, name) for name, part in named if part.absent()}):
            raised = f"AttributeError(\"'Namespace' object has no attribute '{name}'\")"
            lines += needed_source(present_name(ann, name), f"borrow[{ann}]", f"{ann} | None", raised)
        return lines

    def action_source(self, a: argparse.Action) -> str:
        kind = KINDS.get(type(a))
        if kind is None:
            raise self.refuse(a, "this argparse action is not supported")
        spec = self.found.types.get(id(a), PLAIN_SPEC)
        conv = ENGINE_CONV[spec.conv] if kind != SUBPARSERS else 0
        choices = self.choices(a, conv)
        words, targets = self.subcommands(a)
        version = self.version_parts(a) if kind == VERSION else []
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
            part_list(version),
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

    def version_parts(self, a: argparse.Action) -> list[Part]:
        version = getattr(a, "version", None)
        if not isinstance(version, str):
            raise self.refuse(a, '`action="version"` takes `version="..."`')
        return self.recorded(self.parsers[self.owner[self.action_index[id(a)]]], version)

    def recorded(self, parser: argparse.ArgumentParser, version: str | None) -> list[Part]:
        try:
            return self.texts.recorded(parser, version)
        except (ValueError, TypeError, KeyError, AttributeError, AssertionError) as e:
            why = str(e) or "argparse cannot wrap its usage, because of the text of a `metavar`"
            raise self.refuse(parser, f"the help text of this parser cannot be formatted: {why}") from None

    def parser_source(self, p: int) -> str:
        parser = self.parsers[p]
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
            str(int(parser.usage is not argparse.SUPPRESS)),
            part_list(self.recorded(parser, None)),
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
            return f"{self.wrapper(spec, a)}({expr})"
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
        if isinstance(value, list | tuple):
            return self.whole_list(a, spec, value)
        if type(value) is not self.wanted(spec):
            raise self.not_of_type(a, spec)
        return self.literal_text(a, value)

    def not_of_type(self, a: argparse.Action, spec: TypeSpec) -> CompileError:
        return self.refuse(a, f"a default or constant of this argument is a `{spec.ann}`, as its `type` gives")

    def whole_list(self, a: argparse.Action, spec: TypeSpec, value: Sequence[object]) -> str:
        found = LIST_OF.fullmatch(spec.ann)
        if found is None or isinstance(value, tuple) != (found[1] is None):
            raise self.not_of_type(a, spec)
        if any(type(v).__name__ != (found[1] or found[2]) for v in value):
            raise self.not_of_type(a, spec)
        items = ", ".join(self.literal_text(a, v) for v in value)
        return f"[{items}]" if found[1] else f"({items},)" if value else "()"

    def written(self, a: argparse.Action, spec: TypeSpec, value: Written) -> str:
        if not value.text or spec.conv == CONV_STR:
            return f"({value.source})"
        name, idx = f"d{value.number}", self.action_index[id(a)]
        self.early[(self.root_of[self.owner[idx]], value.number)] = value.source
        checked = spec.conv in (CONV_INT, CONV_FLOAT)
        text = f"_argp_checked(run, {self.owner[idx]}, {idx}, {name})" if checked else name
        made = self.conversion(spec, text, a)
        return f"(None if {name} is None else {made})" if value.maybe else made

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

    def first(self, a: argparse.Action, spec: TypeSpec, last: str) -> str:
        if spec.conv != CONV_FUNC:
            return self.conversion(spec, f"{last}[0]", a)
        self.made[self.action_index[id(a)]] = spec.ann
        return f"run.made_{self.action_index[id(a)]}.pop()"

    def every(self, a: argparse.Action, spec: TypeSpec, ann: str, plain: str) -> str:
        if spec.conv != CONV_FUNC:
            return plain
        self.made[self.action_index[id(a)]] = ann
        return f"_argp_made_{self.action_index[id(a)]}(run)"

    def fits_literal(self, a: argparse.Action, values: list[object]) -> bool:
        parser = self.owner[self.action_index[id(a)]]
        line = self.beside(parser)
        alone = sum(b.dest == a.dest for p in line for b in p._actions) == 1
        changed = any(a.dest in p._defaults for p in line)
        started = a.default in values if a.default is not None else not (a.required and self.chains[parser])
        asked = any(set(values) <= held for held in self.found.asked.get((self.root_of[parser], a.dest), []))
        return asked and alone and not changed and started

    def chosen(self, a: argparse.Action, spec: TypeSpec) -> tuple[str, str, str] | None:
        n, idx = self.shape(a)
        values = list(dict.fromkeys(a.choices or ()))
        texts = all(isinstance(value, str) for value in values)
        if n != -1 or spec.conv != CONV_STR or not values or not texts or not self.fits_literal(a, values):
            return None
        ann, absent = f"Literal{text_list(values)}", a.default is None and not a.required
        self.picked[idx] = ann, [str(value) for value in values]
        start = "None" if absent else repr(values[0] if a.default is None else a.default)
        return self.optional(ann, absent), start, f"_argp_choice_{idx}(run.occ[{idx}][-1][0])"

    def choice_source(self) -> list[str]:
        lines: list[str] = []
        for idx, (ann, values) in self.picked.items():
            lines += ["", f"def _argp_choice_{idx}(text: str) -> {ann}:"]
            for value in values[:-1]:
                lines += [f"    if text == {value!r}:", f"        return {value!r}"]
            lines += [f"    return {values[-1]!r}", ""]
        return lines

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
            return ann, init, self.first(a, spec, last)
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
        value = f"{self.first(a, spec, last)} if len({last}) > 0 else {alt_text}"
        return ann, default, value

    def several(self, a: argparse.Action, spec: TypeSpec, last: str) -> tuple[str, str, str]:
        value = self.every(a, spec, spec.ann, f"[{self.conversion(spec, 'x', a)} for x in {last}]")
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
        return self.added(a, spec, ann, self.every(a, spec, ann[len("list[") : -1], value))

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
        return self.added(a, spec, f"list[{spec.ann}]", self.every(a, spec, spec.ann, value))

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
        if isinstance(a.default, FuncRef):
            raise self.refuse(a, "a function is not supported as the default of an argument")
        if kind == STORE:
            return self.chosen(a, spec) or self.store(a, spec)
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
            found = Dest(f"$argp_{name}_{len(fits)}", segment.ann)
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
        started = [e.default for e in first if e.default is not argparse.SUPPRESS]
        after = tuple(self.action_index[id(e)] for e in first)
        if default is argparse.SUPPRESS and not started:
            ann, _, value = self.unstarted_parts(a)
            filled = not a.option_strings and a.nargs in ("?", "*")
            return Segment(p, ann, self.chains[p], "", value, idx, after, False, True, filled)
        try:
            a.default = started[0] if started else default
            ann, start, value = self.parts_of(a)
        finally:
            a.default = default
        if earlier and not started:
            earlier[0].default, earlier[0].starts = start, True
            for segment in earlier:
                segment.absent = False
        return Segment(p, ann, self.chains[p], start, value, idx, after, not earlier)

    def unstarted_parts(self, a: argparse.Action) -> tuple[str, str, str]:
        kept = a.default, a.required, a.nargs
        a.default, a.required = None, True
        a.nargs = None if a.nargs == "?" and not a.option_strings else a.nargs
        try:
            ann, start, value = self.parts_of(a)
        finally:
            a.default, a.required, a.nargs = kept
        return ann.removesuffix(" | None") if KINDS[type(a)] == CONST else ann, start, value

    def beside(self, parser: int) -> list[argparse.ArgumentParser]:
        return [p for p, root in zip(self.parsers, self.root_of, strict=True) if root == self.root_of[parser]]

    def chosen_by(self, parser: argparse.ArgumentParser) -> set[str]:
        tree = self.beside(self.index[id(parser)])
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
                self.check_absent(part)
                part.hide()
        self.record_strict(root, dests)
        return dests

    def check_absent(self, dest: Dest) -> None:
        if not dest.absent() or not dest.ann.endswith("None"):
            return
        seen = next(s.seen for s in dest.segments if s.absent and s.seen is not None)
        name = self.actions[seen].dest
        raise self.refuse(
            self.actions[seen],
            f"`{name}` may hold None, so the program could not tell whether it was given",
            f"take `argparse.SUPPRESS` out and test `args.{name}` for None, or give every option of this name a value",
        )

    def segment_lines(self, n: int, dest: Dest, segment: Segment) -> list[str]:
        inner: list[str] = []
        begun = segment is dest.segments[0] and not segment.chain and dest.starts_set()
        if segment.late() and segment.starts:
            inner += [f"if {dest.unset(segment)}:", f"    v{n} = {segment.default}"]
        elif segment.starts and not begun:
            inner.append(f"v{n} = {segment.value if segment.seen is None else segment.default}")
        if segment.seen is not None:
            inner += [f"if {segment.given()}:", f"    v{n} = {segment.value}"]
        return [f"if {segment.chain}:", *indent(inner)] if segment.chain else inner

    def build_source(self, root: int, namespace: str, dests: dict[str, Dest]) -> list[str]:
        held = [part for dest in dests.values() for part in [dest, *dest.others]]
        picked = [dest for dest in dests.values() if dest.others]
        fields = [*((d.name, d.ann) for d in held), *((picked_field(d), "int") for d in picked)]
        lines = namespace_lines(namespace, list(dests.values()), fields)
        lines += ["", "", f"def _argp_build_{root}(run: inout[_argp_Run]) -> {namespace}:"]
        lines += [f"    d{number} = {source}" for (at, number), source in self.early.items() if at == root]
        for n, dest in enumerate(held):
            ann = optional(dest.ann) if dest.needed() else dest.ann
            lines.append(f"    v{n}: {ann} = {dest.segments[0].default if dest.starts_set() else 'None'}")
        for n, dest in enumerate(held):
            for segment in dest.segments:
                lines += indent(self.segment_lines(n, dest, segment))
            if dest.left():
                lines += [f"    if v{n} is None:", f"        v{n} = {dest.segments[0].default}"]
        given = [f"_argp_needed_{root}_{n}(v{n})" if d.needed() else f"v{n}" for n, d in enumerate(held)]
        lines += [f"    return {namespace}({', '.join([*given, *map(picked_value, picked)])})", ""]
        for n, dest in enumerate(held):
            if dest.needed():
                lines += needed_source(f"_argp_needed_{root}_{n}", dest.ann, f"own[{dest.ann} | None]", MISSING)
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

    def typed_source(self) -> list[str]:
        lines = ["", "def _argp_typed(run: inout[_argp_Run], action: int, given: list[str]) -> None:"]
        taking: list[str] = []
        for i, ann in self.made.items():
            a = self.actions[i]
            spec = self.found.types[id(a)]
            made = self.conversion(spec, "text", a)
            added = f"for text in given:\n            run.made_{i}.append({made})"
            lines += [
                f"    if action == {i}:",
                *([] if isinstance(a, argparse._AppendAction) else [f"        run.made_{i}.clear()"]),
                f"        {added if ann == spec.ann else f'run.made_{i}.append([{made} for text in given])'}",
            ]
            taking += [
                "",
                f"def _argp_made_{i}(run: inout[_argp_Run]) -> list[{ann}]:",
                f"    made, run.made_{i} = run.made_{i}, []",
                "    return made",
                "",
            ]
        return [*lines, "    pass", "", *taking]

    def wrapper_source(self) -> list[str]:
        lines: list[str] = []
        for (name, idx), function in self.wrappers.items():
            a = self.actions[idx]
            spec = self.found.types[id(a)]
            p = self.owner[idx]
            lines += [
                "",
                f"def {function}(text: str) -> {spec.ann}:",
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
            namespace = self.name_for("Namespace_")
            fields.append(self.root_fields(root))
            glue += self.build_source(root, namespace, fields[-1])
            first = self.index[id(self.found.roots[root])]
            glue += self.parse_source(root, namespace, first, len(self.actions))
            namespaces.append(namespace)
        table = "\n".join(tables)
        texts = self.texts.source(table, {given.number for given in self.progs()})
        uses_prog = TOKEN in table + texts
        program = [*self.program_source(uses_prog), *note_source(self.found.notes), texts]
        library = EXPANDING + (LAYOUT if self.runs else UNLAID) + ERRORS + OPTIONS + VALUES + SCAN
        converted = self.typed_source() + self.wrapper_source() + self.choice_source()
        later = "\n".join(program + self.fail_source() + converted + self.strict_source(fields) + glue)
        kept = "".join(f"\n        self.made_{i}: list[{ann}] = []" for i, ann in self.made.items())
        source = TYPES.replace(MADE, kept) + table + library + "\n" + later
        known = [self.known[p] for p in range(len(self.parsers))]
        return Generated(known, self.commands, source, self.index, namespaces, fields, self.dispatch, uses_prog)

    def progs(self) -> list[Written]:
        return [self.found.progs[id(root)] for root in self.found.roots if id(root) in self.found.progs]

    def program_source(self, uses_prog: bool) -> list[str]:
        lines = ["def _argp_program(parser: int) -> str:"]
        for root, parser in enumerate(self.found.roots):
            given = self.found.progs.get(id(parser))
            if given is not None:
                lines += [
                    f"    if parser in {[p for p, owner in enumerate(self.root_of) if owner == root]}:",
                    f"        given_{root} = _argp_given_{given.number}()",
                    f"        if given_{root} is not None:",
                    f"            return given_{root}",
                ]
        return [*lines, "    return os.path.basename(sys.argv[0])" if uses_prog else '    return ""', ""]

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
            f"    run = _argp_Run({count}, _argp_program({first}))",
            f"    _argp_parse_args(run, {first}, _argp_argv(argv))",
            f"    return _argp_build_{root}(run)",
            "",
            "",
            f"def _argp_parse_known_{root}(argv: list[str] | None) -> tuple[{namespace}, list[str]]:",
            f"    run = _argp_Run({count}, _argp_program({first}))",
            f"    extras = _argp_parse_known(run, {first}, _argp_argv(argv))",
            f"    return _argp_build_{root}(run), extras",
            "",
        ]


def needed_source(name: str, ann: str, given: str, raised: str) -> list[str]:
    return [
        "",
        f"def {name}(value: {given}) -> {ann}:",
        "    if value is None:",
        f"        raise {raised}",
        "    return value",
        "",
    ]


def note_source(count: int) -> list[str]:
    if count == 0:
        return []
    return [
        f"_argp_notes: list[str | None] = [{', '.join(['None'] * count)}]",
        "",
        "def _argp_note(at: int, value: str | None) -> None:",
        "    global _argp_notes",
        "    _argp_notes[at] = value",
        "",
    ]


def generate(found: Collected, taken: set[str], runs: bool) -> Generated:
    return Builder(found, taken, runs).build()
