import ast
from dataclasses import dataclass
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.libraries.sqlmodel.changes import Context, added_names, changing_methods
from typethon.libraries.sqlmodel.sites import Sites, session_aliases
from typethon.libraries.sqlmodel.source import create_function, method_nodes, prelude_nodes, table_functions
from typethon.libraries.sqlmodel.tables import SqlField, Table, build_table, ordered
from typethon.syntax.annotation_parts import annotated_parts
from typethon.syntax.arguments import fixed_parameters
from typethon.syntax.astutil import placed, relocated
from typethon.syntax.calls import called_name
from typethon.syntax.declarations import annotated_fields, classes_in, functions_by_name
from typethon.syntax.expressions import bool_literal, int_literal, named, string_literal
from typethon.syntax.import_forms import defined_names
from typethon.syntax.imports import imports_in, loads_from, table_of
from typethon.syntax.names import names_within
from typethon.syntax.new_nodes import subscripted
from typethon.syntax.statements import after_imports
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import walk
from typethon.validate.class_shape import members

MODULE = "sqlmodel"
SAME_FIELD = (MODULE, "pydantic")
NAMES = ("Field", "Session", "SQLModel", "create_engine", "select", "col", "and_", "or_", "desc", "asc")
VERBS = ("get", "post", "put", "patch", "delete", "options", "head", "api_route")
VALIDATORS = ("field_validator", "model_validator")
FLAGS = {"primary_key": "primary", "index": "index", "unique": "unique"}
HELP = help_only(f"`from sqlmodel import` takes {', '.join(NAMES)}")
ROW_ONLY = "SQLModel's `{}` is not supported: a column is its type, with `Field(primary_key=True)`, `index`, `unique`"


@dataclass
class Info:
    fields: dict[str, SqlField]
    table: bool
    validators: dict[str, ast.FunctionDef]
    hook: ast.FunctionDef | None = None


def refuse(node: ast.AST, message: str) -> CompileError:
    return error_at(node, Code.UNSUPPORTED_SYNTAX, message)


def unalias_sqlmodel(tree: ast.Module) -> None:
    given = table_of(i for i in imports_in(tree) if not i.whole)
    taken, names = defined_names(tree), dict[str, str]()
    for bound, i in given.items():
        other = given.get(i.name)
        free = i.name not in taken and (other is None or (other.module in SAME_FIELD and i.name == "Field"))
        if i.module == MODULE and i.renamed and i.name in NAMES and free:
            names[bound] = i.name
            i.alias.asname = None
    if names:
        Replaced({bound: ast.Name(name, ast.Load()) for bound, name in names.items()}).visit(tree)


def sqlmodel_imports(tree: ast.Module, errors: Diagnostics) -> list[ast.ImportFrom]:
    found: list[ast.ImportFrom] = []
    for node in walk(tree):
        if isinstance(node, ast.Import) and any(a.name == MODULE for a in node.names):
            with errors.within():
                raise error_at(node, Code.INVALID_IMPORT, "write `from sqlmodel import Session, select`", HELP)
        if loads_from(node, (MODULE,)):
            if node not in tree.body:
                with errors.within():
                    raise error_at(node, Code.INVALID_IMPORT, "`sqlmodel` is imported at the top of the file")
            else:
                found.append(node)
    for node in found:
        for alias in node.names:
            if alias.name not in NAMES or alias.asname is not None:
                with errors.within():
                    raise error_at(node, Code.UNRESOLVED_IMPORT, f"`sqlmodel.{alias.name}` is not supported", HELP)
    return found


def swap_imports(tree: ast.Module, found: list[ast.ImportFrom]) -> None:
    first = tree.body.index(found[0])
    for node in found[1:]:
        tree.body.remove(node)
    made: list[ast.stmt] = [ast.ImportFrom("pydantic", [ast.alias("BaseModel"), ast.alias("Field")], 0)]
    if not any(isinstance(n, ast.Import) and any(a.name == "sqlite3" for a in n.names) for n in tree.body):
        made.append(ast.Import([ast.alias("sqlite3")]))
    tree.body[first : first + 1] = [relocated(n, found[0]) for n in made]


def flag(kw: ast.keyword) -> bool:
    given = bool_literal(kw.value)
    if given is None:
        raise refuse(kw.value, f"`{kw.arg}` is `True` or `False`")
    return given


