from collections.abc import Callable
from typing import Self

from _cells import Cell, cell
from shutil import get_terminal_size
from textwrap import fill, wrap
from typethon import borrow, inout, own

__all__ = [
    "Action",
    "Argument",
    "ArgumentDefaultsHelpFormatter",
    "ArgumentError",
    "ArgumentTypeError",
    "Exclusive",
    "Group",
    "HelpFormatter",
    "MetavarTypeHelpFormatter",
    "Namespace",
    "RawDescriptionHelpFormatter",
    "RawTextHelpFormatter",
    "SUPPRESS",
    "few_breaks",
    "is_suppressed",
    "name_of_argument",
]

SUPPRESS = "==SUPPRESS=="
SPACES = " \t\n\r\f\v"

Names = str | tuple[str, ...] | None
Count = int | str | None

NAMES = {
    "store": "_StoreAction",
    "store_const": "_StoreConstAction",
    "store_true": "_StoreTrueAction",
    "store_false": "_StoreFalseAction",
    "append": "_AppendAction",
    "append_const": "_AppendConstAction",
    "count": "_CountAction",
    "help": "_HelpAction",
    "version": "_VersionAction",
    "extend": "_ExtendAction",
    "boolean_optional": "BooleanOptionalAction",
    "parsers": "_SubParsersAction",
}

serial = 0


@handle
class Namespace:
    def __init__(self, **values: Given) -> None:
        held: dict[str, Any] = {name: value.held for name, value in values.items()}
        self.__held: Cell[dict[str, Any]] = cell(held)

    def __contains__(self, name: str) -> bool:
        return name in raw_at(self.__held.spot, 0)

    def __getattr__(self, name: str) -> borrow[Any]:
        if name not in self:
            raise AttributeError(f"'Namespace' object has no attribute '{name}'")
        return raw_at(self.__held.spot, 0)[name]

    def __setattr__(self, name: str, value: Given) -> None:
        raw_at(self.__held.spot, 0)[name] = value.held

    @inner
    def __dict__(self) -> borrow[dict[str, Any]]:
        return self.table()

    @inner
    def table(self) -> borrow[dict[str, Any]]:
        return raw_at(self.__held.spot, 0)

    def __eq__(self, other: Self) -> bool:
        return self.table() == other.table()

    def __repr__(self) -> str:
        shown: list[str] = []
        others: list[str] = []
        for name, value in self.table().items():
            if name.isidentifier():
                shown.append(f"{name}={value!r}")
            else:
                others.append(f"{name!r}: {value!r}")
        if others:
            shown.append("**{" + ", ".join(others) + "}")
        return f"Namespace({', '.join(shown)})"


class Argument:
    def __init__(self, option_strings: own[list[str]], dest: str, how: str) -> None:
        self.option_strings: list[str] = option_strings
        self.dest: str = dest
        self.how: str = how
        self.nargs: Count = None
        self.const: Any = None
        self.default: Any = None
        self.converts: Callable[[str], Any] | None = None
        self.kind: str | None = None
        self.choices: list[Any] = []
        self.required: bool = False
        self.help: str | None = None
        self.metavar: Names = None
        self.version: str | None = None
        self.deprecated: bool = False
        self.names: dict[str, int] = {}
        self.old_names: list[str] = []
        self.listed: list[Action] = []


@handle
class Action:
    def __init__(self, given: own[Argument]) -> None:
        global serial
        serial += 1
        self.number: int = serial
        self.held: Cell[Argument] = cell(given)

    @inner
    def about(self) -> borrow[Argument]:
        return raw_at(self.held.spot, 0)

    @property
    def option_strings(self) -> list[str]:
        return self.about().option_strings.copy()

    @property
    def dest(self) -> str:
        return self.about().dest

    @property
    def nargs(self) -> Count:
        return self.about().nargs

    @property
    def const(self) -> Any:
        return self.about().const

    @property
    def default(self) -> Any:
        return self.about().default

    @default.setter
    def default(self, value: Given) -> None:
        self.about().default = value.held

    @property
    def required(self) -> bool:
        return self.about().required

    @required.setter
    def required(self, value: bool) -> None:
        self.about().required = value

    @property
    def help(self) -> str | None:
        return self.about().help

    @help.setter
    def help(self, value: str | None) -> None:
        self.about().help = value

    @property
    def metavar(self) -> Names:
        return self.about().metavar

    @metavar.setter
    def metavar(self, value: Names) -> None:
        self.about().metavar = value

    def __repr__(self) -> str:
        about = self.about()
        choices = f"[{', '.join([repr(choice) for choice in about.choices])}]" if about.choices else "None"
        parts = [
            f"option_strings={about.option_strings!r}",
            f"dest={about.dest!r}",
            f"nargs={about.nargs!r}",
            f"const={about.const!r}",
            f"default={about.default!r}",
            f"type={about.kind}",
            f"choices={choices}",
            f"required={about.required}",
            f"help={about.help!r}",
            f"metavar={about.metavar!r}",
            f"deprecated={about.deprecated}",
        ]
        return f"{NAMES.get(about.how, 'Action')}({', '.join(parts)})"

    @inner
    def is_option(self) -> bool:
        return len(self.about().option_strings) > 0

    @inner
    def listed_choices(self) -> list[str]:
        about = self.about()
        if about.how == "parsers":
            return list(about.names)
        return [str(choice) for choice in about.choices]

    @inner
    def has_choices(self) -> bool:
        about = self.about()
        return about.how == "parsers" or len(about.choices) > 0


