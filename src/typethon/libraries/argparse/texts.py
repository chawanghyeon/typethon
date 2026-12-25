import argparse
import os
import re
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace

from typethon.libraries.argparse.run import SHOWN, TEXT, VALUE
from typethon.libraries.argparse.values import LAID_OUT, Written

LITERAL, FILLED, KEPT_LINES, ACTION, ACTION_KEPT_LINES, USAGE = range(6)
WIDE = 1_000_000
USAGE_START = "usage: "
APART = " " * 50
PLACE = 24
NAMED = "p"
SHOWN_FIELDS = ("default", "type", "choices", "dest", "metavar", "const", "nargs", "required", "option_strings")
SHOWN_FIELDS += ("version",)
RUN_TIME = re.compile(rf"{TEXT}(\d+)@@")
RUN_TIME_VALUE = re.compile(rf"({VALUE}|{SHOWN})(\d+)@@")
OTHER_FORM = re.compile(r"%\(default\)(?![sr])")
Groups = list[argparse._MutuallyExclusiveGroup]


@dataclass(frozen=True)
class Part:
    kind: int
    text: str = ""
    indent: int = 0
    longest: int = 0
    head: str = ""
    value: int = -1
    options: tuple[str, ...] = ()
    positionals: tuple[str, ...] = ()
    place: int = PLACE
    width: int = 0

    def source(self) -> str:
        layout = (self.kind, self.text, self.indent, self.longest, self.head, self.value)
        fields = [*layout, list(self.options), list(self.positionals), self.place, self.width]
        return f"_argp_Part({', '.join(map(repr, fields))})"


@dataclass(frozen=True)
class Template:
    number: int
    guard: str
    suffix: str
    fields: tuple[tuple[str, str], ...]

    def source(self, index: int) -> list[str]:
        names = [name for name, _ in self.fields]
        values = ", ".join(f"_argp_text({value!r}, prog)" for _, value in self.fields)
        return [
            f"def _argp_template_{index}(prog: str) -> str | None:",
            f"    given = _argp_given_{self.number}()",
            '    if given is None or given.strip() == "":',
            "        return given",
            f'    text = given if "%(default)" in given else given + {self.suffix!r}',
            f"    if {self.guard!r} not in text:",
            "        return text",
            f"    return _argp_expand(text, {names!r}, [{values}])",
            "",
        ]


@contextmanager
def plain_terminal() -> Generator[None]:
    names = ("COLUMNS", "NO_COLOR", "FORCE_COLOR")
    saved = {name: os.environ.get(name) for name in names}
    os.environ["COLUMNS"] = str(WIDE)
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


def usage_text(shown: argparse.HelpFormatter, actions: Sequence[argparse.Action], groups: Groups, start: str) -> str:
    kept = shown._width, shown._prog
    shown._width, shown._prog = WIDE if start == USAGE_START else 1, NAMED
    try:
        return argparse.HelpFormatter._format_usage(shown, None, actions, groups, start).rstrip("\n")
    finally:
        shown._width, shown._prog = kept


def usage_parts(shown: argparse.HelpFormatter, actions: Sequence[argparse.Action], groups: Groups) -> list[str]:
    return [line[len(APART) :] for line in usage_text(shown, actions, groups, APART).split("\n")[1:]]


def option_count(shown: argparse.HelpFormatter, actions: Sequence[argparse.Action], groups: Groups) -> int | None:
    options = [a for a in actions if a.option_strings]
    split = getattr(shown, "_get_actions_usage_parts_with_split", None)
    if split is not None:
        positionals = [a for a in actions if not a.option_strings]
        return split([*options, *positionals], groups, len(options))[1]
    whole = getattr(shown, "_get_actions_usage_parts", None)
    found = None if whole is None else whole(actions, groups)
    return found[1] if isinstance(found, tuple) else len(usage_parts(shown, options, groups))


def shown_fields(action: argparse.Action, prog: str) -> tuple[tuple[str, str], ...]:
    held = vars(action)
    found = {name: held[name] for name in SHOWN_FIELDS if name in held and held[name] is not argparse.SUPPRESS}
    if action.choices is not None:
        found["choices"] = ", ".join(map(str, action.choices))
    texts = {name: str(getattr(value, "__name__", value)) for name, value in found.items()}
    return tuple({**texts, "prog": prog}.items())


def run_time(text: str) -> int | None:
    found = RUN_TIME.fullmatch(text)
    return None if found is None else int(found[1])


