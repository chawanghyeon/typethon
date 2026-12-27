import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    Diagnostics,
    Edit,
    Fix,
    deleted_lines,
    error_at,
    help_only,
    inserted,
)
from typethon.syntax.annotation_parts import name_of
from typethon.syntax.astutil import placed, tree_text
from typethon.syntax.calls import runs_code
from typethon.syntax.declarations import classes_by_name
from typethon.syntax.expressions import is_none, literal_type_name, named
from typethon.syntax.new_nodes import annotated_assign
from typethon.syntax.statements import assigned_name, assigned_value, is_docstring
from typethon.syntax.walk import copied, walk
from typethon.validate.class_shape import (
    attribute_wrapper,
    based_on,
    class_bases,
    field_names,
    initializer,
    is_enum,
    is_record,
    methods_of,
    stores_through,
)

NO_INIT = "\n{indent}def __init__(self) -> None:\n{body}"
UNBOUND = ("staticmethod", "classmethod")
MADE_OBJECTS = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp, ast.Call)
Defaults = dict[str, ast.Assign | ast.AnnAssign]


def body_values(node: ast.ClassDef) -> Defaults:
    if node.decorator_list or is_enum(node) or is_record(node):
        return {}
    found: Defaults = {}
    for item in node.body:
        name = assigned_name(item)
        constant = isinstance(item, ast.AnnAssign) and attribute_wrapper(item.annotation) is not None
        if name is not None and assigned_value(item) is not None and not constant and name != "__slots__":
            assert isinstance(item, ast.Assign | ast.AnnAssign)
            found[name] = item
    return found


def takes_object(method: ast.FunctionDef) -> bool:
    return bool(method.args.args) and not any(named(d, UNBOUND) for d in method.decorator_list)


def stored_by_objects(node: ast.ClassDef, classes: list[ast.ClassDef]) -> set[str]:
    own = {n.attr for method in methods_of([node]) if takes_object(method) for n in stores_through(method)}
    below = [c for c in classes if node.name in class_bases(c)]
    return own.union(*(stored_by_objects(c, classes) for c in below))


def reads(node: ast.AST, receiver: str) -> set[str]:
    return {n.attr for n in walk(node) if isinstance(n, ast.Attribute) and named(n.value, (receiver,))}


def set_first(init: ast.FunctionDef) -> set[str]:
    receiver = init.args.args[0].arg
    found: set[str] = set()
    for s in init.body:
        targets = s.targets if isinstance(s, ast.Assign) else [s.target] if isinstance(s, ast.AnnAssign) else []
        stored = {t.attr for t in targets if isinstance(t, ast.Attribute) and named(t.value, (receiver,))}
        if not stored and any(named(n, (receiver,)) for n in walk(s)):
            break
        found |= stored
    return found


def first_value(source: str, name: str, item: ast.Assign | ast.AnnAssign, receiver: str) -> str:
    assert item.value is not None
    value = ast.get_source_segment(source, item.value) or tree_text(item.value)
    held = tree_text(item.annotation) if isinstance(item, ast.AnnAssign) else literal_type_name(item.value)
    return f"{receiver}.{name}{f': {held}' if held not in (None, 'NoneType') else ''} = {value}"


def start_of(init: ast.FunctionDef) -> ast.stmt:
    first = init.body[1] if len(init.body) > 1 and is_docstring(init.body[0]) else init.body[0]
    calls = isinstance(first, ast.Expr) and "super().__init__(" in tree_text(first)
    at = init.body.index(first) + 1
    return init.body[at] if calls and at < len(init.body) else first


def bare(node: ast.ClassDef, tree: ast.Module) -> bool:
    classes = classes_by_name(tree.body[: tree.body.index(node)] if node in tree.body else [])
    above = [classes.get(name_of(b)) for b in node.bases]
    return all(c is not None and initializer(c) is None and not c.decorator_list and bare(c, tree) for c in above)