class Group:
    def __init__(self, title: str | None, description: str | None) -> None:
        self.title: str | None = title
        self.description: str | None = description
        self.actions: list[Action] = []


class Exclusive:
    def __init__(self, required: bool, group: int) -> None:
        self.required: bool = required
        self.group: int = group
        self.actions: list[Action] = []


def name_of_argument(action: Action) -> str | None:
    options = action.option_strings
    if options:
        return "/".join(options)
    metavar = action.metavar
    if isinstance(metavar, tuple[str, ...]):
        nargs = action.nargs
        if (nargs == "*" and len(metavar) == 2) or nargs == "+":
            return f"{metavar[0]}[, {metavar[1]}]"
        return ", ".join(metavar)
    if metavar is not None and metavar != SUPPRESS:
        return metavar
    if action.dest != SUPPRESS:
        return action.dest
    if action.has_choices():
        return "{" + ",".join(action.listed_choices()) + "}"
    return None


class ArgumentError(Exception):
    argument_name: str | None
    message: str

    def __init__(self, argument: Action | None, message: str) -> None:
        name = None if argument is None else name_of_argument(argument)
        self._BaseException__text = message if name is None else f"argument {name}: {message}"
        self._BaseException__quoted = f"({name!r}, {message!r})"
        self.argument_name = name
        self.message = message


class ArgumentTypeError(Exception):
    pass


def squeezed(text: str) -> str:
    out = TextMaker()
    is_space = False
    for letter in text:
        if letter in SPACES:
            if not is_space:
                out.add(" ")
            is_space = True
        else:
            out.add(letter)
            is_space = False
    return out.done().strip()


def few_breaks(text: str) -> str:
    out = TextMaker()
    breaks = 0
    for letter in text:
        breaks = breaks + 1 if letter == "\n" else 0
        if breaks < 3:
            out.add(letter)
    return out.done()


