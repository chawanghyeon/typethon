import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Diagnostics, Fix, error_at, help_only, replaced
from typethon.middle.system import dotted
from typethon.syntax.astutil import Shadowing, loaded, name_import, write_as
from typethon.syntax.import_forms import defined_names, local_name
from typethon.validate.imports import DEPRECATED_ALIASES, deprecated_alias, importable, unavailable_import

MODULES = ("abc", "collections.abc", "dataclasses", "decimal", "enum", "typing", "uuid", "zoneinfo")
RENAMED = (*MODULES, "datetime")
Member = tuple[str, str]


class Imports:
    def __init__(self, tree: ast.Module) -> None:
        self.tree = tree
        self.modules: dict[str, str] = {}
        self.aliases: dict[str, Member] = {}
        self.given: dict[str, Member] = {}
        self.places: dict[str, ast.stmt] = {}
        for stmt in tree.body:
            if isinstance(stmt, ast.Import | ast.ImportFrom):
                stmt.names = [a for a in stmt.names if not self.takes(stmt, a)]
        self.taken = defined_names(ast.Module([s for s in tree.body if not self.gone(s)], []))

    def gone(self, stmt: ast.stmt) -> bool:
        return isinstance(stmt, ast.Import | ast.ImportFrom) and not stmt.names

    def takes(self, stmt: ast.Import | ast.ImportFrom, alias: ast.alias) -> bool:
        local = local_name(alias)
        if isinstance(stmt, ast.Import):
            if alias.name in MODULES:
                self.modules[local] = alias.name
                self.places.setdefault(alias.name, stmt)
            return alias.name in MODULES
        module = stmt.module if stmt.level == 0 else None
        renamed = module in RENAMED and local != alias.name and importable(module, alias.name)
        if module is not None and renamed:
            self.aliases[local] = (module, alias.name)
            self.places.setdefault(module, stmt)
        else:
            self.given[local] = (module or "", alias.name)
        return renamed


class Reads(Shadowing):
    def __init__(self, imports: Imports, errors: Diagnostics) -> None:
        super().__init__()
        self.imports = imports
        self.errors = errors
        self.needed: dict[Member, None] = {}

    def visit_Name(self, node: ast.Name) -> ast.expr:
        found = self.visible(node, self.imports.aliases)
        return node if found is None else self.read(node, self.imports.aliases[found])

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        path = dotted(node.value)
        module = self.imports.modules.get(path or "")
        root = node.value
        while isinstance(root, ast.Attribute):
            root = root.value
        if module is None or self.visible(root, {(path or "").partition(".")[0]}) is None:
            self.generic_visit(node)
            return node
        return self.read(node, (module, node.attr))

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
            fix = Fix(f"write `{builtin}[...]`", Applicability.SAFE, (replaced(node, builtin),))
            return deprecated_alias(node, name, fix)
        if not importable(module, name):
            stand_in = name_import(module, name, node)
            return unavailable_import(stand_in, self.imports.tree)
        other = self.imports.given.get(name, member) != member or name in self.imports.taken
        if not other and not any(name in found for found in self.hidden):
            return None
        return error_at(
            node,
            Code.NAME_CONFLICT,
            f"typethon reads `{module}.{name}` by the name `{name}`, which this program gives to something else here",
            help_only(f"rename the program's own `{name}`"),
        )


def expand_module_names(tree: ast.Module, errors: Diagnostics) -> None:
    imports = Imports(tree)
    if not imports.modules and not imports.aliases:
        return
    reads = Reads(imports, errors)
    reads.visit(tree)
    errors.abort_if_errors()
    wanted = [m for m in reads.needed if imports.given.get(m[1]) != m]
    body: list[ast.stmt] = []
    for stmt in tree.body:
        for module, name in [m for m in wanted if imports.places[m[0]] is stmt]:
            body.append(name_import(module, name, stmt))
        body += [] if imports.gone(stmt) else [stmt]
    tree.body = body