def written_init(source: str, node: ast.ClassDef, moved: Defaults, tree: ast.Module) -> Edit | None:
    init = initializer(node)
    if init is None:
        if not bare(node, tree):
            return None
        last = max(moved.values(), key=lambda s: s.lineno)
        indent = " " * last.col_offset
        first = f"{indent}    super().__init__()\n" if node.bases else ""
        body = first + "".join(f"{indent}    {first_value(source, name, s, 'self')}\n" for name, s in moved.items())
        return inserted((last.end_lineno or last.lineno) + 1, NO_INIT.format(indent=indent, body=body))
    before, receiver = start_of(init), init.args.args[0].arg
    lines = [f"{first_value(source, name, s, receiver)}\n{' ' * before.col_offset}" for name, s in moved.items()]
    return inserted(before.lineno, "".join(lines), before.col_offset)


def makes_object(item: ast.Assign | ast.AnnAssign) -> bool:
    return item.value is not None and any(isinstance(n, MADE_OBJECTS) for n in walk(item.value))


def moved_fix(source: str, node: ast.ClassDef, fields: Defaults, tree: ast.Module) -> Fix | None:
    init = initializer(node)
    kept = set_first(init) if init is not None else set()
    moved = {name: item for name, item in fields.items() if name not in kept}
    once = any(item.value is not None and runs_code(item.value) for item in fields.values())
    if once or any(map(makes_object, moved.values())) or reads(tree, node.name) & set(fields):
        return None
    made = written_init(source, node, moved, tree) if moved else None
    if moved and made is None:
        return None
    gone = tuple(deleted_lines(item) for item in fields.values())
    message = "set it in `__init__`" if moved else "take it out: `__init__` sets it"
    return Fix(message, Applicability.UNSAFE, (*gone, *([] if made is None else [made])))


def reject_class_defaults(tree: ast.Module, errors: Diagnostics) -> None:
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    for node in classes:
        values = body_values(node)
        stored = stored_by_objects(node, classes) if values else set()
        fields = {name: item for name, item in values.items() if name in stored}
        if not fields:
            continue
        name, first = next(iter(fields.items()))
        node.body = [item for item in node.body if item not in fields.values()] or [ast.Pass()]
        errors.members |= set(fields)
        with errors.within():
            message = f"`{name}` has a value in the class body, which every object shares, and a method sets it on one"
            advice = help_only(f"set `self.{name}` in `__init__`, and leave it out of the class body")
            fix = moved_fix(errors.text_at(first), node, fields, tree) or advice
            raise error_at(first, Code.INVALID_CLASS_DEFINITION, message, fix)


def inherited(node: ast.ClassDef, classes: list[ast.ClassDef]) -> set[str]:
    above = [c for c in classes if c.name in class_bases(node)]
    return {name for c in above for name in field_names(c) | inherited(c, classes)}


def written_above(node: ast.ClassDef, name: str, classes: list[ast.ClassDef]) -> ast.expr | None:
    for above in [c for c in classes if c.name in class_bases(node)]:
        item = next((i for i in above.body if isinstance(i, ast.AnnAssign) and named(i.target, (name,))), None)
        if item is not None and attribute_wrapper(item.annotation) is not None:
            return item.annotation
        found = written_above(above, name, classes)
        if found is not None:
            return found
    return None


def type_empty_values(node: ast.ClassDef, classes: list[ast.ClassDef]) -> None:
    for i, item in enumerate(node.body):
        name = assigned_name(item)
        if name is not None and isinstance(item, ast.Assign) and is_none(item.value):
            annotation = written_above(node, name, classes)
            node.body[i] = item if annotation is None else annotated_assign(item, copied(annotation))


def read_values_as_constants(tree: ast.Module) -> None:
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    for node in classes:
        fields = inherited(node, classes)
        for name, item in [] if based_on(node, "Protocol") else body_values(node).items():
            if isinstance(item, ast.AnnAssign) and name not in fields:
                held = placed(ast.Name("ClassVar", ast.Load()), item.annotation)
                item.annotation = placed(ast.Subscript(held, item.annotation, ast.Load()), item.annotation)
    for node in classes:
        type_empty_values(node, classes)
