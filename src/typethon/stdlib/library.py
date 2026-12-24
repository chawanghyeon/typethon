import ast
import platform
import sys
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import LIBRARY_LINE, CompileError, Diagnostics, Fix, error_at, help_only, span_of
from typethon.middle.library import QUALIFIER, Forms, Key, Libraries, Library, Overloads, Template, internal_name
from typethon.middle.natives import renamed
from typethon.middle.version import PYTHON
from typethon.syntax.astutil import (
    LOCATED,
    assigned_name,
    attributes_in,
    is_store,
    loaded,
    loads_from,
    placed,
    read_names,
    untaken,
    visit_arguments,
)
from typethon.syntax.import_forms import local_name, member_path, reads_module, whole_names
from typethon.syntax.scopes import NameMap, hide_locals
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.class_shape import members

SIBLINGS = ("__mapping", "__same")
HOST_VALUES: Mapping[str, int | str] = {"PYTHON": PYTHON, "PYTHON_VERSION": platform.python_version()}


@dataclass(frozen=True)
class Source:
    imports: tuple[ast.stmt, ...]
    defs: dict[str, ast.stmt]
    exports: tuple[str, ...]


@dataclass
class Imports:
    modules: dict[str, str] = field(default_factory=dict)
    names: dict[str, Key] = field(default_factory=dict)
    statements: list[tuple[ast.stmt, str]] = field(default_factory=list)

    def module_of(self, stmt: ast.stmt) -> str | None:
        return next((module for found, module in self.statements if found is stmt), None)

    def first(self, module: str) -> ast.stmt:
        return next(stmt for stmt, name in self.statements if name == module)


def defined_name(stmt: ast.stmt) -> str | None:
    if isinstance(stmt, ast.FunctionDef | ast.ClassDef):
        return stmt.name
    return assigned_name(stmt)


def is_future(stmt: ast.stmt) -> bool:
    return isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__"


def versioned(stmt: ast.stmt, host: Mapping[str, int | str]) -> None:
    name = defined_name(stmt)
    if name is not None and name in host and isinstance(stmt, ast.AnnAssign):
        stmt.value = placed(ast.Constant(host[name]), stmt)


def host_values(library: Library) -> Mapping[str, int | str]:
    return {**HOST_VALUES, **library.host}


def read(library: Library, module: str) -> Source:
    return read_file(library.sources[module], tuple(host_values(library).items()))


@cache
def read_file(path: str, host: tuple[tuple[str, int | str], ...]) -> Source:
    tree = ast.parse(files("typethon").joinpath("libraries", path).read_text())
    for node in walk(tree):
        renamed(node)
    imports: list[ast.stmt] = []
    defs: dict[str, ast.stmt] = {}
    exports: tuple[str, ...] = ()
    for stmt in tree.body:
        name = defined_name(stmt)
        versioned(stmt, dict(host))
        if isinstance(stmt, ast.Import | ast.ImportFrom):
            imports += [] if is_future(stmt) else [stmt]
        elif isinstance(stmt, ast.Assign) and name == "__all__":
            exports = tuple(ast.literal_eval(stmt.value))
        elif name is not None:
            defs[name] = stmt
    return Source(tuple(imports), defs, exports)


def provided(library: Library, module: str) -> tuple[str, ...]:
    exports = [n for n in read(library, module).exports if QUALIFIER not in n]
    named = [n for n in exports if library.since.get(n, (0, 0)) <= sys.version_info]
    return tuple(dict.fromkeys((*named, *library.only_as)))


def qualified(library: Library, module: str) -> tuple[str, ...]:
    return tuple(name for name in read(library, module).exports if QUALIFIER in name)


def sibling_of(name: str) -> tuple[str, str]:
    suffix = next((s for s in SIBLINGS if name.endswith(s)), "")
    return name.removesuffix(suffix), suffix


def not_provided(node: ast.AST, key: Key, library: Library, fix: Fix | None = None) -> CompileError:
    module, name = key
    refusal = library.refused.get(f"{module}.{name}")
    if refusal is not None:
        return error_at(node, Code.UNRESOLVED_IMPORT, refusal.reason, fix)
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
    for node in walk(tree):
        if is_store(node):
            found.setdefault(node.id, node)
        elif isinstance(node, ast.arg):
            found.setdefault(node.arg, node)
        elif isinstance(node, ast.FunctionDef | ast.ClassDef):
            found.setdefault(node.name, node)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            found.setdefault(node.name, node)
    return found


