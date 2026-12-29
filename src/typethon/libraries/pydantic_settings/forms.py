import ast
from collections.abc import Container, Mapping
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.json.crossing import flag_masks, flag_words
from typethon.libraries.pydantic.extra import allows, known_key
from typethon.libraries.pydantic.fields import (
    SECRET,
    SIZED,
    Config,
    FieldDecl,
    FieldOf,
    Fitted,
    ModelDecl,
    core_of,
    kind_of,
)
from typethon.libraries.pydantic.source import GIVEN, parsed, validated, was_marked
from typethon.syntax.annotation_parts import generic_name, union_parts
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_none, string_literal
from typethon.syntax.new_nodes import as_list, assigning, called, called_method, loaded, tuple_of
from typethon.syntax.statements import assigned_name, assigned_value
from typethon.syntax.walk import copied
from typethon.validate.dataclass_shape import flag_value

FILES = "_settings_files_"
ENV_METHOD = "$model_settings_env"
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


def _settings_dotenv(files: str, lowered: bool, ignore: bool) -> dict[str, str]:
    merged: dict[str, str] = {}
    for written in files.split("\n"):
        path = _settings_home(written)
        if path != "" and os.path.isfile(path):
            for key, value in _settings_env_file(path).items():
                if value is not None and (value != "" or not ignore):
                    merged[key.lower() if lowered else key] = value
    return merged


def _settings_named(given: dict[str, str], lowered: bool, ignore: bool) -> dict[str, str]:
    return {key.lower() if lowered else key: text for key, text in given.items() if text != "" or not ignore}


def _settings_value(raw: str, complex_field: bool, strict: bool, label: str, source: str) -> str:
    if not complex_field:
        return json.dumps(raw)
    try:
        return json.dumps(json.loads(raw))
    except ValueError:
        if strict:
            raise SettingsError('error parsing value for field "' + label + '" from source "' + source + '"')
        return json.dumps(raw)


def _settings_joined(low: JsonValue, high: JsonValue) -> JsonValue:
    if not (ttw__native_json_is(low.ttw__tree, "dict") and ttw__native_json_is(high.ttw__tree, "dict")):
        return JsonValue(ttw__native_json_same(high.ttw__tree), high.ttw__objects)
    joined = JsonValue(ttw__native_json_same(low.ttw__tree), low.ttw__objects or high.ttw__objects)
    for i in range(ttw__native_json_size(high.ttw__tree)):
        name = ttw__native_json_name(high.ttw__tree, i)
        part = ttw__json_kid(high, i)
        if ttw__native_json_has(joined.ttw__tree, name):
            part = _settings_joined(JsonValue(ttw__native_json_item(joined.ttw__tree, name)), part)
        ttw__native_json_set(joined.ttw__tree, name, part.ttw__tree)
    return joined


