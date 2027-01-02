import sys
from collections.abc import Callable, Iterable
from os.path import basename
from typing import NoReturn, Self

from _arguments import (
    SUPPRESS,
    Action,
    Argument,
    ArgumentDefaultsHelpFormatter,
    ArgumentError,
    ArgumentTypeError,
    Exclusive,
    Group,
    HelpFormatter,
    MetavarTypeHelpFormatter,
    Namespace,
    RawDescriptionHelpFormatter,
    RawTextHelpFormatter,
    few_breaks,
    is_suppressed,
    name_of_argument,
)
from _cells import Cell, cell
from typethon import borrow, inout, own

__all__ = [
    "ONE_OR_MORE",
    "OPTIONAL",
    "PARSER",
    "REMAINDER",
    "SUPPRESS",
    "ZERO_OR_MORE",
    "Action",
    "ArgumentDefaultsHelpFormatter",
    "ArgumentError",
    "ArgumentParser",
    "ArgumentTypeError",
    "BooleanOptionalAction",
    "HelpFormatter",
    "MetavarTypeHelpFormatter",
    "Namespace",
    "RawDescriptionHelpFormatter",
    "RawTextHelpFormatter",
    "_ArgumentGroup",
    "_MutuallyExclusiveGroup",
    "_SubParsersAction",
]
__lacks__ = {
    "FileType": "Python deprecates it; read the path with `type=Path` and open it in a `with`",
}

OPTIONAL = "?"
ZERO_OR_MORE = "*"
ONE_OR_MORE = "+"
PARSER = "A..."
REMAINDER = "..."
BooleanOptionalAction = "boolean_optional"
UNSAID = "==UNSAID=="

ACTIONS = (
    "store",
    "store_const",
    "store_true",
    "store_false",
    "append",
    "append_const",
    "count",
    "help",
    "version",
    "extend",
    "boolean_optional",
)
WITHOUT_VALUE = (
    "store_const",
    "store_true",
    "store_false",
    "append_const",
    "count",
    "help",
    "version",
    "boolean_optional",
)

Names = str | tuple[str, ...] | None
Count = int | str | None


LEFT_OUT: Given = given(UNSAID)


def held_text(x: Any) -> str:
    held = x.value
    return held if isinstance(held, str) else ""


def plain_formatter(prog: str) -> HelpFormatter:
    return HelpFormatter(prog)


def looks_negative(text: str) -> bool:
    digit = text[2:3] if text[1:2] == "." else text[1:2]
    return text.startswith("-") and digit.isdecimal()