def identifiers(tree: ast.Module) -> set[str]:
    found = set(bindings(tree))
    for node in walk(tree):
        if isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.alias):
            found.add(node.asname or node.name)
    return found


def redefined(tree: ast.Module, imports: Imports) -> list[CompileError]:
    bound, whole = bindings(tree), whole_names(tree)
    problems = []
    for alias in [*(name for name in imports.modules if name in whole), *imports.names]:
        if alias in bound:
            message = f"`{alias}` is imported from the typethon library and cannot be defined again"
            problems.append(error_at(bound[alias], Code.NAME_CONFLICT, message, help_only("choose another name")))
    return problems


class Names:
    def __init__(self, tree: ast.Module, libraries: Libraries) -> None:
        self.taken = identifiers(tree)
        self.parts = attributes_in(tree) | libraries.distinct_parts
        self.same_as = libraries.same_as
        self.originals = dict(libraries.overloaded)
        self.internal: dict[Key, str] = {}
        self.written: dict[str, str] = {}

    def display(self, name: str) -> str:
        base = sibling_of(name)[0]
        return self.originals.get(base, base).replace(QUALIFIER, ".")

    def __call__(self, key: Key, shown: str | None = None) -> str:
        key = self.same_as.get(key, key)
        base, suffix = sibling_of(key[1])
        if key not in self.internal and suffix:
            self.internal[key] = self((key[0], base)) + suffix
            self.written[self.internal[key]] = shown or self.display(key[1])
        if key not in self.internal:
            name = untaken(internal_name(*key), self.taken)
            self.internal[key] = name
            self.written[name] = shown or self.display(key[1])
        return self.internal[key]

    def shown(self) -> dict[str, str]:
        return self.written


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
        self.nested += 1
        self.generic_visit(node)
        self.nested -= 1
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


def expression(node: ast.AST) -> ast.expr:
    assert isinstance(node, ast.expr)
    return node


