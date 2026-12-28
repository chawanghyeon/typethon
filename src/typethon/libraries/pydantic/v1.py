import ast
from collections.abc import Container, Mapping

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    deleted_lines,
    error_at,
    help_only,
    replaced,
)
from typethon.libraries.pydantic.fields import ALWAYS, EXTRAS, V1
from typethon.libraries.pydantic.info import INFO_TYPE
from typethon.syntax.annotation_parts import named_base
from typethon.syntax.astutil import placed, source_at, tree_text, write_as
from typethon.syntax.calls import called_name, sole_argument
from typethon.syntax.expressions import bool_literal, named, string_literal
from typethon.syntax.imports import taken_names
from typethon.syntax.names import names_of
from typethon.syntax.new_nodes import assigning, loaded, part_of
from typethon.syntax.statements import called_statement, is_docstring
from typethon.syntax.walk import Transformer, walk
from typethon.validate.class_shape import constant, members, methods_of
from typethon.validate.dataclass_shape import flag_value

FIELD, ROOT, EXTRA = "validator", "root_validator", "Extra"
V1_NAMES = (FIELD, ROOT, EXTRA)
OPTIONS = {
    FIELD: ("pre", "each_item", "always", "check_fields", "allow_reuse"),
    ROOT: ("pre", "skip_on_failure", "allow_reuse"),
}
VALUES = "values"
SETTINGS = "Config"
NEW_NAME = "write the new name, which turns the setting on"
RENAMED_SETTINGS = {
    "allow_population_by_field_name": "populate_by_name",
    "anystr_lower": "str_to_lower",
    "anystr_strip_whitespace": "str_strip_whitespace",
    "anystr_upper": "str_to_upper",
    "keep_untouched": "ignored_types",
    "max_anystr_length": "str_max_length",
    "min_anystr_length": "str_min_length",
    "orm_mode": "from_attributes",
    "schema_extra": "json_schema_extra",
    "validate_all": "validate_default",
}
REMOVED_SETTINGS = (
    "allow_mutation",
    "error_msg_templates",
    "fields",
    "getter_dict",
    "smart_union",
    "underscore_attrs_are_private",
    "json_loads",
    "json_dumps",
    "copy_on_model_validation",
    "post_init_call",
)
RENAMED_METHODS = {
    "parse_obj": "model_validate",
    "construct": "model_construct",
    "schema": "model_json_schema",
    "__fields__": "model_fields",
}
REFUSED_METHODS = {
    "from_orm": "reads the attributes of any object; call the model with the field of each, as `{0}(name=row.name)`",
    "parse_file": "guesses the format from the file name; write `model_validate_json(Path(name).read_text())`",
    "schema_json": "is the schema as text; write `json.dumps({0}.model_json_schema())`",
}
REBUILDS = ("update_forward_refs", "model_rebuild")
VALUES_ADVICE = 'read and store one field at a time, as `values["name"]` or `values.get("name")`'
VALIDATOR_SHAPE = "a `validator` takes `cls`, the value and, where it reads other fields, `values`"


def options_of(call: ast.Call, name: str) -> dict[str, bool]:
    found: dict[str, bool] = {}
    for kw in call.keywords:
        if kw.arg is None or kw.arg not in OPTIONS[name]:
            allowed = ", ".join(f"`{key}`" for key in OPTIONS[name])
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"`{name}` takes {allowed}")
        found[kw.arg] = flag_value(kw.value, kw.arg)
    return found


def in_mode(name: str, args: list[ast.expr], pre: bool, at: ast.AST) -> ast.Call:
    mode = placed(ast.keyword("mode", placed(ast.Constant("before" if pre else "after"), at)), at)
    return placed(ast.Call(loaded(name, at), args, [mode]), at)


def takes_values(item: ast.FunctionDef) -> bool:
    a = item.args
    extra = [p.arg for p in [*a.args[2:], *a.kwonlyargs]]
    unknown = [name for name in extra if name != VALUES]
    packed = None if a.kwarg is None else a.kwarg.arg
    if unknown and unknown[0] in ("field", "config"):
        message = f"pydantic 2 gives a `validator` no `{unknown[0]}`, and raises `PydanticUserError` for it"
        fix = help_only("write a `field_validator` with `info: ValidationInfo`, whose `info.field_name` is the field")
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, message, fix)
    if packed is not None and names_of(item.body, packed):
        fix = help_only("take `values` as a parameter")
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, f"{VALIDATOR_SHAPE}, not `**{packed}`", fix)
    plain = len(a.args) >= 2 and not (a.vararg or a.defaults or a.posonlyargs or unknown)
    if not plain or a.args[0].arg == "self" or any(d is not None for d in a.kw_defaults):
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, VALIDATOR_SHAPE)
    return bool(extra)


