import ast
from collections.abc import Callable
from dataclasses import dataclass
from importlib.util import resolve_name
from pathlib import Path

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.middle.function_names import UNKNOWN
from typethon.syntax.astutil import anchor_of
from typethon.syntax.calls import sole_argument
from typethon.syntax.expressions import dotted_name, string_literal
from typethon.syntax.import_forms import imported_path
from typethon.syntax.imports import Imported, drop_imports, imports_in
from typethon.syntax.names import is_store, read_names
from typethon.syntax.new_nodes import called, constants_at, loaded, name_import
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, walk

RESOURCES = "importlib.resources"
FILES = f"{RESOURCES}.files"
MADE = "_resource_Path"
OWN = ("__package__", "__name__")
TRAVERSABLE = "Traversable"
ONLY_FILES = "typethon has `files` of `importlib.resources`, which gives the folder of a package as a `Path`"


@dataclass(frozen=True)
class Folders:
    package: str
    executable: bool
    find: Callable[[str], Path | None]
    folder_class: tuple[str, str]

    def absolute(self, i: Imported) -> str:
        try:
            return resolve_name(i.qualified, self.package)
        except ImportError:
            return i.qualified


def of_resources(i: Imported) -> bool:
    return i.module == RESOURCES if i.whole else i.absolute and f"{i.qualified}.".startswith(f"{RESOURCES}.")


class PackageFiles(Transformer):
    def __init__(self, tree: ast.Module, folders: Folders, errors: Diagnostics) -> None:
        self.folders = folders
        self.errors = errors
        self.imports = {i.path: i for i in imports_in(tree)}
        self.local = {path: i.qualified for path, i in self.imports.items() if of_resources(i)}
        arguments = {n.arg for n in walk(tree) if isinstance(n, ast.arg)}
        self.given = arguments | {n.id for n in walk(tree) if is_store(n)}

    def named(self, e: ast.expr) -> str | None:
        return imported_path(e, self.local)

    def package(self, e: ast.expr) -> str | None:
        path = dotted_name(e)
        if path in OWN:
            return self.folders.package
        found = self.imports.get(path or "")
        return string_literal(e) if found is None else self.folders.absolute(found)

    def refused(self, node: ast.expr, message: str, advice: str) -> ast.expr:
        self.errors.record(error_at(node, Code.UNSUPPORTED_SYNTAX, message, help_only(advice)))
        return loaded(UNKNOWN, node)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if self.named(node.func) != FILES:
            self.generic_visit(node)
            return node
        if not self.folders.executable:
            message = "an extension module does not know the folder its source stood in"
            return self.refused(node, message, "take the folder as a parameter")
        package = None if (given := sole_argument(node)) is None else self.package(given)
        if package is None:
            message = "typethon finds the folder of a package when the program is compiled"
            return self.refused(node, message, "write the name of the package as a text, or `files(__package__)`")
        folder = self.folders.find(package) if package else None
        if folder is None:
            message = f"`{package or '__main__'}` is not a package of this program"
            return self.refused(node, message, "name a folder beside the program, or read `Path(__file__).parent`")
        return called(MADE, constants_at([str(folder.resolve())], node), node)

    def member(self, node: ast.Attribute | ast.Name) -> ast.expr:
        name = "" if isinstance(node, ast.Name) and node.id in self.given else self.named(node) or ""
        if not name.startswith(f"{RESOURCES}."):
            self.generic_visit(node)
            return node
        if name.endswith(f".{TRAVERSABLE}"):
            return loaded(MADE, node)
        return self.refused(node, ONLY_FILES, "write `files(PACKAGE).joinpath(NAME)` and read that `Path`")

    visit_Attribute = visit_Name = member


def write_package_files(tree: ast.Module, folders: Folders, errors: Diagnostics) -> None:
    files = PackageFiles(tree, folders, errors)
    if not files.local:
        return
    files.visit(tree)
    drop_imports(tree, of_resources)
    if MADE not in read_names(tree):
        return
    module, errors.shown[MADE] = folders.folder_class
    made = name_import(module, errors.shown[MADE], anchor_of(tree.body))
    made.names[0].asname = MADE
    tree.body.insert(after_imports(tree.body), made)
