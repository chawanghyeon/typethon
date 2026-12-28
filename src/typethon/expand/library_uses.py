import ast
import builtins

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at
from typethon.expand.library_imports import Imports, bindings, not_provided
from typethon.expand.library_source import provided, read
from typethon.middle.library import (
    HIDDEN_MARK,
    QUALIFIER,
    Forms,
    Key,
    Libraries,
    Library,
    Overloads,
    internal_name,
    sibling_of,
)
from typethon.syntax.calls import visit_arguments
from typethon.syntax.import_forms import member_path, reads_module
from typethon.syntax.names import attributes_in, untaken
from typethon.syntax.new_nodes import loaded
from typethon.syntax.scopes import names_module
from typethon.syntax.walk import Transformer, walk
from typethon.validate.class_shape import members
from typethon.validate.generator_types import yields


def identifiers(tree: ast.Module) -> set[str]:
    found = set(bindings(tree))
    for node in walk(tree):
        if isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.alias):
            found.add(node.asname or node.name)
    return found


def names_definition(library: Library, key: Key) -> bool:
    return key[1] in provided(library, key[0]) or key[1] in library.imported_from


class Names:
    def __init__(self, tree: ast.Module, libraries: Libraries) -> None:
        self.taken = identifiers(tree)
        named = attributes_in(tree) | libraries.distinct_parts
        self.parts = named | libraries.variant_parts(named)
        self.same_as = libraries.same_as
        self.originals = dict(libraries.overloaded)
        self.internal: dict[Key, str] = {}
        self.written: dict[str, str] = {}
        self.forms: dict[str, str] = {}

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
            made = names_module(e) and not hasattr(builtins, e.id)
            return None if made else self.imports.names.get(e.id)
        module = self.imports.modules.get(member_path(e.value)) if isinstance(e, ast.Attribute) else None
        return (module, e.attr) if isinstance(e, ast.Attribute) and module is not None else None

    def makes_generator(self, key: Key) -> bool:
        found = read(self.libraries[key[0]], key[0]).defs.get(key[1])
        return isinstance(found, ast.FunctionDef) and yields(found)

    def refused(self, node: ast.expr, text: str) -> ast.expr:
        self.problems.append(error_at(node, Code.UNSUPPORTED_SYNTAX, text))
        return node

    def internal(self, key: Key, shown: str | None = None) -> str:
        return self.names(key, shown)

    def definition(self, node: ast.expr, key: Key) -> ast.expr:
        self.used.setdefault(key[0], set()).add(key[1])
        return loaded(self.names(key), node)

    def copy_of(self, key: Key, copy: str, shown: str) -> str:
        self.names.originals[copy] = key[1]
        self.used.setdefault(key[0], set()).add(copy)
        made = self.names((key[0], copy))
        self.names.forms[made] = shown
        return made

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

    def is_form(self, owner: Key, attr: str) -> bool:
        return attr.startswith(HIDDEN_MARK) or f"{owner[1]}.{attr}" in self.libraries[owner[0]].offers

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        inner = self.target(node.value)
        if inner is not None and self.is_form(inner, node.attr):
            return self.replacement(node, (inner[0], f"{inner[1]}{QUALIFIER}{node.attr.removeprefix(HIDDEN_MARK)}"))
        key = self.target(node)
        if key is not None and names_definition(self.libraries[key[0]], key):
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
        if not isinstance(node.target, ast.Name):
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