def _settings_extras(dotenv: dict[str, str], known: list[str], prefix: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for key, text in dotenv.items():
        if text != "" and key not in known and key not in found:
            found[key.removeprefix(prefix)] = text
    return found


def _settings_renamed(value: JsonValue, kind: str, models: dict[str, dict[str, str]]) -> str:
    if kind == "" or not ttw__native_json_is(value.ttw__tree, "dict"):
        return json.dumps(value)
    parts: dict[str, str] = {}
    for i in range(ttw__native_json_size(value.ttw__tree)):
        name = ttw__native_json_key(value.ttw__tree, i)
        key, held = name, ""
        for field, inner in models[kind].items():
            if field.lower() == name.lower():
                key, held = field, inner
                break
        parts[key] = _settings_renamed(ttw__json_kid(value, i), held, models)
    return "{" + ", ".join([json.dumps(key) + ": " + text for key, text in parts.items()]) + "}"


class _SettingsSource:
    def __init__(self, files: str, exact: bool, ignore: bool, models: own[dict[str, dict[str, str]]]) -> None:
        self.exact: bool = exact
        self.models: dict[str, dict[str, str]] = models
        self.environ: dict[str, str] = _settings_named(_settings_environment(), not exact, ignore)
        self.dotenv: dict[str, str] = _settings_dotenv(files, not exact, ignore)
        self.given: list[str] = []
        self.filed: list[str] = []

    def part(self, named: bool, names: list[str], keys: list[str], how: tuple[bool, bool, str], label: str) -> str:
        source = "EnvSettingsSource" if named else "DotEnvSettingsSource"
        for i in range(len(names)):
            name = names[i] if self.exact else names[i].lower()
            raw = self.environ.get(name) if named else self.dotenv.get(name)
            if raw is None:
                continue
            value = _settings_value(raw, how[0], how[1], label, source)
            if value == "null":
                return ""
            if how[0] and not self.exact:
                value = _settings_renamed(json.loads(value), how[2], self.models)
            return json.dumps(keys[i]) + ": " + value
        return ""

    def add(
        self: inout[Self], skip: bool, names: list[str], keys: list[str], how: tuple[bool, bool, str], label: str
    ) -> None:
        given = self.part(True, names, keys, how, label)
        filed = self.part(False, names, keys, how, label)
        if not skip and given != "":
            self.given.append(given)
        if not skip and filed != "":
            self.filed.append(filed)

    def extras(self: inout[Self], known: list[str], prefix: str) -> None:
        for key, text in _settings_extras(self.dotenv, known, prefix).items():
            self.filed.append(json.dumps(key) + ": " + json.dumps(text))

    def text(self) -> JsonValue:
        filed = ttw__json_held("{" + ", ".join(self.filed) + "}")
        return _settings_joined(filed, ttw__json_held("{" + ", ".join(self.given) + "}"))
"""


def file_parts(value: ast.expr) -> list[ast.expr]:
    return value.elts if isinstance(value, ast.Tuple | ast.List) else [] if is_none(value) else [value]


def file_given(cls: ast.ClassDef) -> ast.keyword | None:
    calls = [assigned_value(s) for s in cls.body if assigned_name(s) == "model_config"]
    given = [kw for call in calls if isinstance(call, ast.Call) for kw in call.keywords if kw.arg == "env_file"]
    return given[0] if given else None


def keep_files(tree: ast.Module) -> None:
    kept: list[ast.stmt] = []
    for stmt in tree.body:
        given = file_given(stmt) if isinstance(stmt, ast.ClassDef) else None
        parts = [] if given is None else file_parts(given.value)
        if given is not None and isinstance(stmt, ast.ClassDef) and None in map(string_literal, parts):
            name = f"{FILES}{stmt.name}"
            texts = [e if string_literal(e) is not None else called("str", [e], e) for e in parts]
            line = placed(ast.Constant("\n"), given.value)
            kept.append(assigning(name, called_method(line, "join", [as_list(tuple_of(texts, line))], line), line))
            given.value = loaded(name, given.value)
        kept.append(stmt)
    tree.body = kept


def env_files(value: ast.expr) -> str:
    if isinstance(value, ast.Name) and value.id.startswith(FILES):
        return value.id
    return repr("\n".join(string_literal(e) or "" for e in file_parts(value)))


@dataclass
class SettingsConfig(Config):
    extra: str = "forbid"
    validate_default: bool = True
    env_prefix: str = ""
    env_files: str = "''"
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
    config = config_of(decl)
    aliases = list(f.choices) or ([] if f.alias is None else [f.alias])
    named = [(config.env_prefix + f.name, f.name)] if config.populate_by_name or not aliases else []
    return [*((name, aliases[0]) for name in aliases), *named]


def held_model(annotation: ast.expr, models: Mapping[str, ModelDecl]) -> str:
    core, _ = core_of(annotation)
    return core.id if isinstance(core, ast.Name) and core.id in models else ""


def nested_names(decl: ModelDecl, models: Mapping[str, ModelDecl]) -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    todo = [held_model(f.annotation, models) for f in decl.fields]
    for name in todo:
        if name and name not in found:
            keys = [(k, held_model(f.annotation, models)) for f in models[name].fields for k in keys_of(f)]
            found[name] = dict(keys)
            todo += found[name].values()
    return found


def keys_of(f: FieldDecl) -> list[str]:
    return list(f.choices) or [f.alias or f.name]


def folded(decl: ModelDecl, name: str) -> str:
    return name if config_of(decl).case_sensitive else name.lower()


def add_line(decl: ModelDecl, f: FieldDecl, index: int, models: Mapping[str, ModelDecl]) -> str:
    choices = env_choices(decl, f)
    names, keys = [n for n, _ in choices], [k for _, k in choices]
    how = (*complexity(f, models), held_model(f.annotation, models))
    skip = was_marked(GIVEN, index)
    return f"    _src.add({skip}, {names!r}, {keys!r}, {how!r}, {f.name!r})"


def settings_text(decl: ModelDecl, models: Mapping[str, ModelDecl]) -> str:
    config = config_of(decl)
    exact, ignore = config.case_sensitive, config.env_ignore_empty
    inner = {} if exact else nested_names(decl, models)
    given = ", ".join(f"{word}: int" for word in flag_words(GIVEN, len(decl.fields)))
    lines = [
        "@staticmethod",
        f"def {ENV_METHOD}({given}) -> JsonValue:",
        f"    _src = _SettingsSource({config.env_files}, {exact!r}, {ignore!r}, {inner!r})",
    ]
    lines += [add_line(decl, f, i, models) for i, f in enumerate(decl.fields)]
    if config.extra != "ignore":
        known = ["", *(folded(decl, name) for f in decl.fields for name, _ in env_choices(decl, f))]
        known += [f.name for f in decl.fields if config.env_prefix]
        prefix = folded(decl, config.env_prefix) if allows(decl) else ""
        lines.append(f"    _src.extras({known!r}, {prefix!r})")
    return "\n".join([*lines, "    return _src.text()"])


def settings_functions(decl: ModelDecl, models: Mapping[str, ModelDecl]) -> list[ast.FunctionDef]:
    return [parsed(settings_text(decl, models), decl.node, ast.FunctionDef)]


def joins_sources(f: FieldDecl, value: ast.expr) -> bool:
    return not f.choices and (kind_of(core_of(f.annotation)[0]) == "dict" or isinstance(value, ast.Dict))


def revealed(value: ast.expr, f: FieldDecl) -> ast.expr:
    plain = kind_of(core_of(f.annotation)[0]) != SECRET or is_none(value) or string_literal(value) is not None
    return value if plain else called_method(value, "get_secret_value", [], value)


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
        if allows(decl) and not known_key(decl, kw.arg):
            keys.append(placed(ast.Constant(kw.arg), node))
            values.append(kw.value)
            continue
        target = field_of(kw)
        given[next(i for i, f in enumerate(decl.fields) if f is target)] = not joins_sources(target, kw.value)
        keys.append(placed(ast.Constant(target.alias or target.name), node))
        values.append(revealed(fitted(kw.value, target), target))
    masks = [placed(ast.Constant(mask), node) for mask in flag_masks(GIVEN, given).values()]
    env = called_method(copied(node.func), ENV_METHOD, [*masks], node)
    if keys:
        env = called("_settings_joined", [env, placed(ast.Dict([*keys], values), node)], node)
    return validated(node, decl.name, [env])
