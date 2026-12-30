import ast
import json
from collections.abc import Collection
from datetime import date, timedelta

from typethon.libraries.datetime.bounds import bound_text
from typethon.libraries.decimal.type import decimal_text
from typethon.libraries.json.crossing import FAILURE as ERROR
from typethon.libraries.json.support import DETAILS
from typethon.libraries.pydantic.fields import COUNTED, FieldDecl, ModelDecl, core_of, kind_of
from typethon.libraries.pydantic.limits import as_float
from typethon.middle.natives import PREFIX, Native, built
from typethon.middle.types import INT, STR
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import named
from typethon.syntax.names import attributes_in, names_within
from typethon.syntax.new_nodes import called, loaded
from typethon.syntax.walk import Transformer, walk

OWN_READS = {"errors", "error_count"}
READS = {*OWN_READS, "json", "title"}
INDEX_MARK, KEY_MARK = "\\x01", "\\x02"
NOTES_APART = r"\x1d\x1e"
READERS = {"model_validate", "model_validate_json", "parse_obj", "parse_raw", "validate_json", "validate_python"}
ADAPTED = "TypeAdapter__"
NATIVES = {
    "model_detail": (Native((STR, STR, STR, STR, STR), STR, "tt_model_detail", (DETAILS,)),),
    "model_nested": (Native((STR, STR), STR, "tt_model_nested", (DETAILS,)),),
    "model_caught": (Native((STR, STR), STR, "tt_model_caught", (DETAILS,)),),
    "model_reason": (Native((STR,), STR, "tt_model_reason", (DETAILS,)),),
    "model_errors": (Native((STR, INT, INT), STR, "tt_model_errors", (DETAILS,)),),
    "model_failed_title": (Native((), STR, "tt_model_failed_title", (DETAILS,)),),
    "model_failed_details": (Native((), STR, "tt_model_failed_details", (DETAILS,)),),
}
DETAILED_ERROR = """
class ValidationError(ValueError):
    def __init__(self, text: str, model_title: str, details: str) -> None:
        super().__init__(text)
        self.title: str = model_title
        self.ttw__model_details: str = details

    def error_count(self) -> int:
        return len(self.errors())

    def errors(
        self, *, include_url: bool = True, include_context: bool = True, include_input: bool = True
    ) -> JsonValue:
        parts = (1 if include_url else 0) + (2 if include_context else 0) + (4 if include_input else 0)
        return ttw__json_errors(ttw__native_model_errors(self.ttw__model_details, parts, -1))

    def json(
        self,
        *,
        indent: int | None = None,
        include_url: bool = True,
        include_context: bool = True,
        include_input: bool = True,
    ) -> str:
        parts = (1 if include_url else 0) + (2 if include_context else 0) + (4 if include_input else 0)
        return ttw__native_model_errors(self.ttw__model_details, parts + 8, -1 if indent is None else indent)
"""
DETAILED_FAILURES = """
def _model_shown_loc(loc: str) -> str:
    shown = loc.replace("\\x01", ".").replace("\\x02", ".")
    return shown[1:] if loc.startswith(("\\x01", "\\x02")) else shown


def _model_error(loc: str, message: str, kind: str, shown: str, given: str, context: str) -> str:
    line = _model_error_line(_model_shown_loc(loc), message, kind, shown, given)
    return ttw__native_model_detail(loc, message, kind, shown, context) + "\\n" + line


def _model_custom(loc: str, message: str, kind: str, shown: str, given: str, context: str) -> str:
    line = _model_custom_line(_model_shown_loc(loc), message, kind, shown, given)
    return ttw__native_model_detail(loc, message, kind, shown, context) + "\\n" + line


def _model_failed(title: str, errors: list[str]) -> None:
    lines = "\\n".join([error.split("\\n", 1)[1] for error in errors])
    details = ",".join([error.split("\\n", 1)[0] for error in errors])
    head = str(len(errors)) + (" validation error" if len(errors) == 1 else " validation errors")
    raise ValidationError(head + " for " + title + "\\n" + lines, title, "[" + details + "]")
"""
FAILED = "_model_failed"
LINES = ("_model_error", "_model_custom")
BOUNDS = ("le", "lt", "ge", "gt", "multiple_of")
BARE_ERRORS = ("timezone_aware", "timezone_naive", "finite_number")
LIMIT_KEYS = {
    "less_than_equal": "le",
    "less_than": "lt",
    "greater_than_equal": "ge",
    "greater_than": "gt",
    "multiple_of": "multiple_of",
    "decimal_max_digits": "max_digits",
    "decimal_max_places": "decimal_places",
    "string_too_short": "min_length",
    "string_too_long": "max_length",
}


def names_error(node: ast.AST) -> bool:
    return any(n.id == ERROR for n in names_within(node))


def error_names(tree: ast.Module) -> set[str]:
    found: set[str] = set()
    for node in walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.name and node.type is not None and names_error(node.type):
            found.add(node.name)
        if isinstance(node, ast.arg) and node.annotation is not None and names_error(node.annotation):
            found.add(node.arg)
    return found


def reads_details(tree: ast.Module) -> bool:
    if not names_error(tree):
        return False
    held = error_names(tree)
    reads = [n for n in walk(tree) if isinstance(n, ast.Attribute) and n.attr in READS]
    return bool(attributes_in(tree) & OWN_READS) or any(named(n.value, held) for n in reads)


