from collections.abc import Iterator
from typing import Self

from typethon import borrow, inout, own

DEFAULTSECT = "DEFAULT"
MAX_INTERPOLATION_DEPTH = 10
MAX_INDENT = 9223372036854775807
SEPARATOR = "\x00"
NAME_TRIED = " A-b_C d.E\xdf "


class Error(Exception):
    message: str

    def __init__(self, msg: str = "") -> None:
        super().__init__(msg)
        self.message: str = msg

    def __str__(self) -> str:
        return self.message

    def __repr__(self) -> str:
        return self.message


class NoSectionError(Error):
    section: str

    def __init__(self, section: str) -> None:
        super().__init__(f"No section: {section!r}")
        self.section: str = section
        self._BaseException__quoted = f"({section!r},)"


class DuplicateSectionError(Error):
    section: str
    source: str | None
    lineno: int | None

    def __init__(self, section: str, source: str | None = None, lineno: int | None = None) -> None:
        text = repr(section) + " already exists"
        if source is None:
            text = "Section " + text
        else:
            where = ""
            if lineno is not None:
                where = f" [line {lineno:2d}]"
            text = "While reading from " + repr(source) + where + ": section " + text
        super().__init__(text)
        self.section: str = section
        self.source: str | None = source
        self.lineno: int | None = lineno
        self._BaseException__quoted = f"({section!r}, {source!r}, {lineno!r})"


class DuplicateOptionError(Error):
    section: str
    option: str
    source: str | None
    lineno: int | None

    def __init__(self, section: str, option: str, source: str | None = None, lineno: int | None = None) -> None:
        text = repr(option) + " in section " + repr(section) + " already exists"
        if source is None:
            text = "Option " + text
        else:
            where = ""
            if lineno is not None:
                where = f" [line {lineno:2d}]"
            text = "While reading from " + repr(source) + where + ": option " + text
        super().__init__(text)
        self.section: str = section
        self.option: str = option
        self.source: str | None = source
        self.lineno: int | None = lineno
        self._BaseException__quoted = f"({section!r}, {option!r}, {source!r}, {lineno!r})"


class NoOptionError(Error):
    option: str
    section: str

    def __init__(self, option: str, section: str) -> None:
        super().__init__(f"No option {option!r} in section: {section!r}")
        self.option: str = option
        self.section: str = section
        self._BaseException__quoted = f"({option!r}, {section!r})"


class InterpolationError(Error):
    option: str
    section: str

    def __init__(self, option: str, section: str, msg: str) -> None:
        super().__init__(msg)
        self.option: str = option
        self.section: str = section
        self._BaseException__quoted = f"({option!r}, {section!r}, {msg!r})"


class InterpolationMissingOptionError(InterpolationError):
    reference: str

    def __init__(self, option: str, section: str, rawval: str, reference: str) -> None:
        super().__init__(
            option,
            section,
            f"Bad value substitution: option {option!r} in section {section!r} contains an interpolation key "
            f"{reference!r} which is not a valid option name. Raw value: {rawval!r}",
        )
        self.reference: str = reference
        self._BaseException__quoted = f"({option!r}, {section!r}, {rawval!r}, {reference!r})"


class InterpolationSyntaxError(InterpolationError):
    pass


class InterpolationDepthError(InterpolationError):
    def __init__(self, option: str, section: str, rawval: str) -> None:
        super().__init__(
            option,
            section,
            f"Recursion limit exceeded in value substitution: option {option!r} in section {section!r} contains "
            f"an interpolation key which cannot be substituted in {MAX_INTERPOLATION_DEPTH} steps. "
            f"Raw value: {rawval!r}",
        )
        self._BaseException__quoted = f"({option!r}, {section!r}, {rawval!r})"