class Page:
    def __init__(self, texts: "Texts") -> None:
        self.texts = texts
        self.parts: list[Part] = []

    def mark(self, shown: argparse.HelpFormatter, part: Part) -> str:
        self.parts.append(replace(part, **getattr(shown, LAID_OUT, {})))
        return f"\0{len(self.parts) - 1}\0"

    def usage(
        self, shown: argparse.HelpFormatter, given: str | None, actions: Sequence[argparse.Action], groups: Groups
    ) -> str:
        if given is not None:
            return self.mark(shown, Part(LITERAL, f"{USAGE_START}{given % {'prog': shown._prog}}\n\n"))
        line = usage_text(shown, actions, groups, USAGE_START)[len(f"{USAGE_START}{NAMED} ") :]
        if not line:
            return self.mark(shown, Part(USAGE, shown._prog))
        parts, found = usage_parts(shown, actions, groups), option_count(shown, actions, groups)
        count = len(parts) if found is None else found
        options, positionals = tuple(parts[:count]), tuple(parts[count:])
        return self.mark(shown, Part(USAGE, shown._prog, head=line, options=options, positionals=positionals))

    def text(self, shown: argparse.HelpFormatter, given: str) -> str:
        plain = type(shown)._fill_text is argparse.HelpFormatter._fill_text
        kind, number, fields = FILLED if plain else KEPT_LINES, run_time(given), (("prog", shown._prog),)
        if number is not None:
            value = self.texts.numbered(Template(number, "%(prog)", "", fields))
            return self.mark(shown, Part(kind, indent=shown._current_indent, value=value))
        text = given % dict(fields) if "%(prog)" in given else given
        return self.mark(shown, Part(kind, text, shown._current_indent))

    def action(self, shown: argparse.HelpFormatter, action: argparse.Action) -> str:
        plain = type(shown)._split_lines is argparse.HelpFormatter._split_lines
        text, value = self.help_text(shown, action)
        head, indent = shown._format_action_invocation(action), shown._current_indent
        kind = ACTION if plain else ACTION_KEPT_LINES
        made = self.mark(shown, Part(kind, text, indent, shown._action_max_length, head, value))
        return made + "".join(shown._format_action(sub) for sub in shown._iter_indented_subactions(action))

    def help_text(self, shown: argparse.HelpFormatter, action: argparse.Action) -> tuple[str, int]:
        given = action.help or ""
        if not given.strip():
            return given, -1
        whole, found = shown._get_help_string(action) or "", RUN_TIME.match(given)
        if found is not None:
            fields = shown_fields(action, shown._prog)
            return "", self.texts.numbered(Template(int(found[1]), "%", whole.removeprefix(found[0]), fields))
        if isinstance(action.default, Written) and OTHER_FORM.search(whole):
            raise ValueError("a default that only the running program knows is shown as `%(default)s` or `%(default)r`")
        return shown._expand_help(action), -1

    def recording(self, made: type[argparse.HelpFormatter]) -> type[argparse.HelpFormatter]:
        methods = {
            "_format_usage": lambda shown, given, actions, groups, _: self.usage(shown, given, actions, groups),
            "_format_text": lambda shown, given: self.text(shown, given),  # noqa: PLW0108
            "_format_action": lambda shown, action: self.action(shown, action),  # noqa: PLW0108
        }
        return type(made.__name__, (made,), methods)

    def split(self, skeleton: str) -> list[Part]:
        pieces = enumerate(re.split("\0(\\d+)\0", skeleton))
        return [self.parts[int(piece)] if at % 2 else Part(LITERAL, piece) for at, piece in pieces if piece]


class Texts:
    def __init__(self, written: list[Written]) -> None:
        self.written = written
        self.templates: list[Template] = []

    def numbered(self, template: Template) -> int:
        if template not in self.templates:
            self.templates.append(template)
        return self.templates.index(template)

    def recorded(self, parser: argparse.ArgumentParser, version: str | None) -> list[Part]:
        page, made = Page(self), parser.formatter_class
        parser.formatter_class = page.recording(made)  # type: ignore
        try:
            with plain_terminal():
                if version is None:
                    return page.split(parser.format_help())
                formatter = parser._get_formatter()
                formatter.add_text(version)
                return page.split(formatter.format_help())
        finally:
            parser.formatter_class = made

    def source(self, tables: str, others: set[int]) -> str:
        lines = ["def _argp_text_of(value: int, prog: str) -> str | None:"]
        for n in range(len(self.templates)):
            lines += [f"    if value == {n}:", f"        return _argp_template_{n}(prog)"]
        lines += ["    return None", ""]
        for n, template in enumerate(self.templates):
            lines += template.source(n)
        for number in sorted(others | {template.number for template in self.templates}):
            lines += [f"def _argp_given_{number}() -> str | None:", f"    return {self.written[number].source}", ""]
        lines += self.values_source("\n".join([tables, *lines]))
        return "\n".join(lines)

    def values_source(self, shown: str) -> list[str]:
        lines, apart = ["def _argp_values(text: str) -> str:", "    out = text"], list[str]()
        marks = sorted({(found[1], int(found[2])) for found in RUN_TIME_VALUE.finditer(shown)})
        for n, (mark, number) in enumerate(marks):
            token, called = f"{mark}{number}@@", "str" if mark == VALUE else "repr"
            lines += [f"    if {token!r} in out:", f"        out = out.replace({token!r}, _argp_value_{n}())"]
            apart += [f"def _argp_value_{n}() -> str:", f"    return {called}({self.written[number].source})", ""]
        return [*lines, "    return out", "", *apart]
