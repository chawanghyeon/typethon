import ast
from collections.abc import Container
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.json.crossing import flag_masks, flag_words
from typethon.libraries.pydantic.fields import SIZED, Config, FieldDecl, FieldOf, Fitted, ModelDecl, core_of, kind_of
from typethon.libraries.pydantic.source import GIVEN, parsed, validated, was_marked
from typethon.syntax.annotation_parts import generic_name, union_parts
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import string_literal
from typethon.syntax.new_nodes import called_method
from typethon.syntax.walk import copied
from typethon.validate.dataclass_shape import flag_value

ENV_METHOD = "model_settings_env"
OPTIONS = ("env_prefix", "env_file", "env_file_encoding", "case_sensitive", "env_ignore_empty")
REFUSED = {
    "env_nested_delimiter": "splits one variable into the fields of a nested model; give the value as JSON",
    "secrets_dir": "reads files of a folder as values, which typethon does not do",
    "env_parse_none_str": "turns a text into `None`, which typethon does not do",
    "env_parse_enums": "parses enum names, which typethon does not do",
    "nested_model_default_partial_update": "merges a nested default, which typethon does not do",
    "settings_customise_sources": "chooses the sources of a field, which typethon does not do",
}
SETTINGS_SUPPORT = r"""
class SettingsError(ValueError):
    pass


def _dotenv_blanks(text: str, start: int) -> int:
    i = start
    while i < len(text) and (text[i] == " " or text[i] == "\t"):
        i += 1
    return i


def _dotenv_newline(text: str, start: int) -> int:
    if start < len(text) and text[start] == "\r" and start + 1 < len(text) and text[start + 1] == "\n":
        return start + 2
    if start < len(text) and (text[start] == "\n" or text[start] == "\r"):
        return start + 1
    return start


def _dotenv_rest(text: str, start: int) -> int:
    i = start
    while i < len(text) and text[i] != "\n" and text[i] != "\r":
        i += 1
    return _dotenv_newline(text, i)


def _dotenv_close(text: str, start: int, quote: str) -> int:
    i = start
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            i += 2
        elif text[i] == quote:
            return i
        else:
            i += 1
    return -1


def _dotenv_escape(c: str, double: bool) -> str:
    if c == "\\" or c == "'":
        return c
    if not double:
        return ""
    if c == '"':
        return '"'
    if c == "a":
        return "\a"
    if c == "b":
        return "\b"
    if c == "f":
        return "\f"
    if c == "n":
        return "\n"
    if c == "r":
        return "\r"
    if c == "t":
        return "\t"
    if c == "v":
        return "\v"
    return ""


def _dotenv_unescape(raw: str, double: bool) -> str:
    out: list[str] = []
    i = 0
    while i < len(raw):
        mapped = ""
        if raw[i] == "\\" and i + 1 < len(raw):
            mapped = _dotenv_escape(raw[i + 1], double)
        if mapped != "":
            out.append(mapped)
            i += 2
        else:
            out.append(raw[i])
            i += 1
    return "".join(out)


def _dotenv_plain(raw: str) -> str:
    i = 0
    while i < len(raw):
        if raw[i].isspace():
            j = i
            while j < len(raw) and raw[j].isspace():
                j += 1
            if j < len(raw) and raw[j] == "#":
                return raw[:i].rstrip()
            i = j
        else:
            i += 1
    return raw.rstrip()


def _dotenv_lookup(name: str, lowered: bool, found: dict[str, str]) -> str | None:
    key = name.lower() if lowered else name
    if key in found:
        return found[key]
    return os.environ.get(name)


def _dotenv_expand(value: str, lowered: bool, found: dict[str, str]) -> str:
    out: list[str] = []
    i = 0
    while i < len(value):
        end = -1
        if value[i] == "$" and i + 1 < len(value) and value[i + 1] == "{":
            end = value.find("}", i + 2)
        body = value[i + 2 : end] if end >= 0 else ""
        cut = body.find(":")
        if end < 0 or (cut >= 0 and body[cut : cut + 2] != ":-"):
            out.append(value[i])
            i += 1
        else:
            name = body if cut < 0 else body[:cut]
            default = "" if cut < 0 else body[cut + 2 :]
            held = _dotenv_lookup(name, lowered, found)
            out.append(default if held is None else held)
            i = end + 1
    return "".join(out)


def _dotenv_store(text: str, start: int, key: str, lowered: bool, found: inout[dict[str, str]]) -> int:
    first = text[start] if start < len(text) else ""
    value = ""
    stop = start
    if first == "'" or first == '"':
        end = _dotenv_close(text, start + 1, first)
        if end < 0:
            return _dotenv_rest(text, start)
        stop = _dotenv_blanks(text, end + 1)
        if stop < len(text) and text[stop] != "\n" and text[stop] != "\r" and text[stop] != "#":
            return _dotenv_rest(text, stop)
        value = _dotenv_unescape(text[start + 1 : end], first == '"')
        stop = _dotenv_rest(text, stop)
    else:
        end = start
        while end < len(text) and text[end] != "\n" and text[end] != "\r":
            end += 1
        value = _dotenv_plain(text[start:end])
        stop = _dotenv_newline(text, end)
    expanded = _dotenv_expand(value, lowered, found)
    found[key.lower() if lowered else key] = expanded
    return stop


def _dotenv_binding(text: str, start: int, lowered: bool, found: inout[dict[str, str]]) -> int:
    i = start
    if text[i : i + 6] == "export" and i + 6 < len(text) and (text[i + 6] == " " or text[i + 6] == "\t"):
        i = _dotenv_blanks(text, i + 6)
    key = ""
    if i < len(text) and text[i] == "'":
        end = text.find("'", i + 1)
        if end < 0:
            return _dotenv_rest(text, start)
        key = text[i + 1 : end]
        i = end + 1
    else:
        mark = i
        while i < len(text) and text[i] != "=" and text[i] != "#" and not text[i].isspace():
            i += 1
        key = text[mark:i]
    i = _dotenv_blanks(text, i)
    if key == "" or i >= len(text) or text[i] != "=":
        return _dotenv_rest(text, i)
    return _dotenv_store(text, _dotenv_blanks(text, i + 1), key, lowered, found)


def _dotenv_read(text: str, lowered: bool, found: inout[dict[str, str]]) -> None:
    i = 0
    while i < len(text):
        i = _dotenv_blanks(text, i)
        if i >= len(text):
            return
        if text[i] == "\n" or text[i] == "\r":
            i = _dotenv_newline(text, i)
        elif text[i] == "#":
            i = _dotenv_rest(text, i)
        else:
            i = _dotenv_binding(text, i, lowered, found)


def _dotenv_text(path: str) -> str:
    text = ""
    with open(path) as handle:
        text = handle.read()
    return text


def _settings_dotenv(files: str, lowered: bool, ignore: bool) -> dict[str, str]:
    merged: dict[str, str] = {}
    for path in files.split("\n"):
        if path != "" and os.path.isfile(path):
            found: dict[str, str] = {}
            _dotenv_read(_dotenv_text(path), lowered, found)
            for key, value in found.items():
                if value != "" or not ignore:
                    merged[key] = value
    return merged


def _settings_value(raw: str, complex_field: bool, strict: bool, label: str, source: str) -> str:
    if not complex_field:
        return json.dumps(raw)
    try:
        return json.dumps(json.loads(raw))
    except ValueError:
        if strict:
            raise SettingsError('error parsing value for field "' + label + '" from source "' + source + '"')
        return json.dumps(raw)


def _settings_extras(dotenv: dict[str, str], known: list[str]) -> list[str]:
    found: list[str] = []
    for key, text in dotenv.items():
        if text != "" and key not in known:
            found.append(json.dumps(key) + ": " + json.dumps(text))
    return found


class _SettingsSource:
    def __init__(self, files: str, exact: bool, ignore: bool) -> None:
        self.exact: bool = exact
        self.ignore: bool = ignore
        self.dotenv: dict[str, str] = _settings_dotenv(files, not exact, ignore)
        self.parts: list[str] = []

    def find(self, name: str) -> tuple[bool, str, str]:
        names = [name] if self.exact else [name, name.upper(), name.lower()]
        for candidate in names:
            held = os.environ.get(candidate)
            if held is not None and not (self.ignore and held == ""):
                return (True, held, "EnvSettingsSource")
        key = name if self.exact else name.lower()
        if key in self.dotenv:
            return (True, self.dotenv[key], "DotEnvSettingsSource")
        return (False, "", "")

    def add(
        self: inout[Self],
        skip: bool,
        names: list[str],
        keys: list[str],
        complex_field: bool,
        strict: bool,
        label: str,
    ) -> None:
        if skip:
            return
        for i in range(len(names)):
            found = self.find(names[i])
            if found[0]:
                value = _settings_value(found[1], complex_field, strict, label, found[2])
                self.parts.append(json.dumps(keys[i]) + ": " + value)
                return

    def extras(self: inout[Self], known: list[str]) -> None:
        for part in _settings_extras(self.dotenv, known):
            self.parts.append(part)

    def text(self) -> JsonValue:
        return ttw__json_held("{" + ", ".join(self.parts) + "}")
"""