class Parts:
    def __init__(self, prog: str, prefix_chars: str) -> None:
        self.prog: str = prog
        self.usage: str | None = None
        self.description: str | None = None
        self.epilog: str | None = None
        self.prefix_chars: str = prefix_chars
        self.fromfile_prefix_chars: str | None = None
        self.argument_default: Any = None
        self.resolves: bool = False
        self.allow_abbrev: bool = True
        self.exit_on_error: bool = True
        self.color: bool = True
        self.formatter: Callable[[str], HelpFormatter] = plain_formatter
        self.actions: list[Action] = []
        self.options: dict[str, Action] = {}
        self.groups: list[Group] = [Group("positional arguments", None), Group("options", None)]
        self.exclusive: list[Exclusive] = []
        self.defaults: dict[str, Any] = {}
        self.has_negative: bool = False
        self.commands: int = -1
        self.parsers: list[ArgumentParser] = []

    def default_of(self, dest: str) -> Any:
        if dest in self.defaults:
            return self.defaults[dest]
        return self.argument_default

    def made(self, names: tuple[str, ...], dest: str | None, how: str) -> Argument:
        chars = self.prefix_chars
        if len(names) == 0 or (len(names) == 1 and (names[0] == "" or names[0][0] not in chars)):
            if len(names) == 1 and dest is not None:
                raise TypeError("dest supplied twice for positional argument, did you mean metavar?")
            if len(names) == 0 and dest is None:
                raise TypeError("add_argument() missing 1 required positional argument: 'dest'")
            return Argument([], names[0] if len(names) == 1 else dest or "", how)
        options: list[str] = []
        long = ""
        for name in names:
            if name == "" or name[0] not in chars:
                raise ValueError(f"invalid option string {name!r}: must start with a character {chars!r}")
            options.append(name)
            if long == "" and len(name) > 1 and name[1] in chars:
                long = name
            if how == "boolean_optional" and name.startswith("--"):
                if name.startswith("--no-"):
                    raise ValueError(f"invalid option name {name!r} for BooleanOptionalAction")
                options.append("--no-" + name[2:])
        if dest is None:
            dest = (long or options[0]).lstrip(chars)
            if dest == "":
                raise TypeError(f"dest= is required for options like {options[0]!r}")
            dest = dest.replace("-", "_")
        return Argument(options, dest, how)

    def remove(self: inout[Self], action: Action) -> None:
        self.actions = [one for one in self.actions if one.number != action.number]
        for group in self.groups:
            group.actions = [one for one in group.actions if one.number != action.number]
        for other in self.exclusive:
            other.actions = [one for one in other.actions if one.number != action.number]

    def add(self: inout[Self], action: Action, group: int) -> None:
        options = action.option_strings
        known = [option for option in options if option in self.options]
        if known and not self.resolves:
            many = "s" if len(known) > 1 else ""
            raise ArgumentError(action, f"conflicting option string{many}: {', '.join(known)}")
        for option in known:
            other = self.options.pop(option)
            other.about().option_strings.remove(option)
            if not other.is_option():
                self.remove(other)
        self.actions.append(action)
        for option in options:
            self.options[option] = action
            if looks_negative(option):
                self.has_negative = True
        place = group if group >= 0 else 1 if action.is_option() else 0
        self.groups[place].actions.append(action)

    def take(self: inout[Self], action: Action, group: int, exclusive: int) -> Action:
        if exclusive >= 0 and action.required:
            raise ValueError("mutually exclusive arguments must be optional")
        make = self.formatter
        make(self.prog).checked(action)
        self.add(action, group)
        if exclusive >= 0:
            self.exclusive[exclusive].actions.append(action)
        return action

    def inherit(self: inout[Self], parent: Parts) -> None:
        places: list[int] = []
        titles = [group.title for group in self.groups]
        for group in parent.groups:
            if group.title not in titles:
                titles.append(group.title)
                self.groups.append(Group(group.title, group.description))
            places.append(titles.index(group.title))
        homes: dict[int, int] = {}
        for at, group in enumerate(parent.groups):
            for action in group.actions:
                homes[action.number] = places[at]
        owners: dict[int, int] = {}
        for other in parent.exclusive:
            for action in other.actions:
                owners[action.number] = len(self.exclusive)
            self.exclusive.append(Exclusive(other.required, -1))
        for action in parent.actions:
            self.add(action, homes.get(action.number, -1))
            owner = owners.get(action.number, -1)
            if owner >= 0:
                self.exclusive[owner].actions.append(action)
        self.defaults.update(parent.defaults)

    def put_defaults(self: inout[Self], values: dict[str, Given]) -> None:
        for name, value in values.items():
            self.defaults[name] = value.held
        for action in self.actions:
            if action.dest in values:
                action.about().default = values[action.dest].held


def finish(
    made: inout[Argument],
    parts: Parts,
    nargs: Count,
    const: Given | None,
    default: Given,
    required: bool,
    help: str | None,
    metavar: Names,
    version: str | None,
    deprecated: bool,
) -> None:
    how = made.how
    if how not in ACTIONS:
        raise ValueError(f"unknown action {how!r}")
    is_option = len(made.option_strings) > 0
    if how in WITHOUT_VALUE:
        if not is_option:
            raise ValueError(f"action {how!r} is not valid for positional arguments")
        if nargs is not None:
            raise TypeError(f"action {how!r} takes no nargs")
        made.nargs = 0
    else:
        if nargs == 0:
            if is_option:
                raise ValueError(f"nargs for {'store' if how == 'store' else 'append'} actions must be != 0")
            raise ValueError("nargs for positionals must be != 0")
        if const is not None and nargs != "?":
            raise ValueError("nargs must be '?' to supply const")
        made.nargs = nargs
    if not is_option and required:
        raise TypeError("'required' is an invalid argument for positionals")
    made.required = required if is_option else not (nargs == "?" or nargs == "*" or nargs == "...")
    is_left_out = held_text(default.held) == UNSAID
    made.default = parts.default_of(made.dest) if is_left_out else default.held
    if how == "store_true" or how == "store_false":
        made.const = how == "store_true"
        if is_left_out and made.default.value is None:
            made.default = how == "store_false"
    elif const is not None:
        made.const = const.held
    if how == "help" or how == "version":
        made.dest = SUPPRESS
        made.default = SUPPRESS
    made.help = help
    if how == "version" and help is None:
        made.help = "show program's version number and exit"
    made.metavar = metavar
    made.version = version
    made.deprecated = deprecated


