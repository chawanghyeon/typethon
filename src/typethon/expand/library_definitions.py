import ast
from collections.abc import Collection, Iterable, Mapping
from functools import partial

from typethon.diagnostics.errors import LIBRARY_LINE, CompileError, Diagnostics, span_of
from typethon.expand.library_imports import collect_imports, redefined
from typethon.expand.library_source import Source, provided, read
from typethon.expand.library_uses import Names, Rewriter, names_definition
from typethon.expand.shadowed_imports import bound_inside, move_imports
from typethon.middle.library import QUALIFIER, SIBLINGS, Libraries, Template
from typethon.syntax.astutil import LOCATED, placed
from typethon.syntax.import_forms import Unfolding
from typethon.syntax.imports import imported_by, imports_in
from typethon.syntax.names import read_names
from typethon.syntax.scopes import NameMap, hide_locals
from typethon.syntax.walk import copied, walk


class Renamer(NameMap):
    nested = 0

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        if not self.nested:
            self.rename(node)
        self.generic_visit(node)
        return node

    def rename(self, node: ast.FunctionDef | ast.ClassDef) -> None:
        node.name = self.names.get(node.name, node.name)

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.rename(node)
        targets = [t for s in node.body if isinstance(s, ast.Assign) for t in s.targets if isinstance(t, ast.Name)]
        members = [(target, target.id) for target in targets]
        self.nested += 1
        self.generic_visit(node)
        self.nested -= 1
        for target, name in members:
            target.id = name
        return node

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        first = node.args[0] if node.args else None
        if (
            isinstance(node.func, ast.Name)
            and node.func.id in ("TypeVar", "NewType")
            and isinstance(first, ast.Constant)
        ):
            first.value = self.names.get(str(first.value), first.value)
        return node


def closure(source: Source, names: Iterable[str], parts: Collection[str] = ()) -> set[str]:
    keep: set[str] = set()
    work = list(names)
    while work:
        name = work.pop()
        if name not in keep:
            keep.add(name)
            work += [n for n in read_names(source.defs[name]) if n in source.defs]
            work += [f"{name}{QUALIFIER}{part}" for part in parts if f"{name}{QUALIFIER}{part}" in source.defs]
            work += [f"{name}{part}" for part in SIBLINGS if f"{name}{part}" in source.defs]
    return keep


def moved_into_library(node: ast.AST) -> None:
    for part in walk(node):
        if isinstance(part, LOCATED):
            part.lineno -= LIBRARY_LINE
            if part.end_lineno is not None:
                part.end_lineno -= LIBRARY_LINE


def kept_definitions(source: Source, used: set[str], parts: Collection[str], template: Template | None) -> set[str]:
    keep = closure(source, used, parts)
    if template is None:
        return keep
    return keep | (closure(source, (template.name, *template.needs)) - template.replaced)


def own_copy(stmt: ast.stmt, renames: Mapping[str, str]) -> ast.stmt:
    made = Renamer(renames).visit(copied(stmt))
    hide_locals(made)
    return made


def offered_by(libraries: Libraries, module: str, shown: str) -> str | None:
    here = read(libraries.sources[module], module).defs.get(shown)
    if not isinstance(here, ast.ClassDef):
        return module
    offering = [(m, held) for m, held in libraries.sources.items() if shown in provided(held, m)]
    offered = [(m, read(held, m).defs.get(shown)) for m, held in offering]
    return next((m for m, there in offered if there is not None and ast.dump(there) == ast.dump(here)), None)


def include_library(tree: ast.Module, errors: Diagnostics, libraries: Libraries, executable: bool = True) -> None:
    problems: list[CompileError] = []
    written = ast.Module([s for s in tree.body if span_of(s).line <= 0], [])
    given = {i.path for i in imports_in(tree) if not i.whole}
    move_imports(tree, given & bound_inside(written), errors, libraries)
    imports = collect_imports(tree, problems, libraries)
    if not imports.statements:
        return
    errors.standing |= set(imports.names) if problems else set()
    problems += redefined(tree, imports)
    names = Names(tree, libraries)
    rewriter = Rewriter(imports, names, tree, libraries, executable)
    for forms in rewriter.forms.values():
        forms.start(tree)
    body = rewriter.module(tree.body)
    problems += rewriter.problems
    for problem in problems:
        with errors.within():
            raise problem
    if problems:
        errors.drop_failed()
    kept = set(errors.survivors(body))
    left = [s for s in body if s in kept or imports.module_of(s) is not None]
    tree.body = splice(left, rewriter, libraries.sources)
    for module, wanted_by in rewriter.required.items():
        if not any(isinstance(s, ast.Import) and s.names[0].name == module for s in tree.body):
            tree.body.insert(0, placed(ast.Import([ast.alias(module)]), imports.first(wanted_by)))
    errors.shown.update(names.shown())
    errors.forms.update(names.forms)
    for (module, name), internal in names.internal.items():
        shown = names.display(name)
        home = libraries.imported_from.get((module, shown), module)
        errors.sources[internal] = f"{home}.{shown}"
        if names_definition(libraries.sources[module], (module, shown)):
            errors.homes[shown] = home
        elif shown not in errors.homes:
            errors.inner[shown] = partial(offered_by, libraries, module, shown)
    errors.library_at = span_of(imports.statements[0][0])


def distinct_statements(statements: list[ast.stmt], seen: set[tuple[str | None, str]]) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for stmt in statements:
        if isinstance(stmt, ast.Import | ast.ImportFrom):
            module = stmt.module if isinstance(stmt, ast.ImportFrom) else None
            stmt.names = [a for a in stmt.names if (module, a.name) not in seen]
            seen |= {(module, a.name) for a in stmt.names}
            if not stmt.names:
                continue
        elif isinstance(stmt, ast.ClassDef | ast.FunctionDef):
            if (None, stmt.name) in seen:
                continue
            seen.add((None, stmt.name))
        out.append(stmt)
    return out


def library_statements(module: str, rewriter: Rewriter) -> list[ast.stmt]:
    names, used = rewriter.names, rewriter.used[module]
    source = read(rewriter.libraries[module], module)
    defined = {name for name in used if name in source.defs}
    template = rewriter.forms[module].template(used - defined)
    keep = kept_definitions(source, defined, names.parts, template)
    renames = {name: names((module, name)) for name in keep}
    copies = {name: names((module, name)) for name in used - defined}
    out = [own_copy(stmt, renames) for stmt in source.imports]
    roots = {i.module.partition(".")[0] for stmt in out for i in imported_by(stmt) if i.whole}
    for name, stmt in source.defs.items():
        if name in keep:
            out.append(own_copy(stmt, renames))
        if template is not None and name == template.name:
            out += template.write(stmt, copies, renames)
    for stmt in out:
        for root in roots:
            Unfolding(root, {root: None}).visit(stmt)
        moved_into_library(stmt)
    return out


def splice(body: list[ast.stmt], rewriter: Rewriter, modules: Iterable[str]) -> list[ast.stmt]:
    imports = rewriter.imports
    library = {m: library_statements(m, rewriter) for m in modules if rewriter.used.get(m)}
    placed_at = {id(imports.first(m)): library[m] for m in library}
    out: list[ast.stmt] = []
    seen: set[tuple[str | None, str]] = set()
    for stmt in body:
        if imports.module_of(stmt) is None:
            out.append(stmt)
        else:
            out += distinct_statements(placed_at.get(id(stmt), []), seen)
    return out