class DataReads(Transformer):
    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id != VALUES:
            return node
        if not isinstance(node.ctx, ast.Load):
            message = "a `validator` reads `values`; give another value a name of its own"
            raise error_at(node, Code.INVALID_ASSIGNMENT, message)
        made = part_of(node, "data", node)
        write_as(made, node)
        return made


def field_validator(item: ast.FunctionDef, call: ast.expr) -> ast.expr:
    if not isinstance(call, ast.Call) or not call.args:
        message = '`validator` names the fields it checks, as `@validator("name")`'
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, message)
    options = options_of(call, FIELD)
    if options.get("each_item"):
        message = "`each_item=True` runs the validator on each item, and typethon runs it on the field"
        fix = help_only("take the whole list and check its items in a loop")
        raise error_at(call, Code.UNSUPPORTED_SYNTAX, message, fix)
    wanted = takes_values(item)
    item.args.args, item.args.kwonlyargs = item.args.args[:2], []
    item.args.kw_defaults, item.args.kwarg = [], None
    if wanted and names_of(item.body, VALUES):
        item.body = [DataReads().visit(stmt) for stmt in item.body]
        held = placed(ast.arg(VALUES, loaded(INFO_TYPE, item)), item)
        vars(held)[V1] = True
        item.args.args.append(held)
    vars(item)[V1] = True
    vars(item)[ALWAYS] = options.get("always", False)
    return in_mode("field_validator", call.args, options.get("pre", False), call)


class SelfFields(Transformer):
    def __init__(self, values: str) -> None:
        self.values = values

    def field_of(self, key: ast.expr, at: ast.AST, ctx: ast.expr_context) -> ast.expr:
        name = string_literal(key)
        if name is None or not name.isidentifier() or isinstance(ctx, ast.Del):
            raise self.whole(at)
        made = placed(ast.Attribute(loaded("self", at), name, ctx), at)
        write_as(made, at)
        return made

    def whole(self, at: ast.AST) -> CompileError:
        message = f"an `after` `root_validator` works on the fields of the model, and `{self.values}` is no dict here"
        return error_at(at, Code.UNSUPPORTED_SYNTAX, message, help_only(VALUES_ADVICE))

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        if named(node.value, (self.values,)):
            return self.field_of(node.slice, node, node.ctx)
        self.generic_visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "get" and named(func.value, (self.values,)):
            if len(node.args) not in (1, 2) or node.keywords:
                raise self.whole(node)
            return self.field_of(node.args[0], node, ast.Load())
        self.generic_visit(node)
        return node

    def visit_Return(self, node: ast.Return) -> ast.Return:
        if named(node.value, (self.values,)):
            made = loaded("self", node.value)
            write_as(made, node.value)
            node.value = made
            return node
        self.generic_visit(node)
        return node

    def visit_Name(self, node: ast.Name) -> ast.Name:
        if node.id == self.values:
            raise self.whole(node)
        if node.id == "cls":
            fix = help_only("write a `model_validator` in the mode `after`, whose `self` is the model")
            message = "an `after` `root_validator` runs on the model it checks, so it has no `cls`"
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, fix)
        return node


def model_validator(item: ast.FunctionDef, call: ast.expr) -> ast.expr:
    options = options_of(call, ROOT) if isinstance(call, ast.Call) else {}
    pre = options.get("pre", False)
    if not pre and not options.get("skip_on_failure"):
        message = "pydantic 2 raises `PydanticUserError` for a `root_validator` without `skip_on_failure=True`"
        edits = (replaced(call, "root_validator(skip_on_failure=True)"),)
        fix = Fix("write `skip_on_failure=True`", Applicability.UNSAFE, edits)
        raise error_at(call, Code.INVALID_ARGUMENTS, message, fix)
    vars(item)[V1] = True
    a = item.args
    if len(a.args) != 2 or a.vararg or a.kwonlyargs or a.kwarg or a.defaults:
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, "a `root_validator` takes `cls` and `values`")
    if not pre:
        fields = SelfFields(a.args[1].arg)
        item.body = [fields.visit(stmt) for stmt in item.body]
        a.args = [placed(ast.arg("self", None), a.args[0])]
        item.decorator_list = [d for d in item.decorator_list if not named(d, ("classmethod",))]
    return in_mode("model_validator", [], pre, call)


