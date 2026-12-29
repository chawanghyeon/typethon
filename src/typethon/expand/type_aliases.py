import ast
from collections import Counter
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.middle.library import Libraries
from typethon.middle.types import BUILTIN_CLASSES, PRIMS
from typethon.syntax.annotation_parts import (
    QUOTED,
    annotated_layer,
    annotation_members,
    ends_annotated,
    generic_name,
    subscripts,
    type_names,
    unquoted,
)
from typethon.syntax.astutil import placed, relocated, source_text, write_as
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import is_none, named
from typethon.syntax.imports import imports_by_name, imports_in
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import loaded, name_import, store_name
from typethon.syntax.scopes import Shadowing, global_names
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, children, copied, walk
from typethon.validate.class_shape import TYPE_STATEMENT, constant, declared_alias, is_type_form
from typethon.validate.exports import bound_by

Aliases = dict[str, ast.expr]
ABSTRACT_BASES = ("Mapping", "MutableMapping", "Sequence", "MutableSequence", "Iterable")
JSON_PARTS = {
    "dict": 'dict[str, "{}"]',
    "list": 'list["{}"]',
    "str": "str",
    "float": "float",
    "bool": "bool",
    "None": "None",
}
UNFIT = ""


def written_aliases(tree: ast.Module, known: set[str], errors: Diagnostics) -> Aliases:
    found: Aliases = {}
    for node in tree.body:
        with errors.within():
            declared, assigned = declared_alias(node), constant(node)
            if declared is not None and not declared[2]:
                found[declared[0]] = unquoted(declared[1])
            elif assigned is not None and isinstance(node, ast.Assign) and is_type_form(node.value, known | set(found)):
                found[assigned[0]] = node.value
    return found


def closed(found: Aliases) -> Aliases:
    left, done = dict(found), Aliases()
    while ready := [name for name, value in left.items() if not type_names(value) & set(left)]:
        done |= {name: left.pop(name) for name in ready}
    return done