class HelpFormatter:
    def __init__(
        self,
        prog: str,
        indent_increment: int = 2,
        max_help_position: int = 24,
        width: int | None = None,
    ) -> None:
        wide = get_terminal_size().columns - 2 if width is None else width
        self.__prog: str = prog
        self.__step: int = indent_increment
        self.__most: int = min(max_help_position, max(wide - 20, indent_increment * 2))
        self.__width: int = wide
        self.__longest: int = 0

    def _split_lines(self, text: str, width: int) -> list[str]:
        return wrap(squeezed(text), width)

    def _fill_text(self, text: str, width: int, indent: str) -> str:
        return fill(squeezed(text), width, initial_indent=indent, subsequent_indent=indent)

    def _get_help_string(self, action: Action) -> str | None:
        return action.help

    def _get_default_metavar_for_optional(self, action: Action) -> str:
        return action.dest.upper()

    def _get_default_metavar_for_positional(self, action: Action) -> str:
        return action.dest

    @inner
    def metavars(self, action: Action, size: int) -> list[str]:
        metavar = action.metavar
        if isinstance(metavar, tuple[str, ...]):
            return list(metavar)
        if metavar is None:
            if action.has_choices():
                metavar = "{" + ",".join(action.listed_choices()) + "}"
            elif action.is_option():
                metavar = self._get_default_metavar_for_optional(action)
            else:
                metavar = self._get_default_metavar_for_positional(action)
        return [metavar for at in range(size)]

    @inner
    def arguments(self, action: Action) -> str:
        nargs = action.nargs
        if nargs is None:
            return " ".join(self.metavars(action, 1))
        if isinstance(nargs, int):
            return " ".join(self.metavars(action, nargs))
        if nargs == "?":
            return f"[{self.metavars(action, 1)[0]}]"
        if nargs == "*":
            names = self.metavars(action, 1)
            return f"[{names[0]} [{names[1]} ...]]" if len(names) == 2 else f"[{names[0]} ...]"
        if nargs == "+":
            names = self.metavars(action, 2)
            return f"{names[0]} [{names[1]} ...]"
        if nargs == "...":
            return "..."
        if nargs == "A...":
            return f"{self.metavars(action, 1)[0]} ..."
        return ""

    @inner
    def checked(self, action: Action) -> None:
        nargs, metavar = action.nargs, action.metavar
        if isinstance(metavar, tuple[str, ...]):
            size = len(metavar)
            fits = size == 1
            if isinstance(nargs, int):
                fits = size == nargs
            elif nargs == "*":
                fits = size == 1 or size == 2
            elif nargs == "+":
                fits = size == 2
            if not fits:
                raise ValueError("length of metavar tuple does not match nargs")
        help = action.help
        if help is not None and help != "":
            try:
                self.expanded(action)
            except (ValueError, TypeError, KeyError) as error:
                raise ValueError("badly formed help string") from error

    @inner
    def expanded(self, action: Action) -> str:
        help = self._get_help_string(action)
        if help is None or "%" not in help:
            return "" if help is None else help
        about = action.about()
        table: dict[str, Any] = {"option_strings": action.option_strings}
        nargs, metavar = about.nargs, about.metavar
        if about.dest != SUPPRESS:
            table["dest"] = about.dest
        table["nargs"] = nargs
        table["const"] = about.const
        if not is_suppressed(about.default):
            table["default"] = about.default
        table["type"] = about.kind
        table["choices"] = ", ".join(action.listed_choices()) if action.has_choices() else None
        table["required"] = about.required
        table["help"] = about.help
        table["metavar"] = metavar
        table["deprecated"] = about.deprecated
        table["version"] = about.version
        table["prog"] = self.__prog
        return help % table

    @inner
    def invocation(self, action: Action) -> str:
        options = action.option_strings
        if not options:
            return " ".join(self.metavars(action, 1))
        names = ", ".join(options)
        return names if action.nargs == 0 else f"{names} {self.arguments(action)}"

    @inner
    def measure(self: inout[Self], action: Action) -> None:
        if action.help == SUPPRESS:
            return
        indent = self.__step
        self.__longest = max(self.__longest, len(self.invocation(action)) + indent)
        for one in action.about().listed:
            self.__longest = max(self.__longest, len(self.invocation(one)) + indent + self.__step)

    @inner
    def action_text(self, action: Action, indent: int) -> str:
        if action.help == SUPPRESS:
            return ""
        at_help = min(self.__longest + 2, self.__most)
        help_width = max(self.__width - at_help, 11)
        room = at_help - indent - 2
        header = self.invocation(action)
        margin = " " * indent
        out = TextMaker()
        help = action.help
        first = at_help
        if help is None or help == "":
            out.add(f"{margin}{header}\n")
        elif len(header) <= room:
            out.add(margin + header + " " * (room - len(header)) + "  ")
            first = 0
        else:
            out.add(f"{margin}{header}\n")
        if help is not None and help.strip() != "":
            shown = self.expanded(action)
            if shown != "":
                for at, line in enumerate(self._split_lines(shown, help_width)):
                    out.add(" " * (first if at == 0 else at_help) + line + "\n")
        elif help is not None and help != "" and first == 0:
            out.add("\n")
        for one in action.about().listed:
            out.add(self.action_text(one, indent + self.__step))
        return out.done()

    @inner
    def paragraph(self, text: str | None, indent: int) -> str:
        if text is None or text == SUPPRESS:
            return ""
        whole = text
        if "%(prog)" in text:
            whole = text % {"prog": self.__prog}
        return self._fill_text(whole, max(self.__width - indent, 11), " " * indent) + "\n\n"

    @inner
    def section(self, group: Group) -> str:
        inside = self.paragraph(group.description, self.__step)
        for action in group.actions:
            inside += self.action_text(action, self.__step)
        if inside == "":
            return ""
        title = group.title
        heading = "" if title is None or title == SUPPRESS else f"{title}:\n"
        return f"\n{heading}{inside}\n"

    @inner
    def usage_parts(self, given: list[Action], exclusive: list[Exclusive]) -> tuple[list[str], int]:
        actions = [action for action in given if action.help != SUPPRESS]
        numbers = [action.number for action in actions]
        owners: dict[int, int] = {}
        for at, group in enumerate(exclusive):
            for action in group.actions:
                if action.number in numbers:
                    owners[action.number] = at
        taken: set[int] = set()
        optionals: list[tuple[int, list[Action]]] = []
        positionals: list[tuple[int, list[Action]]] = []
        for wants_option in (False, True):
            for action in actions:
                if action.is_option() != wants_option or action.number in taken:
                    continue
                taken.add(action.number)
                at = owners.get(action.number, -1)
                together: list[Action] = [action] if wants_option else []
                if at >= 0:
                    for other in exclusive[at].actions:
                        if other.is_option() and other.number in numbers and other.number not in taken:
                            taken.add(other.number)
                            together.append(other)
                if wants_option:
                    optionals.append((at, together))
                else:
                    together.append(action)
                    positionals.append((at, together))
        parts: list[str] = []
        for at, group in optionals:
            self.add_together(parts, group, at >= 0 and exclusive[at].required)
        middle = len(parts)
        for at, group in positionals:
            self.add_together(parts, group, at >= 0 and exclusive[at].required)
        return parts, middle

    @inner
    def add_together(self, parts: inout[list[str]], group: list[Action], required: bool) -> None:
        start = len(parts)
        in_group = len(group) > 1
        for action in group:
            parts.append(self.usage_part(action, required, in_group))
        if in_group:
            parts[start] = ("(" if required else "[") + parts[start]
            for i in range(start, len(parts) - 1):
                parts[i] = parts[i] + " |"
            parts[-1] = parts[-1] + (")" if required else "]")

    @inner
    def usage_part(self, action: Action, required: bool, in_group: bool) -> str:
        options = action.option_strings
        if not options:
            part = self.arguments(action)
            return part[1:-1] if in_group and part.startswith("[") and part.endswith("]") else part
        if action.nargs == 0:
            part = " | ".join(options) if action.about().how == "boolean_optional" else options[0]
        else:
            part = f"{options[0]} {self.arguments(action)}"
        return part if action.required or required or in_group else f"[{part}]"

    @inner
    def usage(
        self, given: str | None, actions: list[Action], exclusive: list[Exclusive], prefix: str = "usage: "
    ) -> str:
        if given == SUPPRESS:
            return ""
        if given is not None:
            return f"{prefix}{given % {'prog': self.__prog}}\n\n"
        prog = self.__prog
        if not actions:
            return f"{prefix}{prog}\n\n"
        parts, middle = self.usage_parts(actions, exclusive)
        whole = " ".join([prog] + [part for part in parts if part != ""])
        wide = self.__width
        if len(prefix) + len(whole) > wide:
            first, last = parts[:middle], parts[middle:]
            if len(prefix) + len(prog) <= 0.75 * wide:
                indent = " " * (len(prefix) + len(prog) + 1)
                if first:
                    lines = laid([prog] + first, indent, len(prefix), wide) + laid(last, indent, -1, wide)
                elif last:
                    lines = laid([prog] + last, indent, len(prefix), wide)
                else:
                    lines = [prog]
            else:
                indent = " " * len(prefix)
                lines = laid(first + last, indent, -1, wide)
                if len(lines) > 1:
                    lines = laid(first, indent, -1, wide) + laid(last, indent, -1, wide)
                lines = [prog] + lines
            whole = "\n".join(lines)
        return f"{prefix}{whole}\n\n"