class ParsingError(Error):
    source: str
    errors: list[tuple[int, str]]

    def __init__(self, source: str) -> None:
        super().__init__(f"Source contains parsing errors: {source!r}")
        self.source: str = source
        self._BaseException__quoted = f"({source!r},)"
        self.errors: list[tuple[int, str]] = []

    def append(self: inout[Self], lineno: int, line: str) -> None:
        self.errors.append((lineno, line))
        self.message += f"\n\t[line {lineno:2d}]: {line}"


class MissingSectionHeaderError(ParsingError):
    lineno: int
    line: str

    def __init__(self, filename: str, lineno: int, line: str) -> None:
        super().__init__(filename)
        self.message = f"File contains no section headers.\nfile: {filename!r}, line: {lineno}\n{line!r}"
        self.lineno: int = lineno
        self.line: str = line
        self._BaseException__quoted = f"({filename!r}, {lineno}, {line!r})"


class Expansion:
    def __init__(
        self, option: str, section: str, rawval: str, values: own[dict[str, str]], spelled: own[dict[str, str]]
    ) -> None:
        self.option: str = option
        self.section: str = section
        self.rawval: str = rawval
        self.values: dict[str, str] = values
        self.spelled: dict[str, str] = spelled


def references(text: str) -> list[str]:
    out: list[str] = []
    i = text.find("%(")
    while i >= 0:
        close = text.find(")", i + 2)
        if close > i + 2:
            out.append(text[i + 2 : close])
        i = text.find("%(", i + 1)
    return out


def reference_end(rest: str) -> int:
    close = rest.find(")", 2)
    if close > 2 and rest[close + 1 : close + 2] == "s":
        return close + 2
    return -1


def interpolate_percent(ex: Expansion, accum: inout[list[str]], rest: str, depth: int) -> str:
    c = rest[1:2]
    if c == "%":
        accum.append("%")
        return rest[2:]
    if c != "(":
        raise InterpolationSyntaxError(ex.option, ex.section, f"'%' must be followed by '%' or '(', found: {rest!r}")
    end = reference_end(rest)
    if end < 0:
        raise InterpolationSyntaxError(ex.option, ex.section, f"bad interpolation variable reference {rest!r}")
    var = ex.spelled.get(rest[2 : end - 2], "")
    if var not in ex.values:
        raise InterpolationMissingOptionError(ex.option, ex.section, ex.rawval, var)
    value = ex.values[var]
    if "%" in value:
        interpolate_some(ex, accum, value, depth + 1)
    else:
        accum.append(value)
    return rest[end:]


def interpolate_some(ex: Expansion, accum: inout[list[str]], text: str, depth: int) -> None:
    if depth > MAX_INTERPOLATION_DEPTH:
        raise InterpolationDepthError(ex.option, ex.section, ex.rawval)
    rest = text
    while rest != "":
        p = rest.find("%")
        if p < 0:
            accum.append(rest)
            return
        if p > 0:
            accum.append(rest[:p])
            rest = rest[p:]
        rest = interpolate_percent(ex, accum, rest, depth)


def expand_value(
    section: str, option: str, text: str, raw: str, values: dict[str, str], spelled: dict[str, str]
) -> str:
    ex = Expansion(option, section, raw, values.copy(), spelled.copy())
    out: list[str] = []
    interpolate_some(ex, out, text, 1)
    return "".join(out)


