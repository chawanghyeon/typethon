import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    INNER_LINE,
    NEXT_LINE,
    Applicability,
    Diagnostics,
    Edit,
    Fix,
    deleted_lines,
    error_at,
    help_only,
    line_before,
    lines_replaced,
    replaced,
)
from typethon.syntax.annotation_parts import name_of
from typethon.syntax.astutil import placed, source_text, tree_text
from typethon.syntax.calls import runs_code
from typethon.syntax.declarations import classes_by_name, decorated_by, field_name
from typethon.syntax.expressions import is_literal, is_none, literal_type_name, named
from typethon.syntax.names import attributes_in, loaded_names
from typethon.syntax.new_nodes import annotated_assign
from typethon.syntax.scopes import bound_names, global_names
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
    members,
    methods_of,
    stores_through,
)

NO_INIT = f"{NEXT_LINE}def __init__(self) -> None:"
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
    text = ast.get_source_segment(source, item.value)
    value = tree_text(item.value) if text is None or "\n" in text else text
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


def written_init(source: str, node: ast.ClassDef, moved: Defaults, tree: ast.Module) -> tuple[ast.stmt, Edit] | None:
    init = initializer(node)
    if init is None:
        if not bare(node, tree):
            return None
        last = max(moved.values(), key=lambda s: s.lineno)
        lines = [first_value(source, name, s, "self") for name, s in moved.items()]
        body = [NO_INIT, *(["super().__init__()"] if node.bases else []), *lines]
        return last, lines_replaced(last, INNER_LINE.join(body))
    before, receiver = start_of(init), init.args.args[0].arg
    lines = [first_value(source, name, s, receiver) for name, s in moved.items()]
    return before, line_before(before, NEXT_LINE.join(lines))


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
    gone = [deleted_lines(item) for item in fields.values() if made is None or item is not made[0]]
    message = "set it in `__init__`" if moved else "take it out: `__init__` sets it"
    return Fix(message, Applicability.UNSAFE, (*gone, *([] if made is None else [made[1]])))


def classes_below(node: ast.ClassDef, classes: list[ast.ClassDef]) -> list[ast.ClassDef]:
    own = [c for c in classes if node.name in class_bases(c)]
    return [below for c in own for below in [c, *classes_below(c, classes)]]


def runs_base_init(node: ast.ClassDef, fields: set[str]) -> bool:
    init = initializer(node)
    for s in [] if init is None else init.body:
        if isinstance(s, ast.Expr) and "super().__init__(" in tree_text(s):
            return True
        if attributes_in(s) & fields:
            return False
    return init is None and not node.decorator_list


def builds_beside(node: ast.ClassDef, family: list[ast.ClassDef], tree: ast.Module) -> bool:
    classes = classes_by_name(tree.body)
    others = [classes[name] for name in class_bases(node) if name in classes and classes[name] not in family]
    return any(initializer(c) is not None or not bare(c, tree) for c in others)


def gives_class(e: ast.expr, names: set[str]) -> bool:
    if isinstance(e, ast.Call):
        return named(e.func, ("type",))
    return named(e, names) or (isinstance(e, ast.Attribute) and e.attr == "__class__")


def read_on_class(family: list[ast.ClassDef], fields: set[str], tree: ast.Module) -> bool:
    given = [m.args.args[0].arg for m in methods_of(family) if m.args.args and decorated_by(m, "classmethod")]
    names = {*given, *(c.name for c in family)}
    return any(isinstance(n, ast.Attribute) and n.attr in fields and gives_class(n.value, names) for n in walk(tree))


def names_differ(node: ast.ClassDef, fields: Defaults, tree: ast.Module) -> bool:
    read = set().union(*(loaded_names(item.value) for item in fields.values() if item.value is not None))
    init = initializer(node)
    held = {*fields, *members(node), *map(assigned_name, node.body), *global_names(walk(tree))}
    return bool(read & (held if init is None else held | bound_names(init)))


def stays_shared(node: ast.ClassDef, fields: Defaults, tree: ast.Module) -> bool:
    lower = classes_below(node, [c for c in tree.body if isinstance(c, ast.ClassDef)])
    init, names, family = initializer(node), set(fields), [node, *lower]
    moved = names if init is None else names - set_first(init)
    given = {assigned_name(item) for c in lower for item in c.body if assigned_value(item) is not None}
    built = all(runs_base_init(c, names) and not builds_beside(c, family, tree) for c in lower)
    return bool(moved & given) or not built or names_differ(node, fields, tree) or read_on_class(family, names, tree)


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
            shared = stays_shared(node, fields, tree)
            fix = None if shared else moved_fix(errors.text_at(first), node, fields, tree)
            raise error_at(first, Code.INVALID_CLASS_DEFINITION, message, fix or advice)


def declared_defaults(node: ast.ClassDef) -> dict[str, ast.AnnAssign]:
    if initializer(node) is None or not node.decorator_list or is_enum(node) or is_record(node):
        return {}
    given = [item for item in node.body if isinstance(item, ast.AnnAssign) and item.value is not None]
    return {field_name(item): item for item in given if attribute_wrapper(item.annotation) is None}


def started_fix(source: str, node: ast.ClassDef, fields: dict[str, ast.AnnAssign], tree: ast.Module) -> Fix | None:
    init = initializer(node)
    literal = all(item.value is not None and is_literal(item.value) for item in fields.values())
    if init is None or not literal or stays_shared(node, {**fields}, tree) or reads(tree, node.name) & set(fields):
        return None
    before, receiver, kept = start_of(init), init.args.args[0].arg, set_first(init)
    lines = [
        f"{receiver}.{name} = {source_text(i.value)}" for name, i in fields.items() if i.value and name not in kept
    ]
    bare_fields = [replaced(item, f"{name}: {source_text(item.annotation)}") for name, item in fields.items()]
    started = [line_before(before, NEXT_LINE.join(lines))] if lines else []
    message = "set it in `__init__`" if lines else "leave its value out: `__init__` sets it"
    return Fix(message, Applicability.UNSAFE, (*bare_fields, *started))


def reject_declared_defaults(tree: ast.Module, errors: Diagnostics) -> None:
    for node in [node for node in tree.body if isinstance(node, ast.ClassDef)]:
        fields = declared_defaults(node)
        if not fields:
            continue
        name, first = next(iter(fields.items()))
        with errors.within():
            message = f"`{name}` has a value in the class body, and `{node.name}` has an `__init__` of its own"
            advice = help_only(f"set `self.{name}` in `__init__`, and leave its value out of the class body")
            fix = started_fix(errors.text_at(first), node, fields, tree)
            refusal = error_at(first, Code.INVALID_CLASS_DEFINITION, message, fix or advice)
            for item in fields.values():
                item.value = None
            raise refusal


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