@handle
class _Container:
    def __init__(self, held: Cell[Parts], group: int, exclusive: int) -> None:
        self.held: Cell[Parts] = held
        self.group: int = group
        self.exclusive: int = exclusive

    @inner
    def parts(self) -> borrow[Parts]:
        return raw_at(self.held.spot, 0)

    def add_argument(
        self,
        *name_or_flags: str,
        action: str = "store",
        nargs: Count = None,
        const: Given | None = None,
        default: Given = LEFT_OUT,
        choices: Iterable[str] = (),
        required: bool = False,
        help: str | None = None,
        metavar: Names = None,
        dest: str | None = None,
        version: str | None = None,
        deprecated: bool = False,
    ) -> Action:
        made = self.parts().made(name_or_flags, dest, action)
        finish(made, self.parts(), nargs, const, default, required, help, metavar, version, deprecated)
        made.choices = [choice for choice in choices]
        return self.parts().take(Action(made), self.group, self.exclusive)

    def add_argument__type[T](
        self,
        *name_or_flags: str,
        type: own[Callable[[str], T]],
        action: str = "store",
        nargs: Count = None,
        const: Given | None = None,
        default: Given = LEFT_OUT,
        choices: Iterable[T] = (),
        required: bool = False,
        help: str | None = None,
        metavar: Names = None,
        dest: str | None = None,
        version: str | None = None,
        deprecated: bool = False,
    ) -> Action:
        made = self.parts().made(name_or_flags, dest, action)
        finish(made, self.parts(), nargs, const, default, required, help, metavar, version, deprecated)
        made.choices = [any_whole(raw_copy(choice)) for choice in choices]
        made.kind = raw_name(type)

        def convert(text: str) -> Any:
            return any_whole(type(text))

        made.converts = convert
        return self.parts().take(Action(made), self.group, self.exclusive)

    def set_defaults(self, **kwargs: Given) -> None:
        self.parts().put_defaults(kwargs)

    def get_default(self, dest: str) -> Any:
        for action in self.parts().actions:
            if action.dest == dest and action.default.value is not None:
                return action.default
        return self.parts().defaults.get(dest, None)


@handle
class _MutuallyExclusiveGroup(_Container):
    pass


@handle
class _ArgumentGroup(_Container):
    def add_mutually_exclusive_group(self, *, required: bool = False) -> _MutuallyExclusiveGroup:
        parts = self.parts()
        parts.exclusive.append(Exclusive(required, self.group))
        return _MutuallyExclusiveGroup(self.held, self.group, len(parts.exclusive) - 1)


@handle
class _SubParsersAction:
    def __init__(self, held: Cell[Parts], action: Action, prog: str) -> None:
        self.held: Cell[Parts] = held
        self.action: Action = action
        self.prog: str = prog

    @property
    def dest(self) -> str:
        return self.action.about().dest

    @dest.setter
    def dest(self, value: str) -> None:
        self.action.about().dest = value

    @property
    def required(self) -> bool:
        return self.action.about().required

    @required.setter
    def required(self, value: bool) -> None:
        self.action.about().required = value

    @property
    def help(self) -> str | None:
        return self.action.about().help

    @help.setter
    def help(self, value: str | None) -> None:
        self.action.about().help = value

    @property
    def metavar(self) -> Names:
        return self.action.about().metavar

    @metavar.setter
    def metavar(self, value: Names) -> None:
        self.action.about().metavar = value

    @property
    def choices(self) -> dict[str, ArgumentParser]:
        parts = raw_at(self.held.spot, 0)
        return {name: parts.parsers[at] for name, at in self.action.about().names.items()}

    def add_parser(
        self,
        name: str,
        *,
        prog: str | None = None,
        usage: str | None = None,
        description: str | None = None,
        epilog: str | None = None,
        parents: list[ArgumentParser] = [],
        formatter_class: own[Callable[[str], HelpFormatter]] = plain_formatter,
        prefix_chars: str = "-",
        fromfile_prefix_chars: str | None = None,
        argument_default: Given | None = None,
        conflict_handler: str = "error",
        add_help: bool = True,
        allow_abbrev: bool = True,
        exit_on_error: bool = True,
        color: bool = True,
        help: str | None = None,
        aliases: list[str] = [],
        deprecated: bool = False,
    ) -> ArgumentParser:
        about = self.action.about()
        if name in about.names:
            raise ValueError(f"conflicting subparser: {name}")
        for alias in aliases:
            if alias in about.names:
                raise ValueError(f"conflicting subparser alias: {alias}")
        made = ArgumentParser(
            f"{self.prog} {name}" if prog is None else prog,
            usage,
            description,
            epilog,
            parents,
            formatter_class,
            prefix_chars,
            fromfile_prefix_chars,
            argument_default,
            conflict_handler,
            add_help,
            allow_abbrev,
            exit_on_error,
        )
        if help is not None:
            listed = Argument([], name, "store")
            listed.metavar = f"{name} ({', '.join(aliases)})" if aliases else name
            listed.help = help
            about.listed.append(Action(listed))
        parts = raw_at(self.held.spot, 0)
        for one in [name] + aliases:
            about.names[one] = len(parts.parsers)
            if deprecated:
                about.old_names.append(one)
        parts.parsers.append(made)
        return made