def strip_references(text: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(text):
        if text[i] == "%" and text[i + 1 : i + 2] == "(":
            close = text.find(")", i + 2)
            if close > i + 2 and text[close + 1 : close + 2] == "s":
                i = close + 2
                continue
        out.append(text[i])
        i += 1
    return "".join(out)


def check_interpolation(value: str) -> None:
    left = strip_references(value.replace("%%", ""))
    if "%" in left:
        raise ValueError(f"invalid interpolation syntax in {value!r} at position {left.find('%')}")


def to_boolean(text: str) -> bool:
    low = text.lower()
    if low == "1" or low == "yes" or low == "true" or low == "on":
        return True
    if low == "0" or low == "no" or low == "false" or low == "off":
        return False
    raise ValueError(f"Not a boolean: {text}")


def lines_of(text: str) -> list[str]:
    parts = text.split("\n")
    lines = [part + "\n" for part in parts[:-1]]
    if parts[-1] != "":
        lines.append(parts[-1])
    return lines


def name_of(f: TextIO) -> str:
    try:
        return f.name
    except AttributeError:
        return "<???>"


def indent_of(line: str) -> int:
    for i in range(len(line)):
        if not line[i].isspace():
            return i
    return 0


def header_end(value: str) -> int:
    if value[:1] != "[":
        return -1
    close = value.rfind("]")
    return close if close >= 2 else -1


def delimiter_at(value: str) -> int:
    for i in range(len(value)):
        if value[i] == "=" or value[i] == ":":
            return i
    return -1


def inline_start(line: str, prefixes: list[str]) -> int:
    start = MAX_INDENT
    positions = [-1 for _ in prefixes]
    alive = [True for _ in prefixes]
    count = len(prefixes)
    while start == MAX_INDENT and count > 0:
        for i in range(len(prefixes)):
            if not alive[i]:
                continue
            index = line.find(prefixes[i], positions[i] + 1)
            if index == -1:
                alive[i] = False
                count -= 1
                continue
            positions[i] = index
            if index == 0 or (index > 0 and line[index - 1].isspace()):
                start = min(start, index)
    return start


def visible(line: str, prefixes: list[str]) -> tuple[str, bool]:
    start = MAX_INDENT
    if len(prefixes) > 0:
        start = inline_start(line, prefixes)
    stripped = line.strip()
    if stripped.startswith("#") or stripped.startswith(";"):
        start = 0
    plain = start == MAX_INDENT
    return (line if plain else line[:start]).strip(), plain


@handle
class BasicInterpolation:
    def __repr__(self) -> str:
        return "<configparser.BasicInterpolation object>"


class Reading:
    def __init__(self, source: str) -> None:
        self.source: str = source
        self.pending: dict[str, list[str]] = {}
        self.owners: dict[str, str] = {}
        self.added: set[str] = set()
        self.problems: list[tuple[int, str]] = []


class SectionProxy:
    name: str

    def __init__(
        self,
        *,
        _name: str,
        _names: own[list[str]],
        _raw: own[dict[str, str]],
        _cooked: bool,
        _spelled: own[dict[str, str]],
        _tried: str,
    ) -> None:
        self.name: str = _name
        self._names: list[str] = _names
        self._raw: dict[str, str] = _raw
        self._cooked: bool = _cooked
        self._spelled: dict[str, str] = _spelled
        self._tried: str = _tried

    @inner
    def _key(self, option: str) -> str:
        if self._tried == NAME_TRIED or option in self._raw:
            return option
        if self._tried == NAME_TRIED.lower():
            return option.lower()
        raise NotImplementedError(
            "a section finds a name that `optionxform` keeps or lowers; write `cfg.get(section, option)`"
        )

    def __getitem__(self, key: str) -> str:
        found = self.get(key)
        if found is None:
            raise KeyError(key)
        return found

    def __contains__(self, key: str) -> bool:
        return self._key(key) in self._raw

    def __len__(self) -> int:
        return len(self._names)

    def __iter__(self) -> Iterator[str]:
        for key in self._names:
            yield key

    def get(self, option: str, fallback: str | None = None, *, raw: bool = False) -> str | None:
        key = self._key(option)
        if key not in self._raw:
            return fallback
        text = self._raw[key]
        if raw or not self._cooked:
            return text
        return expand_value(self.name, key, text, text, self._raw, self._spelled)

    def getint(self, option: str, fallback: int | None = None, *, raw: bool = False) -> int | None:
        text = self.get(option, None, raw=raw)
        if text is None:
            return fallback
        return int(text)

    def getfloat(self, option: str, fallback: float | None = None, *, raw: bool = False) -> float | None:
        text = self.get(option, None, raw=raw)
        if text is None:
            return fallback
        return float(text)

    def getboolean(self, option: str, fallback: bool | None = None, *, raw: bool = False) -> bool | None:
        text = self.get(option, None, raw=raw)
        if text is None:
            return fallback
        return to_boolean(text)

    @inner
    def as_table(self) -> dict[str, str]:
        return dict(self.items())

    def keys(self) -> list[str]:
        return list(self._names)

    def values(self) -> list[str]:
        out: list[str] = []
        for key in self._names:
            found = self.get(key)
            if found is not None:
                out.append(found)
        return out

    def items(self) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for key in self._names:
            found = self.get(key)
            if found is not None:
                out.append((key, found))
        return out


def names_in[F: (str, list[str], tuple[str, ...], PathLike[str])](given: F) -> list[str]:
    if isinstance(given, list):
        return list(given)
    elif isinstance(given, tuple):
        return list(given)
    else:
        return [fspath(given)]


class RawConfigParser:
    default_section: str

    def __init__(
        self,
        defaults: dict[str, str] | None = None,
        *,
        strict: bool = True,
        empty_lines_in_values: bool = True,
        default_section: str = DEFAULTSECT,
        inline_comment_prefixes: tuple[str, ...] | None = None,
        interpolation: BasicInterpolation | None = BasicInterpolation(),
    ) -> None:
        self._expands: bool = interpolation is not None
        self._data: dict[str, dict[str, str]] = {}
        self._base: dict[str, str] = {}
        self.default_section: str = default_section
        self._strict: bool = strict
        self._empty_lines: bool = empty_lines_in_values
        self._inline: list[str] = []
        if inline_comment_prefixes is not None:
            self._inline = list(inline_comment_prefixes)
        if defaults is not None:
            for key in defaults:
                name = self.optionxform(key)
                if strict and name in self._base and self._reads_defaults():
                    raise DuplicateOptionError(default_section, name, "<dict>")
                self._base[name] = defaults[key]

    @inner
    def _cooked(self) -> bool:
        return False

    @inner
    def _reads_defaults(self) -> bool:
        return False

    def optionxform(self, optionstr: str) -> str:
        return optionstr.lower()

    def defaults(self) -> borrow[dict[str, str]]:
        return self._base

    def sections(self) -> list[str]:
        return [name for name in self._data]

    def add_section(self: inout[Self], section: str) -> None:
        if section == self.default_section:
            raise ValueError(f"Invalid section name: {section!r}")
        if section in self._data:
            raise DuplicateSectionError(section)
        self._data[section] = {}

    def has_section(self, section: str) -> bool:
        return section in self._data

    def options(self, section: str) -> list[str]:
        if section not in self._data:
            raise NoSectionError(section)
        names = [key for key in self._data[section]]
        for key in self._base:
            if key not in self._data[section]:
                names.append(key)
        return names

    @inner
    def _unified(self, section: str, vars: dict[str, str] | None) -> dict[str, str]:
        merged: dict[str, str] = {}
        for key in self._base:
            merged[key] = self._base[key]
        if section in self._data:
            for key in self._data[section]:
                merged[key] = self._data[section][key]
        if vars is not None:
            for key in vars:
                merged[self.optionxform(key)] = vars[key]
        return merged

    @inner
    def _spelled(self, values: dict[str, str]) -> dict[str, str]:
        out: dict[str, str] = {}
        for key in values:
            for name in references(values[key]):
                out[name] = self.optionxform(name)
        return out

    @inner
    def _raw_of(self, section: str, option: str, fallback: str) -> str:
        if section in self._data and option in self._data[section]:
            return self._data[section][option]
        if option in self._base:
            return self._base[option]
        return fallback

    @inner
    def _found(self, section: str, option: str, raw: bool, vars: dict[str, str] | None) -> str | None:
        if section != self.default_section and section not in self._data:
            return None
        values = self._unified(section, vars)
        key = self.optionxform(option)
        if key not in values:
            return None
        text = values[key]
        if raw or not self._cooked():
            return text
        return expand_value(section, key, text, self._raw_of(section, key, text), values, self._spelled(values))

    def get(self, section: str, option: str, *, raw: bool = False, vars: dict[str, str] | None = None) -> str:
        found = self._found(section, option, raw, vars)
        if found is not None:
            return found
        if section != self.default_section and section not in self._data:
            raise NoSectionError(section)
        raise NoOptionError(self.optionxform(option), section)

    def get__fallback[T](
        self,
        section: str,
        option: str,
        *,
        raw: bool = False,
        vars: dict[str, str] | None = None,
        fallback: own[T],
    ) -> str | T:
        found = self._found(section, option, raw, vars)
        return fallback if found is None else found

    def getint(self, section: str, option: str, *, raw: bool = False, vars: dict[str, str] | None = None) -> int:
        return int(self.get(section, option, raw=raw, vars=vars))

    def getint__fallback[T](
        self,
        section: str,
        option: str,
        *,
        raw: bool = False,
        vars: dict[str, str] | None = None,
        fallback: own[T],
    ) -> int | T:
        found = self._found(section, option, raw, vars)
        return fallback if found is None else int(found)

    def getfloat(self, section: str, option: str, *, raw: bool = False, vars: dict[str, str] | None = None) -> float:
        return float(self.get(section, option, raw=raw, vars=vars))

    def getfloat__fallback[T](
        self,
        section: str,
        option: str,
        *,
        raw: bool = False,
        vars: dict[str, str] | None = None,
        fallback: own[T],
    ) -> float | T:
        found = self._found(section, option, raw, vars)
        return fallback if found is None else float(found)

    def getboolean(self, section: str, option: str, *, raw: bool = False, vars: dict[str, str] | None = None) -> bool:
        return to_boolean(self.get(section, option, raw=raw, vars=vars))

    def getboolean__fallback[T](
        self,
        section: str,
        option: str,
        *,
        raw: bool = False,
        vars: dict[str, str] | None = None,
        fallback: own[T],
    ) -> bool | T:
        found = self._found(section, option, raw, vars)
        return fallback if found is None else to_boolean(found)

    def items__0(self) -> list[tuple[str, SectionProxy]]:
        return [(name, self._proxy(name)) for name in self]

    def keys(self) -> list[str]:
        return list(self)

    def values(self) -> list[SectionProxy]:
        return [self._proxy(name) for name in self]

    def items(self, section: str, raw: bool = False, vars: dict[str, str] | None = None) -> list[tuple[str, str]]:
        merged: dict[str, str] = {}
        for key in self._base:
            merged[key] = self._base[key]
        if section in self._data:
            for key in self._data[section]:
                merged[key] = self._data[section][key]
        elif section != self.default_section:
            raise NoSectionError(section)
        keys = [key for key in merged]
        if vars is not None:
            for key in vars:
                merged[self.optionxform(key)] = vars[key]
        spelled = self._spelled(merged)
        out: list[tuple[str, str]] = []
        for key in keys:
            text = merged[key]
            if not raw and self._cooked():
                text = expand_value(section, key, text, self._raw_of(section, key, text), merged, spelled)
            out.append((key, text))
        return out

    def has_option(self, section: str, option: str) -> bool:
        key = self.optionxform(option)
        if section == "" or section == self.default_section:
            return key in self._base
        if section not in self._data:
            return False
        return key in self._data[section] or key in self._base

    @inner
    def _put(self: inout[Self], section: str, option: str, value: str) -> None:
        if section == self.default_section:
            self._base[option] = value
        else:
            self._data[section][option] = value

    def set(self: inout[Self], section: str, option: str, value: str) -> None:
        if self._cooked() and value != "":
            check_interpolation(value)
        if section == "" or section == self.default_section:
            self._base[self.optionxform(option)] = value
        elif section in self._data:
            self._data[section][self.optionxform(option)] = value
        else:
            raise NoSectionError(section)

    def remove_option(self: inout[Self], section: str, option: str) -> bool:
        key = self.optionxform(option)
        if section == "" or section == self.default_section:
            existed = key in self._base
            if existed:
                del self._base[key]
            return existed
        if section not in self._data:
            raise NoSectionError(section)
        existed = key in self._data[section]
        if existed:
            del self._data[section][key]
        return existed

    def remove_section(self: inout[Self], section: str) -> bool:
        existed = section in self._data
        if existed:
            del self._data[section]
        return existed

    @inner
    def _proxy(self, name: str) -> SectionProxy:
        names = list(self._base)
        if name != self.default_section:
            names = self.options(name)
        raw = self._unified(name, None)
        spelled = self._spelled(raw)
        tried = self.optionxform(NAME_TRIED)
        return SectionProxy(
            _name=name,
            _names=names,
            _raw=raw,
            _cooked=self._cooked(),
            _spelled=spelled,
            _tried=tried,
        )

    def __getitem__(self, key: str) -> SectionProxy:
        if key != self.default_section and key not in self._data:
            raise KeyError(key)
        return self._proxy(key)

    def __setitem__(self: inout[Self], key: str, value: own[dict[str, str]]) -> None:
        if key == self.default_section:
            self._base.clear()
        elif key in self._data:
            self._data[key].clear()
        self.read_dict({key: value})

    def __delitem__(self: inout[Self], key: str) -> None:
        if key == self.default_section:
            raise ValueError("Cannot remove the default section.")
        if key not in self._data:
            raise KeyError(key)
        del self._data[key]

    def __contains__(self, key: str) -> bool:
        return key == self.default_section or key in self._data

    def __len__(self) -> int:
        return len(self._data) + 1

    def __iter__(self) -> Iterator[str]:
        yield self.default_section
        for name in self._data:
            yield name

    def read[F: (str, list[str], tuple[str, ...], PathLike[str])](self: inout[Self], filenames: F, encoding: str | None = None) -> list[str]:
        done: list[str] = []
        for filename in names_in(filenames):
            try:
                with open(filename, encoding=encoding if encoding is not None else "utf-8") as fp:
                    text = fp.read()
            except OSError:
                continue
            self._parse(lines_of(text), filename)
            done.append(filename)
        return done

    def read_file(self: inout[Self], f: inout[TextIO], source: str | None = None) -> None:
        shown = name_of(f) if source is None else source
        self._parse(lines_of(f.read()), shown)

    def read_string(self: inout[Self], string: str, source: str = "<string>") -> None:
        self._parse(lines_of(string), source)

    def read_dict(self: inout[Self], dictionary: dict[str, dict[str, str]], source: str = "<dict>") -> None:
        added: set[str] = set()
        for section in dictionary:
            try:
                self.add_section(section)
            except (DuplicateSectionError, ValueError):
                if self._strict and section in added:
                    raise
            added.add(section)
            for name in dictionary[section]:
                key = self.optionxform(name)
                if self._strict and section + SEPARATOR + key in added:
                    raise DuplicateOptionError(section, key, source)
                added.add(section + SEPARATOR + key)
                self.set(section, key, dictionary[section][name])

    def write(self, fp: inout[TextIO], space_around_delimiters: bool = True) -> None:
        fp.write(self._format_ini(space_around_delimiters))

    @inner
    def _join_pending(self: inout[Self], rd: Reading) -> None:
        for at in rd.pending:
            joined = "\n".join(rd.pending[at]).rstrip()
            section = rd.owners[at]
            self._put(section, at[len(section) + 1 :], joined)

    @inner
    def _parse(self: inout[Self], lines: list[str], fpname: str) -> None:
        rd = Reading(fpname)
        try:
            self._scan(lines, rd)
        finally:
            self._join_pending(rd)
        if len(rd.problems) > 0:
            error = ParsingError(rd.source)
            for lineno, line in rd.problems:
                error.append(lineno, line)
            raise error

    @inner
    def _scan(self: inout[Self], lines: list[str], rd: inout[Reading]) -> None:
        sectname = ""
        in_section = False
        optname = ""
        lineno = 0
        indent_level = 0
        for line in lines:
            lineno += 1
            value, plain = visible(line, self._inline)
            at = sectname + SEPARATOR + optname
            if value == "":
                if self._empty_lines:
                    if plain and in_section and optname != "":
                        rd.pending[at].append("")
                else:
                    indent_level = MAX_INDENT
                continue
            cur_indent = indent_of(line)
            if in_section and optname != "" and cur_indent > indent_level:
                rd.pending[at].append(value)
                continue
            indent_level = cur_indent
            close = header_end(value)
            if close >= 0:
                sectname = value[1:close]
                in_section = True
                self._enter_section(rd, sectname, lineno)
                optname = ""
            elif not in_section:
                raise MissingSectionHeaderError(rd.source, lineno, line)
            else:
                optname = self._option_line(rd, sectname, optname, value, lineno)
                if delimiter_at(value) <= 0:
                    rd.problems.append((lineno, repr(line)))

    @inner
    def _enter_section(self: inout[Self], rd: inout[Reading], sectname: str, lineno: int) -> None:
        if sectname in self._data:
            if self._strict and "s" + sectname in rd.added:
                raise DuplicateSectionError(sectname, rd.source, lineno)
            rd.added.add("s" + sectname)
        elif sectname != self.default_section:
            self._data[sectname] = {}
            rd.added.add("s" + sectname)

    def _option_line(
        self: inout[Self], rd: inout[Reading], sectname: str, previous: str, value: str, lineno: int
    ) -> str:
        delim = delimiter_at(value)
        if delim < 0:
            return previous
        name = self.optionxform(value[:delim].rstrip())
        key = "o" + sectname + SEPARATOR + name
        if self._strict and key in rd.added:
            raise DuplicateOptionError(sectname, name, rd.source, lineno)
        rd.added.add(key)
        at = sectname + SEPARATOR + name
        self._put(sectname, name, "")
        rd.pending[at] = [value[delim + 1 :].strip()]
        rd.owners[at] = sectname
        return name

    @inner
    def _format_ini(self, space_around_delimiters: bool = True) -> str:
        delimiter = " = " if space_around_delimiters else "="
        out: list[str] = []
        if len(self._base) > 0:
            self._format_section(out, self.default_section, self._base, delimiter)
        for name in self._data:
            self._format_section(out, name, self._data[name], delimiter)
        return "".join(out)

    @inner
    def _format_section(self, out: inout[list[str]], name: str, items: dict[str, str], delimiter: str) -> None:
        out.append(f"[{name}]\n")
        for key in items:
            text = items[key].replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\n\t")
            out.append(f"{key}{delimiter}{text}\n")
        out.append("\n")


class ConfigParser(RawConfigParser):
    @inner
    def _cooked(self) -> bool:
        return self._expands

    @inner
    def _reads_defaults(self) -> bool:
        return True


__all__ = [
    "BasicInterpolation",
    "DEFAULTSECT",
    "MAX_INTERPOLATION_DEPTH",
    "ConfigParser",
    "DuplicateOptionError",
    "DuplicateSectionError",
    "Error",
    "InterpolationDepthError",
    "InterpolationError",
    "InterpolationMissingOptionError",
    "InterpolationSyntaxError",
    "MissingSectionHeaderError",
    "NoOptionError",
    "NoSectionError",
    "ParsingError",
    "RawConfigParser",
    "SectionProxy",
]

__lacks__ = {
    "ExtendedInterpolation": "a parser expands `%(name)s`, or nothing with `interpolation=None`",
    "LegacyInterpolation": "Python has removed it; a parser expands `%(name)s`",
    "ConverterMapping": "convert the text that `cfg.get(section, option)` gives",
}