def field_value(call: ast.Call, found: SqlField) -> ast.expr | None:
    default = call.args[0] if call.args else None
    kept: list[ast.keyword] = []
    for kw in call.keywords:
        if kw.arg is None or kw.arg == "nullable" or kw.arg.startswith("sa_") or kw.arg in ("ondelete", "onupdate"):
            raise refuse(kw.value, ROW_ONLY.format(kw.arg or "**"))
        if kw.arg in FLAGS:
            setattr(found, FLAGS[kw.arg], flag(kw))
        elif kw.arg == "foreign_key":
            found.reference = string_literal(kw.value)
            if found.reference is None or found.reference.count(".") != 1:
                raise refuse(kw.value, "`foreign_key` is the text `table.column`")
        elif kw.arg == "default":
            default = kw.value
        else:
            kept.append(kw)
            found.length = int_literal(kw.value) if kw.arg == "max_length" else found.length
            found.constrained = found.constrained or kw.arg != "default_factory"
    if not kept:
        return default
    if default is not None:
        kept.insert(0, placed(ast.keyword("default", default), default))
    call.args, call.keywords = [], kept
    return call


def take_metadata(item: ast.AnnAssign, found: SqlField) -> None:
    kind, given = annotated_parts(item.annotation)
    kept: list[ast.expr] = []
    for part in given:
        if not isinstance(part, ast.Call) or called_name(part) != "Field":
            found.constrained = found.constrained or string_literal(part) is None
            kept.append(part)
        elif (left := field_value(part, found)) is part:
            kept.append(part)
        elif item.value is None:
            item.value = left
    found.annotation = kind
    if given:
        item.annotation = subscripted("Annotated", placed(ast.Tuple([kind, *kept], ast.Load()), kind)) if kept else kind


def field_of(item: ast.AnnAssign) -> SqlField:
    assert isinstance(item.target, ast.Name)
    found = SqlField(item.target.id, item.annotation)
    take_metadata(item, found)
    if isinstance(item.value, ast.Call) and called_name(item.value) == "Field":
        item.value = field_value(item.value, found)
    return found


def class_options(node: ast.ClassDef) -> bool:
    table = False
    for kw in node.keywords:
        given = bool_literal(kw.value) if kw.arg == "table" else None
        if given is None:
            raise refuse(kw.value, "a model class takes `table=True` or `table=False` and nothing else")
        table = given
    node.keywords = []
    return table


def table_name(node: ast.ClassDef) -> str:
    for item in list(node.body):
        if isinstance(item, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "__tablename__" for t in item.targets
        ):
            node.body.remove(item)
            name = string_literal(item.value)
            if name is None:
                raise refuse(item.value, "`__tablename__` is a text written out")
            return name
    return node.name.lower()


def is_model(node: ast.ClassDef, infos: dict[str, Info]) -> bool:
    return any(isinstance(b, ast.Name) and (b.id == "SQLModel" or b.id in infos) for b in node.bases)


def validators_in(node: ast.ClassDef) -> dict[str, ast.FunctionDef]:
    methods = [m for m in node.body if isinstance(m, ast.FunctionDef)]
    return {m.name: m for m in methods if any(called_name(d) in VALIDATORS for d in m.decorator_list)}


def check_skippable(node: ast.ClassDef, validators: dict[str, ast.FunctionDef]) -> None:
    for method in validators.values():
        taken = [a for a in method.args.args[1:2] if named(a.annotation, ("Any",))]
        if taken and any(called_name(d) == "field_validator" for d in method.decorator_list):
            message = (
                f"`{method.name}` takes `Any`, and SQLModel runs no validator where the table class `{node.name}` is "
                "called or read from a row, which typethon cannot leave out for one that takes `Any`"
            )
            fix = help_only(f"write the type of the field at `{taken[0].arg}`")
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, fix)