@handle
class ArgumentParser(_Container):
    def __init__(
        self,
        prog: str | None = None,
        usage: str | None = None,
        description: str | None = None,
        epilog: str | None = None,
        parents: list[ArgumentParser] = [],
        formatter_class: own[Callable[[str], HelpFormatter]] = plain_formatter,
        prefix_chars: str = "-",
        fromfile_prefix_chars: str | None = None,
        argument_default: Given | None = None,
        conflict_handler: str = "error",
        add_help: bool = True,
        allow_abbrev: bool = True,
        exit_on_error: bool = True,
        *,
        color: bool = True,
    ) -> None:
        if conflict_handler != "error" and conflict_handler != "resolve":
            raise ValueError(f"invalid conflict_resolution value: {conflict_handler!r}")
        parts = Parts(basename(sys.argv[0]) if prog is None else prog, prefix_chars)
        parts.usage = usage
        parts.description = description
        parts.epilog = epilog
        parts.fromfile_prefix_chars = fromfile_prefix_chars
        if argument_default is not None:
            parts.argument_default = argument_default.held
        parts.resolves = conflict_handler == "resolve"
        parts.allow_abbrev = allow_abbrev
        parts.exit_on_error = exit_on_error
        parts.color = color
        parts.formatter = formatter_class
        if add_help:
            first = "-" if "-" in prefix_chars else prefix_chars[0]
            shown = Argument([f"{first}h", f"{first}{first}help"], SUPPRESS, "help")
            shown.nargs = 0
            shown.default = SUPPRESS
            shown.help = "show this help message and exit"
            parts.add(Action(shown), -1)
        for parent in parents:
            parts.inherit(parent.parts())
        super().__init__(cell(parts), -1, -1)

    @property
    def prog(self) -> str:
        return self.parts().prog

    @prog.setter
    def prog(self, value: str) -> None:
        self.parts().prog = value

    @property
    def usage(self) -> str | None:
        return self.parts().usage

    @usage.setter
    def usage(self, value: str | None) -> None:
        self.parts().usage = value

    @property
    def description(self) -> str | None:
        return self.parts().description

    @description.setter
    def description(self, value: str | None) -> None:
        self.parts().description = value

    @property
    def epilog(self) -> str | None:
        return self.parts().epilog

    @epilog.setter
    def epilog(self, value: str | None) -> None:
        self.parts().epilog = value

    @property
    def allow_abbrev(self) -> bool:
        return self.parts().allow_abbrev

    @allow_abbrev.setter
    def allow_abbrev(self, value: bool) -> None:
        self.parts().allow_abbrev = value

    @property
    def exit_on_error(self) -> bool:
        return self.parts().exit_on_error

    @exit_on_error.setter
    def exit_on_error(self, value: bool) -> None:
        self.parts().exit_on_error = value

    @property
    def color(self) -> bool:
        return self.parts().color

    @color.setter
    def color(self, value: bool) -> None:
        self.parts().color = value

    def add_argument_group(self, title: str | None = None, description: str | None = None) -> _ArgumentGroup:
        parts = self.parts()
        parts.groups.append(Group(title, description))
        return _ArgumentGroup(self.held, len(parts.groups) - 1, -1)

    def add_mutually_exclusive_group(self, *, required: bool = False) -> _MutuallyExclusiveGroup:
        parts = self.parts()
        parts.exclusive.append(Exclusive(required, -1))
        return _MutuallyExclusiveGroup(self.held, -1, len(parts.exclusive) - 1)

    def add_subparsers(
        self,
        *,
        title: str | None = None,
        description: str | None = None,
        prog: str | None = None,
        dest: str = SUPPRESS,
        required: bool = False,
        help: str | None = None,
        metavar: str | None = None,
    ) -> _SubParsersAction:
        parts = self.parts()
        if parts.commands >= 0:
            raise ValueError("cannot have multiple subparser arguments")
        group = 0
        if title is not None or description is not None:
            parts.groups.append(Group("subcommands" if title is None else title, description))
            group = len(parts.groups) - 1
        parts.commands = group
        if prog is None:
            positionals = [action for action in parts.actions if not action.is_option()]
            prog = self.formatter().usage(None, positionals, parts.exclusive, "").strip()
        made = Argument([], dest, "parsers")
        made.nargs = PARSER
        made.required = required
        made.help = help
        made.metavar = metavar
        action = Action(made)
        parts.take(action, group, -1)
        return _SubParsersAction(self.held, action, prog)

    @inner
    def formatter(self) -> HelpFormatter:
        make = self.parts().formatter
        return make(self.parts().prog)

    def format_usage(self) -> str:
        parts = self.parts()
        return self.formatter().usage(parts.usage, parts.actions, parts.exclusive).strip("\n") + "\n"

    def format_help(self) -> str:
        parts = self.parts()
        made = self.formatter()
        for group in parts.groups:
            for action in group.actions:
                made.measure(action)
        whole = made.usage(parts.usage, parts.actions, parts.exclusive) + made.paragraph(parts.description, 0)
        for group in parts.groups:
            whole += made.section(group)
        whole += made.paragraph(parts.epilog, 0)
        whole = few_breaks(whole).strip("\n")
        return "" if whole == "" else whole + "\n"

    def print_usage(self) -> None:
        print(self.format_usage(), end="")

    def print_usage__1(self, file: inout[TextIO]) -> None:
        file.write(self.format_usage())

    def print_usage__file(self, file: inout[TextIO]) -> None:
        file.write(self.format_usage())

    def print_help(self) -> None:
        print(self.format_help(), end="")

    def print_help__1(self, file: inout[TextIO]) -> None:
        file.write(self.format_help())

    def print_help__file(self, file: inout[TextIO]) -> None:
        file.write(self.format_help())

    def exit(self, status: int = 0, message: str | None = None) -> NoReturn:
        if message is not None:
            print(message, end="", file=sys.stderr)
        raise SystemExit(status)

    def error(self, message: str) -> NoReturn:
        print(self.format_usage(), end="", file=sys.stderr)
        self.exit(2, f"{self.parts().prog}: error: {message}\n")

    def parse_args(self, args: list[str] | None = None, namespace: Namespace | None = None) -> Namespace:
        return self.__whole(args, namespace, False)

    def parse_intermixed_args(
        self, args: list[str] | None = None, namespace: Namespace | None = None
    ) -> Namespace:
        return self.__whole(args, namespace, True)

    def parse_known_args(
        self, args: list[str] | None = None, namespace: Namespace | None = None
    ) -> tuple[Namespace, list[str]]:
        return self.__known(args, namespace, False)

    def parse_known_intermixed_args(
        self, args: list[str] | None = None, namespace: Namespace | None = None
    ) -> tuple[Namespace, list[str]]:
        return self.__known(args, namespace, True)

    def __whole(self, args: list[str] | None, namespace: Namespace | None, mixes: bool) -> Namespace:
        found, rest = self.__known(args, namespace, mixes)
        if rest:
            message = f"unrecognized arguments: {' '.join(rest)}"
            if self.exit_on_error:
                self.error(message)
            raise ArgumentError(None, message)
        return found

    def __known(
        self, args: list[str] | None, namespace: Namespace | None, mixes: bool
    ) -> tuple[Namespace, list[str]]:
        parts = self.parts()
        if mixes:
            for action in parts.actions:
                nargs = action.nargs
                if not action.is_option() and (nargs == PARSER or nargs == REMAINDER):
                    raise TypeError(f"parse_intermixed_args: positional arg with nargs={nargs}")
        words = sys.argv[1:] if args is None else args.copy()
        found = Namespace() if namespace is None else namespace
        table = found.table()
        for action in parts.actions:
            if action.dest != SUPPRESS and action.dest not in table and not is_suppressed(action.default):
                table[action.dest] = action.default
        for name, value in parts.defaults.items():
            if name not in table:
                table[name] = value
        if not self.exit_on_error:
            return found, scanned(self, words, found, mixes)
        try:
            return found, scanned(self, words, found, mixes)
        except ArgumentError as error:
            self.error(str(error))