def checks_in(decl: ModelDecl) -> list[ast.AST]:
    return [*(v.node for v in decl.validators), *decl.before_models, *decl.model_validators]


def nests(tree: ast.Module, decls: Collection[ModelDecl]) -> bool:
    defined: dict[str, list[ast.AST]] = {}
    for node in walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            defined.setdefault(node.name, []).append(node)
    models, waiting, seen = {d.name for d in decls}, [n for d in decls for n in checks_in(d)], set[ast.AST]()
    while waiting:
        node = waiting.pop()
        names, called = {n.id for n in names_within(node)}, attributes_in(node)
        if names & models or called & READERS or any(name.startswith(ADAPTED) for name in names):
            return True
        seen.add(node)
        waiting += [n for name in names | called for n in defined.get(name, []) if n not in seen]
    return False


def mark_detailed(tree: ast.Module, decls: Collection[ModelDecl]) -> bool:
    detailed = reads_details(tree) or nests(tree, decls)
    for decl in decls:
        decl.detailed = detailed
        for f in decl.fields:
            f.detailed = detailed
    return detailed


def part_loc(f: FieldDecl, where: str, mark: str, part: str) -> str:
    if f.detailed:
        return f"'{mark}' + {part}" if f.root else f"{where} + '{mark}' + {part}"
    return part if f.root else f"{where} + '.' + {part}"


def item_loc(f: FieldDecl, where: str, index: str) -> str:
    return part_loc(f, where, INDEX_MARK, f"str({index})")


def key_loc(f: FieldDecl, where: str, key: str) -> str:
    return part_loc(f, where, KEY_MARK, key)


def nested_handler() -> str:
    return f"except {ERROR} as _caught:"


def nested_errors(where: str) -> str:
    return f'ttw__native_model_nested({where}, _caught.ttw__model_details).split("{NOTES_APART}")'


def caught_context(detailed: bool) -> str:
    return ", ttw__native_model_caught(repr(_caught), str(_caught))" if detailed else ""


def reason_context(f: FieldDecl, why: str) -> str:
    return f", ttw__native_model_reason({why})" if f.detailed else ""


def bound_context(f: FieldDecl, key: str, kind: str) -> str:
    limit = f.limits[key]
    if kind == "Decimal":
        text = decimal_text(limit)
        kept = json.dumps([f"Decimal('{text}')", text])
        return f'{{"{key}": @{kept}}}'
    if isinstance(limit, date | timedelta):
        return json.dumps({key: bound_text(limit)})
    return json.dumps({key: as_float(limit) if kind == "float" else limit})


def size_context(f: FieldDecl, key: str, kind: str) -> str:
    what = "Value" if f.later else COUNTED[kind]
    head = json.dumps({"field_type": what, key: f.limits[key]}).removesuffix("}") + ', "actual_length": '
    if kind in ("set", "frozenset", "dict") and key == "max_length" and not f.later:
        return repr(head + "null}")
    return f"{head!r} + str(len({f.value})) + '}}'"


def whole_digits(f: FieldDecl) -> int:
    return max(int(as_float(f.limits["max_digits"]) - as_float(f.limits["decimal_places"])), 0)


def limit_context(f: FieldDecl, error: str) -> str:
    if error in BARE_ERRORS:
        return repr("")
    kind = kind_of(core_of(f.annotation)[0])
    if error in ("too_short", "too_long"):
        return size_context(f, "min_length" if error == "too_short" else "max_length", kind)
    if error == "decimal_whole_digits":
        return repr(json.dumps({"whole_digits": whole_digits(f)}))
    if error == "string_pattern_mismatch":
        return repr(json.dumps({"pattern": f.pattern}, ensure_ascii=False))
    key = LIMIT_KEYS[error]
    return repr(bound_context(f, key, kind) if key in BOUNDS else json.dumps({key: f.limits[key]}))


def error_context(f: FieldDecl, error: str) -> str:
    if error in ("value_error", "assertion_error"):
        return caught_context(f.detailed)
    return f", {limit_context(f, error)}" if f.detailed else ""


def raises_error(node: ast.stmt) -> bool:
    return isinstance(node, ast.Raise) and node.exc is not None and called_name(node.exc) == ERROR


class Failures(Transformer):
    def visit_Try(self, node: ast.Try) -> ast.Try:
        self.generic_visit(node)
        first = node.handlers[0] if node.handlers else None
        if first is not None and raises_error(first.body[-1]):
            again = placed(ast.Raise(None, None), first)
            node.handlers.insert(0, placed(ast.ExceptHandler(loaded(ERROR, first), None, [again]), first))
        return node

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        if called_name(node) == ERROR and len(node.args) == 1:
            node.args += [called(f"{PREFIX}model_failed_{part}", [], node) for part in ("title", "details")]
        return node


def attach_details(tree: ast.Module, wanted: bool) -> None:
    if not wanted:
        return
    body: list[ast.stmt] = []
    for node in tree.body:
        name = node.name if isinstance(node, ast.ClassDef | ast.FunctionDef) else None
        if name == ERROR:
            body += built(DETAILED_ERROR, node)
        elif name == FAILED:
            body += built(DETAILED_FAILURES, node)
        else:
            if isinstance(node, ast.FunctionDef) and name in LINES:
                node.name = f"{name}_line"
            body.append(node)
    tree.body = body
    Failures().visit(tree)