def decorated(item: ast.FunctionDef, known: Container[str]) -> ast.FunctionDef:
    for deco in item.decorator_list:
        name = called_name(deco) or (deco.id if isinstance(deco, ast.Name) else "")
        if name in known and name != EXTRA:
            made = field_validator(item, deco) if name == FIELD else model_validator(item, deco)
            item.decorator_list = [made if d is deco else d for d in item.decorator_list]
            break
    return item


def reused(item: ast.stmt, functions: Mapping[str, ast.FunctionDef]) -> ast.stmt:
    found = constant(item)
    call = found[1].value if found is not None else None
    if found is None or not isinstance(call, ast.Call) or not isinstance(call.func, ast.Call):
        return item
    if called_name(call.func) not in (FIELD, "field_validator"):
        return item
    target = sole_argument(call)
    checked = functions.get(target.id) if isinstance(target, ast.Name) else None
    if checked is None or len(checked.args.args) != 1:
        message = "a validator made from a function takes one of the program, whose one parameter is the value"
        raise error_at(call, Code.INVALID_ARGUMENTS, message, help_only("write the validator as a method"))
    [value] = checked.args.args
    typed = "" if value.annotation is None else f": {tree_text(value.annotation)}"
    gives = "" if checked.returns is None else f" -> {tree_text(checked.returns)}"
    text = f"def {found[0]}(cls, {value.arg}{typed}){gives}:\n    return {checked.name}({value.arg})"
    [made] = source_at(text, item)
    assert isinstance(made, ast.FunctionDef)
    made.decorator_list = [call.func]
    return made


Setting = tuple[str, ast.expr, ast.stmt]


def is_on(item: ast.stmt) -> bool:
    found = constant(item)
    return found is not None and bool_literal(found[1].value) is True


def check_removed(node: ast.ClassDef, written: list[Setting], alone: bool) -> None:
    removed = [(name, item) for name, _, item in written if name in REMOVED_SETTINGS]
    if not removed:
        return
    names = ", ".join(f"`{name}`" for name, _ in removed)
    message = f"pydantic 2 has no setting {names}: it warns and goes on without it"
    if any(name == "allow_mutation" and not is_on(item) for name, item in removed):
        raise error_at(removed[0][1], Code.UNSUPPORTED_SYNTAX, message, help_only("write `frozen = True`"))
    gone = [item for _, item in removed]
    edits = [deleted_lines(item) for item in gone]
    if all(item in gone for item in node.body):
        edits = [replaced(node, "pass") if alone else deleted_lines(node)]
    fix = Fix("take it out, which changes nothing", Applicability.SAFE, tuple(edits))
    raise error_at(removed[0][1], Code.UNSUPPORTED_SYNTAX, message, fix)


def check_renamed(written: list[Setting]) -> None:
    given = {name for name, _, _ in written}
    renamed = [(name, target, item) for name, target, item in written if name in RENAMED_SETTINGS]
    if not renamed:
        return
    names = ", ".join(f"`{name}` is `{RENAMED_SETTINGS[name]}`" for name, _, _ in renamed)
    message = f"pydantic 2 warns and goes on without a setting under its old name: {names}"
    edits = tuple(
        deleted_lines(item) if RENAMED_SETTINGS[name] in given else replaced(target, RENAMED_SETTINGS[name])
        for name, target, item in renamed
    )
    kept = all(RENAMED_SETTINGS[name] in given for name, _, _ in renamed)
    advice = "take the old name out, as the new one is set too" if kept else NEW_NAME
    fix = Fix(advice, Applicability.SAFE if kept else Applicability.UNSAFE, edits)
    raise error_at(renamed[0][1], Code.UNSUPPORTED_SYNTAX, message, fix)