def scanned(parser: ArgumentParser, words: own[list[str]], found: Namespace, mixes: bool) -> list[str]:
    scan = Scan(parser, words, found)
    return scan.run(mixes)


class Option:
    def __init__(self, action: Action | None, name: str, sep: str | None, value: str | None) -> None:
        self.action: Action | None = action
        self.name: str = name
        self.sep: str | None = sep
        self.value: str | None = value


def read_files(words: list[str], chars: str) -> list[str]:
    out: list[str] = []
    for word in words:
        if word == "" or word[0] not in chars:
            out.append(word)
            continue
        try:
            with open(word[1:]) as file:
                lines = file.read().splitlines()
        except OSError as error:
            raise ArgumentError(None, str(error))
        out.extend(read_files(lines, chars))
    return out


@handle
class Shape:
    def __init__(self, letters: str, least: int, most: int) -> None:
        self.letters: str = letters
        self.least: int = least
        self.most: int = most


def shapes_of(action: Action) -> list[Shape]:
    nargs = action.nargs
    dashes = Shape("-", 0, -1)
    if action.is_option():
        if nargs is None:
            return [Shape("A", 1, 1)]
        if isinstance(nargs, int):
            return [Shape("AO", nargs, nargs)]
        if nargs == "?":
            return [Shape("A", 0, 1)]
        if nargs == "*":
            return [Shape("A", 0, -1)]
        if nargs == "+":
            return [Shape("A", 1, -1)]
        return [Shape("AO", 0, -1)]
    if nargs is None:
        return [dashes, Shape("A", 1, 1), Shape("-", 0, -1)]
    if isinstance(nargs, int):
        shapes: list[Shape] = []
        for at in range(nargs):
            shapes.append(Shape("-", 0, -1))
            shapes.append(Shape("A", 1, 1))
        shapes.append(dashes)
        return shapes
    if nargs == "?":
        return [dashes, Shape("A", 0, 1), Shape("-", 0, -1)]
    if nargs == "*":
        return [dashes, Shape("A-", 0, -1)]
    if nargs == "+":
        return [dashes, Shape("A", 1, 1), Shape("A-", 0, -1)]
    if nargs == PARSER:
        return [dashes, Shape("A", 1, 1), Shape("-AO", 0, -1)]
    return [Shape("-AO", 0, -1)]