def env_files(value: ast.expr) -> tuple[str, ...]:
    text = string_literal(value)
    if text is not None:
        return (text,)
    if isinstance(value, ast.Constant) and value.value is None:
        return ()
    names = [string_literal(e) for e in value.elts] if isinstance(value, ast.Tuple | ast.List) else [None]
    if None in names:
        message = "`env_file` is a text or a tuple of texts, known when the program is compiled"
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message)
    return tuple(n for n in names if n is not None)


@dataclass
class SettingsConfig(Config):
    extra: str = "forbid"
    env_prefix: str = ""
    env_files: tuple[str, ...] = ()
    case_sensitive: bool = False
    env_ignore_empty: bool = False

    def takes(self, key: str, value: ast.expr) -> bool:
        if key in REFUSED:
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{key}` {REFUSED[key]}")
        if key in OPTIONS:
            self.read(key, value)
        return key in OPTIONS

    def read(self, key: str, value: ast.expr) -> None:
        if key == "env_prefix":
            text = string_literal(value)
            if text is None:
                raise error_at(
                    value, Code.INVALID_ARGUMENT_TYPE, "`env_prefix` is a text, known when the program is compiled"
                )
            self.env_prefix = text
        elif key == "env_file":
            self.env_files = env_files(value)
        elif key == "env_file_encoding":
            if string_literal(value) not in ("utf-8", "utf8", "UTF-8"):
                raise error_at(
                    value, Code.UNSUPPORTED_SYNTAX, "`env_file_encoding` is `utf-8`, the text typethon reads"
                )
        else:
            setattr(self, key, flag_value(value, key))


def config_of(decl: ModelDecl) -> SettingsConfig:
    assert isinstance(decl.config, SettingsConfig)
    return decl.config


def complex_part(part: ast.expr, models: Container[str]) -> bool:
    core, _ = core_of(part)
    name = generic_name(core) or (core.id if isinstance(core, ast.Name) else "")
    return kind_of(core) in SIZED or name in models


def complexity(f: FieldDecl, models: Container[str]) -> tuple[bool, bool]:
    core, optional = core_of(f.annotation)
    parts = union_parts(core)
    if parts is None:
        direct = complex_part(core, models)
        return direct, direct and not optional
    return any(complex_part(p, models) for p in parts), False


def env_choices(decl: ModelDecl, f: FieldDecl) -> list[tuple[str, str]]:
    if f.choices:
        return [(name, name) for name in f.choices]
    if f.alias is not None:
        return [(f.alias, f.alias)]
    return [(config_of(decl).env_prefix + f.name, f.name)]


def folded(decl: ModelDecl, name: str) -> str:
    return name if config_of(decl).case_sensitive else name.lower()


def add_line(decl: ModelDecl, f: FieldDecl, index: int, models: Container[str]) -> str:
    choices = env_choices(decl, f)
    names, keys = [n for n, _ in choices], [k for _, k in choices]
    is_complex, strict = complexity(f, models)
    skip = was_marked(GIVEN, index)
    return f"    _src.add({skip}, {names!r}, {keys!r}, {is_complex!r}, {strict!r}, {f.name!r})"


def settings_text(decl: ModelDecl, models: Container[str]) -> str:
    config = config_of(decl)
    files = "\n".join(config.env_files)
    given = ", ".join(f"{word}: int" for word in flag_words(GIVEN, len(decl.fields)))
    lines = [
        "@staticmethod",
        f"def {ENV_METHOD}({given}) -> JsonValue:",
        f"    _src = _SettingsSource({files!r}, {config.case_sensitive!r}, {config.env_ignore_empty!r})",
    ]
    lines += [add_line(decl, f, i, models) for i, f in enumerate(decl.fields)]
    if config.extra == "forbid":
        known = ["", *(folded(decl, name) for f in decl.fields for name, _ in env_choices(decl, f))]
        known += [f.name for f in decl.fields if config.env_prefix]
        lines.append(f"    _src.extras({known!r})")
    return "\n".join([*lines, "    return _src.text()"])


def settings_functions(decl: ModelDecl, models: Container[str]) -> list[ast.FunctionDef]:
    return [parsed(settings_text(decl, models), decl.node, ast.FunctionDef)]


def settings_call(node: ast.Call, decl: ModelDecl, field_of: FieldOf, fitted: Fitted) -> ast.expr:
    if node.args:
        message = f"`{decl.name}` takes keyword arguments only, as pydantic's settings do"
        raise error_at(node.args[0], Code.INVALID_ARGUMENTS, message)
    given = [False] * len(decl.fields)
    keys: list[ast.expr] = []
    values: list[ast.expr] = []
    for kw in node.keywords:
        if kw.arg is None or kw.arg.startswith("_"):
            shown = kw.arg or "**"
            message = f"`{decl.name}` takes its fields by name; `{shown}` belongs in `model_config`, not in the call"
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, message)
        target = field_of(kw)
        given[next(i for i, f in enumerate(decl.fields) if f is target)] = True
        keys.append(placed(ast.Constant(target.alias or target.name), node))
        values.append(fitted(kw.value, target))
    masks = [placed(ast.Constant(mask), node) for mask in flag_masks(GIVEN, given).values()]
    env = called_method(copied(node.func), ENV_METHOD, [*masks], node)
    display = [placed(ast.Dict([*keys], values), node)] if keys else []
    return validated(node, decl.name, [env, *display])