class AliasWriter(Transformer):
    def __init__(self, aliases: Aliases) -> None:
        self.aliases = aliases
        self.names_types = True

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if not named(node, self.aliases):
            return node
        made: ast.expr = self.visit(copied(self.aliases[node.id]))
        return relocated(made, node)

    def visit_Constant(self, node: ast.Constant) -> ast.expr:
        if not self.names_types or not names_in(node) & set(self.aliases):
            return node
        return relocated(self.visit(unquoted(node)), node)

    def beside_types(self, node: ast.expr) -> ast.expr:
        outer, self.names_types = self.names_types, False
        self.generic_visit(node)
        self.names_types = outer
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        return self.beside_types(node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        if generic_name(node) == "Literal":
            return node
        if not ends_annotated(node) or not isinstance(node.slice, ast.Tuple):
            self.generic_visit(node)
            return node
        held, *metadata = node.slice.elts
        node.slice.elts = [self.visit(held), *map(self.beside_types, metadata)]
        return node

    def annotation(self, ann: ast.expr) -> ast.expr:
        if not (type_names(ann) | names_in(ann)) & set(self.aliases):
            return ann
        before = copied(ann)
        made: ast.expr = self.visit(unquoted(ann))
        write_as(made, before)
        if not any(named(n, self.aliases) for n in walk(before)):
            vars(made)[QUOTED] = True
        return made


def write_aliases(stmt: ast.stmt, written: AliasWriter) -> None:
    for node in walk(stmt):
        if isinstance(node, ast.arg | ast.AnnAssign) and node.annotation is not None:
            node.annotation = written.annotation(node.annotation)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.returns is not None:
            node.returns = written.annotation(node.returns)
        elif isinstance(node, ast.ClassDef):
            node.bases = [written.annotation(b) if isinstance(b, ast.Subscript) else b for b in node.bases]


def names_classes(value: ast.expr, known: Container[str]) -> bool:
    parts = value.elts if isinstance(value, ast.Tuple) and value.elts else [value]
    return all(named(part, known) for part in parts)


def class_aliases(tree: ast.Module, given: set[str]) -> Aliases:
    times = Counter(name for stmt in tree.body for name in bound_by(stmt))
    imports = Counter((i.local, i.module) for i in imports_in(tree) if not i.whole and i.name == i.local)
    imported = {name for (name, _), count in imports.items() if count == times[name]}
    known = {name for name in given if name not in times or name in imported}
    once = {name for name, count in times.items() if count == 1} - global_names(walk(tree))
    functions = set[str]()
    found: Aliases = {}
    for stmt in tree.body:
        assigned = constant(stmt) if declared_alias(stmt) is None else None
        if defines(stmt) and stmt.name in once:
            (known if isinstance(stmt, ast.ClassDef) else functions).add(stmt.name)
        elif assigned is None or assigned[0] not in once:
            continue
        elif named(assigned[1].value, functions) and isinstance(stmt, ast.Assign):
            functions.add(assigned[0])
            found[assigned[0]] = assigned[1].value
        elif names_classes(assigned[1].value, {*known, *found}):
            found[assigned[0]] = assigned[1].value
    return found


def flat_parts(e: ast.Tuple) -> list[ast.expr]:
    return [kept for part in e.elts for kept in (flat_parts(part) if isinstance(part, ast.Tuple) else [part])]


class ClassWriter(Shadowing):
    def __init__(self, aliases: Aliases) -> None:
        super().__init__()
        self.aliases = aliases
        self.apart = set[str]()

    def visit_Name(self, node: ast.Name) -> ast.expr:
        name = self.visible(node, self.aliases) if isinstance(node.ctx, ast.Load) else None
        if name is None:
            return node
        if any(read_names(self.aliases[name]) & held for held in self.hidden):
            self.apart.add(name)
            return node
        made: ast.expr = relocated(self.visit(copied(self.aliases[name])), node)
        write_as(made, node)
        return made

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        tested = node.args[1] if named(node.func, ("isinstance",)) and len(node.args) == 2 else None
        if isinstance(tested, ast.Tuple):
            tested.elts = flat_parts(tested)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        node.bases = [self.visit(base) for base in node.bases]
        node.decorator_list = [self.visit(part) for part in node.decorator_list]
        node.keywords = [self.visit(part) for part in node.keywords]
        own = {name for item in node.body for name in bound_by(item)}
        for item in node.body:
            self.hidden.append(set() if defines(item) else own)
            self.visit(item)
            self.hidden.pop()
        return node


def write_classes(tree: ast.Module, aliases: Aliases) -> None:
    if not aliases:
        return
    writer = ClassWriter(aliases)
    writer.visit(tree)
    dropped = {name for name, value in aliases.items() if not named(value, PRIMS)}
    plain = {
        s.name: s for s in tree.body if isinstance(s, ast.FunctionDef | ast.AsyncFunctionDef) and not s.decorator_list
    }
    kept: list[ast.stmt] = []
    for stmt in tree.body:
        named_here = set(bound_by(stmt)) & (set(aliases) if isinstance(stmt, ast.AnnAssign) else dropped)
        name = None if defines(stmt) else next(iter(named_here), None)
        if name is None:
            kept.append(stmt)
        elif name in writer.apart and (func := plain.get(source_text(aliases[name]))) is not None:
            kept.append(second_function(func, name))
    tree.body = kept


def second_function(func: ast.FunctionDef | ast.AsyncFunctionDef, name: str) -> ast.stmt:
    made = copied(func)
    made.name = name
    return made


def names_in(value: ast.expr) -> set[str]:
    if generic_name(value) == "Literal":
        return set()
    held = unquoted(value)
    if isinstance(held, ast.Name):
        return {held.id}
    if ends_annotated(held):
        return names_in(annotated_layer(held)[0])
    return set().union(*(names_in(part) for part in children(held) if isinstance(part, ast.expr)))


def leads_back(name: str, uses: dict[str, set[str]]) -> bool:
    seen, left = set[str](), set(uses[name])
    while left - seen:
        step = left - seen
        seen |= step
        left = set().union(*(uses[n] for n in step))
    return name in seen


def recursive(found: Aliases) -> list[str]:
    uses = {name: names_in(value) & set(found) for name, value in found.items()}
    return [name for name in uses if leads_back(name, uses)]


def json_part(name: str, member: ast.expr) -> str:
    if is_none(member):
        return "None"
    if isinstance(member, ast.Name):
        return member.id if member.id in (*JSON_PARTS, "int") else UNFIT
    if not isinstance(member, ast.Subscript):
        return UNFIT
    kind, held = generic_name(member), [unquoted(part) for part in subscripts(member)]
    keyed = kind == "dict" and len(held) == 2 and named(held[0], ("str",))
    fits = (keyed or (kind == "list" and len(held) == 1)) and named(held[-1], (name,))
    return kind if fits and kind is not None else UNFIT


def json_members(name: str, found: Aliases) -> set[str]:
    left = dict(found)
    members, parts = annotation_members(left.pop(name)), set[str]()
    while members:
        member = members.pop()
        if isinstance(member, ast.Name) and member.id in left:
            members += annotation_members(left.pop(member.id))
        else:
            parts.add(json_part(name, member))
    return parts - {"int"}


def names_itself(name: str, found: Aliases) -> CompileError:
    value, parts = found[name], json_members(name, found)
    missing = [text.format(name) for part, text in JSON_PARTS.items() if part not in parts]
    if UNFIT not in parts and {"str", "float", "bool"} & parts:
        return error_at(
            value,
            Code.INVALID_TYPE_FORM,
            f"`{name}` holds some kinds of a JSON value, and typethon reads such a type as `Any`, which holds all",
            help_only(f"add `| {' | '.join(missing)}`"),
        )
    return error_at(
        value,
        Code.INVALID_TYPE_FORM,
        f"`{name}` names itself, and a type alias is another name for a type that is already complete",
        help_only(f"write a `@dataclass` class `{name}` with a field that holds it, `items: {source_text(value)}`"),
    )


def read_as_any(node: ast.stmt, names: Container[str]) -> ast.stmt:
    found = declared_alias(node) or constant(node)
    if found is None or found[0] not in names:
        return node
    if TYPE_STATEMENT is not None and isinstance(node, TYPE_STATEMENT):
        vars(node)["value"] = loaded("Any", node)
        return node
    alias = loaded("TypeAlias", node)
    return placed(ast.AnnAssign(store_name(found[0], node), alias, loaded("Any", node), 1), node)


def settle_recursive(tree: ast.Module, found: Aliases, errors: Diagnostics) -> Aliases:
    read = [name for name in recursive(found) if json_members(name, found) == set(JSON_PARTS)]
    if read:
        tree.body = [read_as_any(node, read) for node in tree.body]
        wanted = [name for name in ("Any", "TypeAlias") if not imports_by_name(tree, name)]
        at = after_imports(tree.body)
        tree.body[at:at] = [name_import("typing", name, tree.body[at]) for name in wanted]
    settled = {name: loaded("Any", value) if name in read else value for name, value in found.items()}
    refused = recursive(settled)
    for name in refused:
        with errors.within():
            raise names_itself(name, settled)
    return {name: value for name, value in settled.items() if name not in refused}


def expand_type_aliases(tree: ast.Module, errors: Diagnostics, libraries: Libraries) -> None:
    classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    found = written_aliases(tree, {*PRIMS, *libraries.types, *libraries.classes, *libraries.hidden, *classes}, errors)
    plain = {name: value for name, value in found.items() if name not in classes}
    aliases = closed(settle_recursive(tree, plain, errors))
    for node in tree.body if aliases else []:
        with errors.within():
            write_aliases(node, AliasWriter(aliases))
    tested = {*BUILTIN_CLASSES, *ABSTRACT_BASES, *libraries.exceptions, *libraries.classes}
    write_classes(tree, class_aliases(tree, tested))