def settings(node: ast.ClassDef, alone: bool) -> ast.stmt:
    written: list[Setting] = []
    keywords: list[ast.keyword] = []
    if node.bases:
        message = "a `Config` class with a base takes settings from elsewhere, which typethon reads in the model alone"
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, message, help_only("write each setting in this class"))
    for item in node.body:
        if isinstance(item, ast.Pass) or is_docstring(item):
            continue
        found = constant(item)
        if found is None:
            message = "a `Config` class holds settings, as `extra = 'forbid'`"
            raise error_at(item, Code.INVALID_CLASS_DEFINITION, message)
        name, value = found[0], found[1].value
        assert isinstance(item, ast.Assign | ast.AnnAssign)
        target = item.targets[0] if isinstance(item, ast.Assign) else item.target
        written.append((name, target, item))
        keywords.append(placed(ast.keyword(name, value), item))
    check_removed(node, written, alone)
    check_renamed(written)
    return assigning("model_config", placed(ast.Call(loaded("ConfigDict", node), [], keywords), node), node)


def converted(
    node: ast.ClassDef, functions: Mapping[str, ast.FunctionDef], known: Container[str], errors: Diagnostics
) -> None:
    both = [item for item in node.body if (found := constant(item)) is not None and found[0] == "model_config"]
    for i, item in enumerate(node.body):
        with errors.within():
            if isinstance(item, ast.ClassDef) and item.name == SETTINGS:
                if both:
                    message = "a model has `model_config` or a `Config` class, and pydantic refuses both"
                    raise error_at(item, Code.INVALID_CLASS_DEFINITION, message, help_only("move its settings"))
                node.body[i] = settings(item, len(node.body) == 1)
            elif isinstance(item, ast.FunctionDef):
                decorated(item, known)
            else:
                made = reused(item, functions)
                node.body[i] = decorated(made, known) if isinstance(made, ast.FunctionDef) else made


class V1Reads(Transformer):
    def __init__(self, own: Mapping[str, set[str]], extra: bool, errors: Diagnostics) -> None:
        self.own = own
        self.extra = extra
        self.errors = errors
        self.current = ""

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        outer, self.current = self.current, node.name
        self.generic_visit(node)
        self.current = outer
        return node

    def model_of(self, e: ast.expr) -> str | None:
        name = self.current if named(e, ("cls",)) else named_base(e)
        return name if name in self.own else None

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if self.extra and named(node.value, (EXTRA,)) and node.attr in EXTRAS:
            made = placed(ast.Constant(node.attr), node)
            write_as(made, node)
            return made
        model = self.model_of(node.value)
        if node.attr == "__fields_set__":
            return self.renamed(node, "model_fields_set")
        if model is None or node.attr in self.own[model]:
            return node
        if node.attr in REFUSED_METHODS:
            with self.errors.within():
                reason = REFUSED_METHODS[node.attr].format(model)
                raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{node.attr}` {reason}")
        return self.renamed(node, RENAMED_METHODS.get(node.attr, node.attr))

    def renamed(self, node: ast.Attribute, name: str) -> ast.expr:
        if name == node.attr:
            return node
        made = placed(ast.Attribute(node.value, name, node.ctx), node)
        write_as(made, node)
        return made


def model_names(tree: ast.Module, roots: Container[str]) -> dict[str, set[str]]:
    own: dict[str, set[str]] = {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [name for b in node.bases if (name := named_base(b)) is not None]
        if any(name in roots or name in own for name in bases):
            above = [name for base in bases for name in own.get(base, ())]
            own[node.name] = {*above, *(m.name for m in methods_of([node]))}
    return own


def rebuilds(stmt: ast.stmt, models: Container[str]) -> bool:
    call = called_statement(stmt)
    if call is None or call.args or call.keywords or not isinstance(call.func, ast.Attribute):
        return False
    return call.func.attr in REBUILDS and named(call.func.value, models)


def lower_v1(tree: ast.Module, errors: Diagnostics, roots: Container[str]) -> None:
    known = taken_names(tree, ("pydantic",), V1_NAMES)
    own, functions = model_names(tree, roots), members(tree)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and (node.name in own or uses_v1(node, known)):
            converted(node, functions, known, errors)
    if own or known:
        tree.body = [stmt for stmt in tree.body if not rebuilds(stmt, own)]
        V1Reads(own, EXTRA in known, errors).visit(tree)


def uses_v1(node: ast.ClassDef, known: Container[str]) -> bool:
    decorators = [d for m in methods_of([node]) for d in m.decorator_list]
    return any(named(part, known) for d in decorators for part in walk(d))