def laid(parts: list[str], indent: str, prefix: int, wide: int) -> list[str]:
    lines: list[str] = []
    line: list[str] = []
    size = len(indent) - 1 if prefix < 0 else prefix - 1
    for part in parts:
        if size + 1 + len(part) > wide and line:
            lines.append(indent + " ".join(line))
            line = []
            size = len(indent) - 1
        line.append(part)
        size += len(part) + 1
    if line:
        lines.append(indent + " ".join(line))
    if prefix >= 0:
        lines[0] = lines[0][len(indent) :]
    return lines


def is_suppressed(value: Any) -> bool:
    held = value.value
    return isinstance(held, str) and held == SUPPRESS


class RawDescriptionHelpFormatter(HelpFormatter):
    def _fill_text(self, text: str, width: int, indent: str) -> str:
        return "".join([indent + line for line in text.splitlines(True)])


class RawTextHelpFormatter(RawDescriptionHelpFormatter):
    def _split_lines(self, text: str, width: int) -> list[str]:
        return text.splitlines()


class ArgumentDefaultsHelpFormatter(HelpFormatter):
    def _get_help_string(self, action: Action) -> str | None:
        given = action.help
        help = "" if given is None else given
        if "%(default)" not in help and not is_suppressed(action.default) and not action.required:
            if action.is_option() or action.nargs == "?" or action.nargs == "*":
                help += " (default: %(default)s)"
        return help


class MetavarTypeHelpFormatter(HelpFormatter):
    def _get_default_metavar_for_optional(self, action: Action) -> str:
        kind = action.about().kind
        if kind is None:
            raise AttributeError("'NoneType' object has no attribute '__name__'")
        return kind

    def _get_default_metavar_for_positional(self, action: Action) -> str:
        return self._get_default_metavar_for_optional(action)