class Rewriter(Transformer):
    def __init__(
        self, imports: Imports, names: Names, tree: ast.Module, libraries: Libraries, executable: bool
    ) -> None:
        self.executable = executable
        self.imports = imports
        self.names = names
        self.functions = members(tree)
        self.problems: list[CompileError] = []
        self.used: dict[str, set[str]] = {}
        self.required: dict[str, str] = {}
        self.libraries = {
            module: libraries.sources[module] for _, module in imports.statements if module in libraries.sources
        }
        self.forms = {module: (found.forms or Forms)(self, tree) for module, found in self.libraries.items()}

    def target(self, e: ast.expr) -> Key | None:
        if isinstance(e, ast.Name):
            return self.imports.names.get(e.id)
        module = self.imports.modules.get(member_path(e.value)) if isinstance(e, ast.Attribute) else None
        return (module, e.attr) if isinstance(e, ast.Attribute) and module is not None else None

    def refused(self, node: ast.expr, text: str) -> ast.expr:
        self.problems.append(error_at(node, Code.UNSUPPORTED_SYNTAX, text))
        return node

    def internal(self, key: Key, shown: str | None = None) -> str:
        return self.names(key, shown)

    def definition(self, node: ast.expr, key: Key) -> ast.expr:
        self.used.setdefault(key[0], set()).add(key[1])
        return loaded(self.names(key), node)

    def copy_of(self, key: Key, copy: str) -> str:
        self.names.originals[copy] = key[1]
        self.used.setdefault(key[0], set()).add(copy)
        return self.names((key[0], copy))

    def require(self, module: str, wanted_by: str) -> None:
        self.required[module] = wanted_by

    def visit_given(self, call: ast.Call) -> None:
        visit_arguments(self, call)

    def module(self, body: list[ast.stmt]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for stmt in body:
            if self.imports.module_of(stmt) is not None:
                out.append(stmt)
            elif isinstance(stmt, ast.FunctionDef) and stmt.decorator_list:
                out += [self.statement(s) for s in self.decorated(stmt)]
            else:
                out.append(self.statement(stmt))
        return out

    def statement(self, stmt: ast.stmt) -> ast.stmt:
        made = self.visit(stmt)
        assert isinstance(made, ast.stmt)
        return made

    def decorated(self, stmt: ast.FunctionDef) -> list[ast.stmt]:
        for forms in self.forms.values():
            made = forms.function(stmt)
            if made is not None:
                return made
        return [stmt]

    def visit_Name(self, node: ast.Name) -> ast.expr:
        key = self.target(node)
        if node.id in self.imports.modules and reads_module(node, node.id):
            self.problems.append(
                error_at(
                    node, Code.UNRESOLVED_REFERENCE, f"`{node.id}` is a module; name what it holds, `{node.id}.NAME`"
                )
            )
        elif key is not None:
            return self.replacement(node, key)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        inner = self.target(node.value)
        if inner is not None and f"{inner[1]}{QUALIFIER}{node.attr}" in qualified(self.libraries[inner[0]], inner[0]):
            return self.replacement(node, (inner[0], f"{inner[1]}{QUALIFIER}{node.attr}"))
        key = self.target(node)
        if key is not None and key[1] in provided(self.libraries[key[0]], key[0]):
            return self.replacement(node, key)
        if key is not None:
            self.problems.append(not_provided(node, key, self.libraries[key[0]]))
            return node
        self.generic_visit(node)
        return node

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        key = self.target(node.value)
        made = None if key is None else self.forms[key[0]].subscript(node, key[1])
        if made is not None:
            return made
        self.generic_visit(node)
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST:
        value = node.value
        for forms in self.forms.values():
            forms.before_annotation(value)
        node.annotation = expression(self.visit(node.annotation))
        for forms in self.forms.values():
            forms.after_annotation()
        node.value = None if value is None else expression(self.visit(value))
        node.target = self.visit(node.target)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        key = self.target(node.func)
        made = self.formed(node, key)
        if made is not None:
            return made
        overloads = None if key is None else self.libraries[key[0]].overloads.get(key[1])
        if key is not None and overloads is not None:
            return self.overloaded(node, key, overloads)
        self.generic_visit(node)
        return node

    def formed(self, node: ast.Call, key: Key | None) -> ast.expr | None:
        if key is not None:
            return self.forms[key[0]].call(node, key[1])
        if not isinstance(node.func, ast.Attribute):
            return None
        for forms in self.forms.values():
            made = forms.method(node, node.func)
            if made is not None:
                return made
        return None

    def replacement(self, node: ast.expr, key: Key) -> ast.expr:
        module, name = key
        only = self.libraries[module].only_as.get(name)
        if only is not None:
            return self.refused(node, f"`{name}` works only {only}")
        return self.definition(node, key)

    def overloaded(self, node: ast.Call, key: Key, overloads: Overloads) -> ast.expr:
        try:
            chosen = next((name for name, wanted in overloads if wanted(node)), key[1])
        except CompileError as e:
            self.problems.append(e)
            return node
        node.args = [a for a in map(self.visit, node.args) if isinstance(a, ast.expr)]
        node.keywords = [k for k in map(self.visit, node.keywords) if isinstance(k, ast.keyword)]
        node.func = self.replacement(node.func, (key[0], chosen))
        return node


def include_library(tree: ast.Module, errors: Diagnostics, libraries: Libraries, executable: bool = True) -> None:
    problems: list[CompileError] = []
    imports = collect_imports(tree, problems, libraries)
    if not imports.statements:
        return
    problems += redefined(tree, imports)
    names = Names(tree, libraries)
    rewriter = Rewriter(imports, names, tree, libraries, executable)
    for forms in rewriter.forms.values():
        forms.start(tree)
    body = rewriter.module(tree.body)
    problems += rewriter.problems
    for problem in problems:
        errors.record(problem)
    if problems:
        errors.drop_failed()
    kept = set(errors.survivors(body))
    left = [s for s in body if s in kept or imports.module_of(s) is not None]
    tree.body = splice(left, rewriter, libraries.sources)
    for module, wanted_by in rewriter.required.items():
        if not any(isinstance(s, ast.Import) and s.names[0].name == module for s in tree.body):
            tree.body.insert(0, placed(ast.Import([ast.alias(module)]), imports.first(wanted_by)))
    errors.shown.update(names.shown())
    errors.homes.update({names.display(name): module for module, name in names.internal})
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
        elif isinstance(stmt, ast.ClassDef):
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
    for name, stmt in source.defs.items():
        if name in keep:
            out.append(own_copy(stmt, renames))
        if template is not None and name == template.name:
            out += template.write(stmt, copies, renames)
    for stmt in out:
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