def lower_class(node: ast.ClassDef, infos: dict[str, Info], tables: dict[str, Table]) -> None:
    table = class_options(node)
    name = table_name(node)
    own = [field_of(i) for i in annotated_fields(node)]
    fields: dict[str, SqlField] = {}
    hook = members(node).get("model_post_init")
    validators: dict[str, ast.FunctionDef] = {}
    for base in node.bases:
        if named(base, infos):
            if infos[base.id].table:
                raise refuse(base, "a table class is not extended: share fields through a class without `table=True`")
            fields.update(infos[base.id].fields)
            hook = hook or infos[base.id].hook
            validators |= infos[base.id].validators
        elif isinstance(base, ast.Name) and base.id == "SQLModel":
            base.id = "BaseModel"
    fields.update({f.name: f for f in own})
    validators |= validators_in(node)
    infos[node.name] = Info(fields, table, validators, hook)
    if table:
        if hook is not None:
            message = "SQLModel runs `model_post_init` for a new object of a table and not for a row that it reads"
            raise refuse(hook, message)
        check_skippable(node, validators)
        tables[node.name] = build_table(node, name, list(fields.values()))
        tables[node.name].validated = bool(validators) or any(f.constrained for f in fields.values())


def lower_classes(tree: ast.Module, errors: Diagnostics) -> tuple[dict[str, Info], dict[str, Table]]:
    infos: dict[str, Info] = {}
    tables: dict[str, Table] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and is_model(node, infos):
            with errors.within(node):
                lower_class(node, infos, tables)
    return infos, tables


def is_route(node: ast.AST) -> TypeGuard[ast.FunctionDef | ast.AsyncFunctionDef]:
    decorators = node.decorator_list if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) else []
    calls = [d.func for d in decorators if isinstance(d, ast.Call)]
    return any(isinstance(f, ast.Attribute) and f.attr in VERBS for f in calls)


def check_bodies(tree: ast.Module, tables: dict[str, Table], errors: Diagnostics) -> None:
    unread = {name for name, table in tables.items() if table.validated}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name not in tables:
            held = {n.id for item in annotated_fields(node) for n in names_within(item.annotation)}
            unread |= {node.name} if held & unread else set()
    for node in filter(is_route, walk(tree)):
        for arg in fixed_parameters(node.args):
            taken = [n for n in names_within(arg.annotation) if n.id in unread] if arg.annotation is not None else []
            if taken:
                message = (
                    f"FastAPI runs no check of a table class on what a request sends, and `{taken[0].id}` has some"
                )
                advice = "take a class without `table=True`, and make each row of it with `model_validate`"
                with errors.within():
                    raise error_at(arg, Code.UNSUPPORTED_SYNTAX, message, help_only(advice))


def without_cycles(tree: ast.Module, tables: dict[str, Table], errors: Diagnostics) -> dict[str, Table]:
    left = {node.name: tables[node.name] for node in classes_in(tree.body, tables)}
    known = len(errors.found)
    with errors.within():
        ordered(left)
    if len(errors.found) == known:
        return left
    errors.settle(tree)
    return without_cycles(tree, left, errors)


def generated(tree: ast.Module, tables: dict[str, Table], anchor: ast.stmt) -> None:
    body: list[ast.stmt] = []
    end: int | None = None
    for node in tree.body:
        body.append(node)
        table = tables.get(node.name) if isinstance(node, ast.ClassDef) else None
        if table is not None and isinstance(node, ast.ClassDef):
            node.body += method_nodes(table)
            body += table_functions(table)
            end = len(body)
    at = end if end is not None else after_imports(body)
    body[at:at] = create_function(tables, anchor)
    start = after_imports(body)
    body[start:start] = prelude_nodes(anchor)
    tree.body = body


def lower_sqlmodel(tree: ast.Module, errors: Diagnostics) -> None:
    found = sqlmodel_imports(tree, errors)
    found = errors.settled(tree, found)
    if not found:
        return
    anchor = found[0]
    swap_imports(tree, found)
    infos, tables = lower_classes(tree, errors)
    check_bodies(tree, tables, errors)
    errors.settle(tree)
    tables = without_cycles(tree, tables, errors)
    models = classes_in(tree.body, infos)
    functions, changing = functions_by_name(tree.body), changing_methods(models)
    adding = {name: added_names(function) for name, function in functions.items()}
    ctx = Context(tables, {node.name for node in models}, session_aliases(tree), functions, changing, adding)
    errors.shown["SqlEngine"] = "Engine"
    sites = Sites(ctx, errors)
    sites.lower(tree)
    errors.settle(tree)
    tables = without_cycles(tree, tables, errors)
    if sites.iterators:
        at = after_imports(tree.body)
        tree.body.insert(at, relocated(ast.ImportFrom("collections.abc", [ast.alias("Iterator")], 0), anchor))
    generated(tree, tables, anchor)
