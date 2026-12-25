import ast
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Fix, error_at, help_only
from typethon.expand.library_source import provided
from typethon.middle.library import Key, Libraries, Library
from typethon.syntax.import_forms import local_name, whole_names
from typethon.syntax.imports import loads_from
from typethon.syntax.names import is_store
from typethon.syntax.walk import walk


@dataclass
class Imports:
    modules: dict[str, str] = field(default_factory=dict)
    names: dict[str, Key] = field(default_factory=dict)
    statements: list[tuple[ast.stmt, str]] = field(default_factory=list)

    def module_of(self, stmt: ast.stmt) -> str | None:
        return next((module for found, module in self.statements if found is stmt), None)

    def first(self, module: str) -> ast.stmt:
        return next(stmt for stmt, name in self.statements if name == module)


def not_provided(node: ast.AST, key: Key, library: Library, fix: Fix | None = None) -> CompileError:
    module, name = key
    refusal = library.refused.get(f"{module}.{name}")
    if refusal is not None:
        advice = help_only(refusal.advice) if refusal.advice else None
        return error_at(node, Code.UNRESOLVED_IMPORT, refusal.reason, fix or advice)
    names = ", ".join(f"`{n}`" for n in sorted(provided(library, module)))
    return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon's `{module}` has no `{name}`; it provides {names}")


def from_import(stmt: ast.ImportFrom, library: Library, found: Imports, tree: ast.Module) -> list[CompileError]:
    module = str(stmt.module)
    problems: list[CompileError] = []
    for alias in stmt.names:
        key = (module, alias.name)
        if alias.name in provided(library, module):
            found.names[local_name(alias)] = key
            continue
        refusal = library.refused.get(f"{module}.{alias.name}")
        fix = refusal.fix(tree, stmt) if refusal is not None and refusal.fix is not None else None
        problems.append(not_provided(stmt, key, library, fix))
    return problems


def plain_import(stmt: ast.Import, found: Imports) -> list[CompileError]:
    if len(stmt.names) != 1:
        return [error_at(stmt, Code.INVALID_IMPORT, "import each typethon library module in a statement of its own")]
    found.modules[local_name(stmt.names[0])] = stmt.names[0].name
    return []


def collect_imports(tree: ast.Module, problems: list[CompileError], libraries: Libraries) -> Imports:
    found, sources = Imports(), libraries.sources
    for stmt in tree.body:
        if loads_from(stmt, sources):
            found.statements.append((stmt, str(stmt.module)))
            problems += from_import(stmt, sources[str(stmt.module)], found, tree)
        elif isinstance(stmt, ast.Import) and any(a.name in sources for a in stmt.names):
            found.statements.append((stmt, stmt.names[0].name))
            problems += plain_import(stmt, found)
    return found


def bindings(tree: ast.Module) -> dict[str, ast.AST]:
    found: dict[str, ast.AST] = {}
    fields = {
        s.target for c in walk(tree) if isinstance(c, ast.ClassDef) for s in c.body if isinstance(s, ast.AnnAssign)
    }
    for node in walk(tree):
        if is_store(node) and node not in fields:
            found.setdefault(node.id, node)
        elif isinstance(node, ast.arg):
            found.setdefault(node.arg, node)
        elif isinstance(node, ast.FunctionDef | ast.ClassDef):
            found.setdefault(node.name, node)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            found.setdefault(node.name, node)
    return found


def redefined(tree: ast.Module, imports: Imports) -> list[CompileError]:
    bound, whole = bindings(tree), whole_names(tree)
    problems = []
    for alias in [*(name for name in imports.modules if name in whole), *imports.names]:
        if alias in bound:
            message = f"`{alias}` is imported from the typethon library and cannot be defined again"
            problems.append(error_at(bound[alias], Code.NAME_CONFLICT, message, help_only("choose another name")))
    return problems