def matched(shapes: list[Shape], at: int, pattern: str, start: int, ends: inout[list[int]]) -> bool:
    if at == len(shapes):
        return True
    shape = shapes[at]
    stop = start
    while stop < len(pattern) and pattern[stop] in shape.letters and (shape.most < 0 or stop - start < shape.most):
        stop += 1
    while stop - start >= shape.least:
        ends[at] = stop
        if matched(shapes, at + 1, pattern, stop, ends):
            return True
        stop -= 1
    return False


def counts_of(actions: list[Action], pattern: str) -> list[int] | None:
    shapes: list[Shape] = []
    lasts: list[int] = []
    for action in actions:
        shapes.extend(shapes_of(action))
        lasts.append(len(shapes) - 1)
    ends = [0] * len(shapes)
    if not matched(shapes, 0, pattern, 0, ends):
        return None
    counts: list[int] = []
    start = 0
    for last in lasts:
        counts.append(ends[last] - start)
        start = ends[last]
    return counts


class Scan:
    def __init__(self, parser: ArgumentParser, words: own[list[str]], found: Namespace) -> None:
        self.parser: ArgumentParser = parser
        self.words: list[str] = words
        self.found: Namespace = found
        self.pattern: str = ""
        self.options: dict[int, list[Option]] = {}
        self.seen: set[int] = set()
        self.given: set[int] = set()
        self.warned: set[str] = set()
        self.extras: list[str] = []
        self.extra_kinds: str = ""
        self.left: list[str] = []
        self.positionals: list[Action] = []

    def parts(self) -> borrow[Parts]:
        return self.parser.parts()

    def options_like(self, word: str) -> list[Option]:
        parts = self.parts()
        chars = parts.prefix_chars
        front, mark, rest = word.partition("=")
        sep = mark if mark != "" else None
        value = rest if mark != "" else None
        out: list[Option] = []
        if word[1] in chars:
            if parts.allow_abbrev:
                for name, action in parts.options.items():
                    if name.startswith(front):
                        out.append(Option(action, name, sep, value))
            return out
        for name, action in parts.options.items():
            if name == word[:2]:
                out.append(Option(action, name, "", word[2:]))
            elif parts.allow_abbrev and name.startswith(front):
                out.append(Option(action, name, sep, value))
        return out

    def options_in(self, word: str) -> list[Option]:
        parts = self.parts()
        if word == "" or word[0] not in parts.prefix_chars:
            return []
        if word in parts.options:
            return [Option(parts.options[word], word, None, None)]
        if len(word) == 1:
            return []
        front, mark, rest = word.partition("=")
        if mark != "" and front in parts.options:
            return [Option(parts.options[front], front, mark, rest)]
        found = self.options_like(word)
        if found:
            return found
        if (looks_negative(word) and not parts.has_negative) or " " in word:
            return []
        return [Option(None, word, None, None)]

    def read_pattern(self: inout[Self]) -> None:
        kinds: list[str] = []
        for at, word in enumerate(self.words):
            if word == "--":
                kinds.append("-" + "A" * (len(self.words) - at - 1))
                break
            found = self.options_in(word)
            kinds.append("O" if found else "A")
            if found:
                self.options[at] = found
        self.pattern = "".join(kinds)

    def run(self: inout[Self], mixes: bool) -> list[str]:
        chars = self.parts().fromfile_prefix_chars
        if chars is not None:
            self.words = read_files(self.words, chars)
        self.read_pattern()
        self.positionals = [action for action in self.parts().actions if not action.is_option()]
        last = max(self.options, default=-1)
        at = 0
        while at <= last:
            until = at
            while until not in self.options:
                until += 1
            if not mixes and at != until:
                end = self.take_positionals(at)
                if end > at:
                    at = end
                    continue
            if at not in self.options:
                self.extras.extend(self.words[at:until])
                self.extra_kinds += self.pattern[at:until]
                at = until
            at = self.take_option(at)
        if mixes:
            self.extras.extend(self.words[at:])
            self.extra_kinds += self.pattern[at:]
            self.take_mixed()
        else:
            at = self.take_positionals(at)
            self.extras.extend(self.words[at:])
        self.check_required()
        return self.extras + self.left

    def take_mixed(self: inout[Self]) -> None:
        extras, kinds = self.extras.copy(), self.extra_kinds
        self.words = [word for word, kind in zip(extras, kinds) if kind != "O"]
        self.pattern = kinds.replace("O", "")
        taken = self.take_positionals(0)
        self.extras = []
        for word, kind in zip(extras, kinds):
            if kind != "O" and taken > 0:
                taken -= 1
            else:
                self.extras.append(word)

    def count_for(self, action: Action, pattern: str) -> int:
        counts = counts_of([action], pattern)
        if counts is not None:
            return counts[0]
        nargs = action.nargs
        if nargs is None:
            raise ArgumentError(action, "expected one argument")
        if nargs == "?":
            raise ArgumentError(action, "expected at most one argument")
        if nargs == "+":
            raise ArgumentError(action, "expected at least one argument")
        raise ArgumentError(action, f"expected {nargs} argument{'' if nargs == 1 else 's'}")

    def warn(self: inout[Self], name: str, what: str) -> None:
        if name not in self.warned:
            self.warned.add(name)
            print(f"{self.parts().prog}: warning: {what} is deprecated", file=sys.stderr)

    def take_option(self: inout[Self], start: int) -> int:
        found = self.options[start]
        if len(found) > 1:
            names = ", ".join([one.name for one in found])
            raise ArgumentError(None, f"ambiguous option: {self.words[start]} could match {names}")
        action, name, sep, value = found[0].action, found[0].name, found[0].sep, found[0].value
        taken: list[tuple[Action, list[str], str]] = []
        chars = self.parts().prefix_chars
        stop = start + 1
        while True:
            if action is None:
                self.extras.append(self.words[start])
                self.extra_kinds += "O"
                return start + 1
            if value is None:
                count = self.count_for(action, self.pattern[start + 1 :])
                stop = start + 1 + count
                taken.append((action, self.words[start + 1 : stop], name))
                break
            count = self.count_for(action, "A")
            if count == 1:
                taken.append((action, [value], name))
                break
            if count != 0 or name[1] in chars or value == "":
                raise ArgumentError(action, f"ignored explicit argument {value!r}")
            if (sep is not None and sep != "") or value[0] in chars:
                raise ArgumentError(action, f"ignored explicit argument {value!r}")
            taken.append((action, [], name))
            name = name[0] + value[0]
            if name not in self.parts().options:
                self.extras.append(name[0] + value)
                self.extra_kinds += "O"
                break
            action = self.parts().options[name]
            value = value[1:]
            sep = ""
            if value == "":
                sep = value = None
            elif value[0] == "=":
                sep = "="
                value = value[1:]
        for one, words, option in taken:
            if one.about().deprecated:
                self.warn(option, f"option '{option}'")
            self.take(one, words, option)
        return stop

    def take_positionals(self: inout[Self], start: int) -> int:
        pattern = self.pattern[start:]
        counts: list[int] = []
        for size in range(len(self.positionals), 0, -1):
            found = counts_of(self.positionals[:size], pattern)
            if found is not None:
                counts = found
                end = sum(counts)
                if end < len(pattern) and pattern[end] == "O":
                    while counts and counts[-1] == 0:
                        counts.pop()
                break
        at = start
        ready = self.positionals[: len(counts)]
        for action, count in zip(ready, counts):
            words = self.words[at : at + count]
            kinds = self.pattern[at : at + count]
            if action.nargs == PARSER:
                if kinds.startswith("-"):
                    words.remove("--")
            elif action.nargs != REMAINDER and "-" in kinds:
                words.remove("--")
            at += count
            if words and action.about().deprecated:
                self.warn(action.dest, f"argument '{action.dest}'")
            self.take(action, words, "")
        self.positionals = self.positionals[len(counts) :]
        return at

    def take(self: inout[Self], action: Action, words: list[str], option: str) -> None:
        self.seen.add(action.number)
        value = self.values_of(action, words)
        if action.is_option() or words:
            self.given.add(action.number)
            for group in self.parts().exclusive:
                if action.number in [one.number for one in group.actions]:
                    for other in group.actions:
                        if other.number != action.number and other.number in self.given:
                            raise ArgumentError(action, f"not allowed with argument {name_of_argument(other)}")
        if not is_suppressed(value):
            self.act(action, value, option)

    def act(self: inout[Self], action: Action, value: Any, option: str) -> None:
        about = action.about()
        how, dest = about.how, about.dest
        table = self.found.table()
        if how == "store":
            table[dest] = value
        elif how == "store_const" or how == "store_true" or how == "store_false":
            table[dest] = about.const
        elif how == "boolean_optional":
            table[dest] = not option.startswith("--no-")
        elif how == "append" or how == "append_const" or how == "extend":
            rows: list[Any] = []
            if dest in table and table[dest].value is not None:
                rows = any_rows(table[dest])
            if how == "extend":
                rows.extend(any_rows(value))
            else:
                rows.append(value if how == "append" else about.const)
            table[dest] = rows
        elif how == "count":
            before = 0 if dest not in table or table[dest].value is None else seen_int(table[dest])
            table[dest] = before + 1
        elif how == "help":
            self.parser.print_help()
            self.parser.exit()
        elif how == "version":
            shown = self.parser.formatter().paragraph(about.version, 0).strip("\n")
            print(shown)
            self.parser.exit()
        elif how == "parsers":
            self.run_command(action, [str(one) for one in any_rows(value)])

    def run_command(self: inout[Self], action: Action, words: list[str]) -> None:
        about = action.about()
        name = words[0]
        if about.dest != SUPPRESS:
            self.found.table()[about.dest] = name
        if name not in about.names:
            raise ArgumentError(action, f"unknown parser {name!r} (choices: {', '.join(about.names)})")
        if name in about.old_names:
            self.warn(name, f"command '{name}'")
        command = self.parts().parsers[about.names[name]]
        found, rest = command.parse_known_args(words[1:])
        table = self.found.table()
        for key, value in found.table().items():
            table[key] = value
        self.left.extend(rest)

    def values_of(self, action: Action, words: list[str]) -> Any:
        nargs = action.nargs
        if not words and nargs == "?":
            value = action.const if action.is_option() else action.default
            held = value.value
            if isinstance(held, str) and held != SUPPRESS:
                return self.converted(action, held)
            return value
        if not words and nargs == "*" and not action.is_option():
            return action.default if action.default.value is not None else []
        if len(words) == 1 and (nargs is None or nargs == "?"):
            value = self.converted(action, words[0])
            self.check(action, value)
            return value
        rows: list[Any] = []
        for word in words:
            rows.append(self.converted(action, word))
        for at, row in enumerate(rows):
            if nargs != REMAINDER and (nargs != PARSER or at == 0):
                self.check(action, row)
        return rows

    def converted(self, action: Action, text: str) -> Any:
        about = action.about()
        if about.converts is None:
            return text
        make = about.converts
        try:
            return make(text)
        except ArgumentTypeError as error:
            raise ArgumentError(action, str(error))
        except (TypeError, ValueError):
            raise ArgumentError(action, f"invalid {about.kind} value: {text!r}")

    def check(self, action: Action, value: Any) -> None:
        if not action.has_choices():
            return
        about = action.about()
        if about.how == "parsers":
            if str(value) in about.names:
                return
        elif value in about.choices:
            return
        shown = ", ".join([repr(choice) for choice in action.listed_choices()])
        raise ArgumentError(action, f"invalid choice: {str(value)!r} (choose from {shown})")

    def check_required(self: inout[Self]) -> None:
        table = self.found.table()
        needed: list[str] = []
        for action in self.parts().actions:
            if action.number in self.seen:
                continue
            about = action.about()
            if about.required:
                needed.append(f"{name_of_argument(action)}")
                continue
            held = about.default.value
            if isinstance(held, str) and about.dest in table and table[about.dest] == about.default:
                table[about.dest] = self.converted(action, held)
        if needed:
            raise ArgumentError(None, f"the following arguments are required: {', '.join(needed)}")
        for group in self.parts().exclusive:
            if group.required and not any(action.number in self.given for action in group.actions):
                names = [f"{name_of_argument(action)}" for action in group.actions if action.help != SUPPRESS]
                raise ArgumentError(None, f"one of the arguments {' '.join(names)} is required")
