import ast
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Diagnostics, Fix, error_at, help_only, replaced
from typethon.middle.library import Libraries
from typethon.syntax.astutil import placed, write_as
from typethon.syntax.expressions import dotted_name
from typethon.syntax.import_forms import defined_names, mark_own_names, unfold_imports, whole_names
from typethon.syntax.imports import Imported, imports_in, is_emptied, table_of, taken_imports
from typethon.syntax.new_nodes import loaded, name_import
from typethon.syntax.scopes import Shadowing
from typethon.validate.imports import (
    CORE_MODULES,
    DEPRECATED_ALIASES,
    builtin_help,
    deprecated_alias,
    importable,
    provided_modules,
    unavailable_import,
)

MODULES = ("abc", "collections.abc", "dataclasses", "enum", "typing")
Member = tuple[str, str]


def moves(i: Imported, libraries: Libraries) -> bool:
    known = (*MODULES, *libraries.modules)
    if i.whole:
        return i.module in known and i.module not in libraries.standing
    return i.absolute and i.renamed and i.module in known and importable(i.module, i.name, libraries)


class Imports:
    def __init__(self, tree: ast.Module, libraries: Libraries) -> None:
        self.libraries = libraries
        moved = taken_imports(tree, partial(moves, libraries=libraries))
        self.modules = table_of(i for i in moved if i.whole)
        self.aliases = table_of(i for i in moved if not i.whole)
        self.given = table_of(i for i in imports_in(tree) if not i.whole)
        self.places = {i.module: i.statement for i in reversed(moved)}
        self.taken = defined_names(tree)

    def gives(self, member: Member) -> bool:
        found = self.given.get(member[1])
        return found is not None and found.qualified == ".".join(member)


class Reads(Shadowing):
    def __init__(self, imports: Imports, errors: Diagnostics) -> None:
        super().__init__()
        self.imports = imports
        self.errors = errors
        self.needed: dict[Member, None] = {}

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if self.visible(node, self.imports.aliases) is None:
            return node
        found = self.imports.aliases[node.id]
        return self.read(node, (found.module, found.name))

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        path = dotted_name(node.value)
        found = self.imports.modules.get(path or "")
        root = node.value
        while isinstance(root, ast.Attribute):
            root = root.value
        if found is None or self.visible(root, {(path or "").partition(".")[0]}) is None:
            self.generic_visit(node)
            return node
        return self.read(node, (found.module, node.attr))

    def read(self, node: ast.Name | ast.Attribute, member: Member) -> ast.expr:
        with self.errors.within():
            problem = self.problem(node, member)
            if problem is not None:
                raise problem
            self.needed[member] = None
        made = loaded(member[1], node)
        write_as(made, node)
        return made

    def problem(self, node: ast.Name | ast.Attribute, member: Member) -> CompileError | None:
        module, name = member
        if module == "typing" and name in DEPRECATED_ALIASES:
            builtin = DEPRECATED_ALIASES[name]
            fix = Fix(builtin_help(builtin), Applicability.SAFE, (replaced(node, builtin),))
            return deprecated_alias(node, name, fix)
        if not importable(module, name, self.imports.libraries):
            stand_in = name_import(module, name, node)
            return unavailable_import(stand_in, self.errors, self.imports.libraries)
        other = name in self.imports.taken or (name in self.imports.given and not self.imports.gives(member))
        if not other and not any(name in found for found in self.hidden):
            return None
        return error_at(
            node,
            Code.NAME_CONFLICT,
            f"typethon reads `{module}.{name}` by the name `{name}`, which this program gives to something else here",
            help_only(f"rename the program's own `{name}`"),
        )


def named_like_a_module(tree: ast.Module, libraries: Libraries) -> set[Member]:
    modules = whole_names(tree)
    members = [i for i in imports_in(tree) if not i.whole and i.name in modules]
    return {(i.module, i.name) for i in members if moves(i, libraries) and i.module in libraries.modules}


def one_module_each(stmt: ast.stmt) -> list[ast.stmt]:
    if not isinstance(stmt, ast.Import) or len(stmt.names) == 1:
        return [stmt]
    return [placed(ast.Import([alias]), stmt) for alias in stmt.names]


def expand_module_names(tree: ast.Module, errors: Diagnostics, libraries: Libraries) -> None:
    tree.body = [part for stmt in tree.body for part in one_module_each(stmt)]
    mark_own_names(tree, {module.partition(".")[0] for module in provided_modules(libraries)})
    apart = dict.fromkeys(libraries.standing - libraries.whole, frozenset[str]())
    for module, names in {**CORE_MODULES, **apart, **libraries.written_out}.items():
        unfold_imports(tree, module, names, errors)
    for module, name in sorted(named_like_a_module(tree, libraries)):
        unfold_imports(tree, module, {name}, errors)
    imports = Imports(tree, libraries)
    if not imports.modules and not imports.aliases:
        return
    reads = Reads(imports, errors)
    reads.visit(tree)
    errors.settle(tree)
    wanted = [m for m in reads.needed if not imports.gives(m)]
    body: list[ast.stmt] = []
    for stmt in tree.body:
        for module, name in [m for m in wanted if imports.places[m[0]] is stmt]:
            body.append(name_import(module, name, stmt))
        body += [] if is_emptied(stmt) else [stmt]
    tree.body = body
