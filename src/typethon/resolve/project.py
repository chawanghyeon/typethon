import ast
import builtins
import os
import re
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    CompileError,
    Diagnostics,
    SourceFile,
    already_named,
    error_at,
    help_only,
    import_fix,
    reworded,
)
from typethon.diagnostics.load_order import SCRIPT
from typethon.middle.bundle import Bundle, ModuleFile, folders_above, reached, unlisted_help
from typethon.middle.library import Libraries
from typethon.middle.program import Unfolded
from typethon.resolve.decided import CHECKING, Place, decide, is_given, is_type_checking
from typethon.resolve.entry import MAIN, runs_more, with_entry
from typethon.resolve.file_names import entry_name, write_file_names
from typethon.resolve.loads import HOMES, Files, Loads, always_loads, file_top, parse, read
from typethon.resolve.nested_definitions import raise_classes
from typethon.resolve.nested_imports import Raising, raise_imports
from typethon.resolve.package_files import Folders, write_package_files
from typethon.resolve.package_reads import Location, PackageReads, key_of, package_of
from typethon.resolve.package_versions import Facts, write_versions
from typethon.resolve.packages import load_packages
from typethon.resolve.project_rename import (
    FORMS,
    Binding,
    Names,
    Renamer,
    Unit,
    names_loading,
    names_of_file,
    own_name,
    replaced_names,
    unused,
)
from typethon.resolve.quiet_files import QuietFile, Reach
from typethon.resolve.rebound import FUNCTIONS, keep_as_imported, keep_import, keep_stated, rebound_names
from typethon.resolve.repeated_imports import keep_last_imports
from typethon.shipped import shipped_with
from typethon.syntax.astutil import placed, rank_statements
from typethon.syntax.declarations import definition_names
from typethon.syntax.import_forms import module_reads
from typethon.syntax.imports import Imported, imported_by, imports_in, is_emptied
from typethon.syntax.names import plain_names
from typethon.syntax.scopes import bound_in, bound_names, names_inside
from typethon.syntax.statements import assigned_name, assigned_names
from typethon.syntax.walk import walk
from typethon.validate.annotation_names import (
    annotations,
    check_context_imports,
    check_imported_names,
    validate_annotation_order,
)
from typethon.validate.class_shape import constant, members
from typethon.validate.entry_guard import is_main_guard, validate_guards
from typethon.validate.exports import declares_exports, export_names, undefined_exports
from typethon.validate.generator_types import validate_generator
from typethon.validate.imports import CORE_MODULES, provided_modules

WORDS = re.compile(r"\w+")
C_LITERAL = re.compile(r"'(?:\\.|[^'\\])'|\"(?:\\.|[^\"\\])*\"")
ESCAPED_WORD = re.compile(r"\\(?:[0-7]{3}|.)|\w+")
KNOWN = sys.stdlib_module_names | {"typethon"}
BUILTINS = set(dir(builtins))
ENTRY = "the entry file"

FOR_TYPES = "`if TYPE_CHECKING:` holds imports, classes, type aliases and type variables only"


@dataclass(frozen=True)
class Origin:
    path: Path
    root: Path
    name: str = SCRIPT
    label: str | None = None
    prefix: Path | None = None
    packed: bool = False
    listed: tuple[str, ...] = ()


def script(path: Path) -> Origin:
    folder = path.resolve().parent
    packages: list[str] = []
    top = folder
    while (top / "__init__.py").is_file():
        packages.insert(0, top.name)
        top = top.parent
    if not packages:
        return Origin(path, folder, prefix=path.parent)
    return Origin(path, top, ".".join([*packages, path.stem]), prefix=Path(os.path.relpath(top)))


def module_origin(origin: Origin | None, name: str) -> Origin | None:
    if origin is None or origin.name != SCRIPT:
        return origin
    return replace(origin, name=name)


@dataclass
class Joined:
    tree: ast.Module
    renames: dict[str, str] = field(default_factory=dict)
    unlisted: list[CompileError] = field(default_factory=list)
    bundle: Bundle = field(default_factory=Bundle)
    unfolded: Unfolded = field(default_factory=dict)


def tagged(tree: ast.Module, file: int) -> None:
    for node in walk(tree):
        if node._attributes:
            vars(node)["file"] = file


def public(name: str) -> bool:
    return not name.startswith("_")


def attached(unit: Unit, name: str, existing: Binding) -> bool:
    return existing.name is None and existing.module == f"{unit.key}.{name}"


def handed_on(held: Imported, i: Imported) -> ast.Import | ast.ImportFrom:
    whole = held.whole and not held.aliased
    same = whole and i.path == held.local
    name = held.local if whole and not same else held.name
    alias = placed(ast.alias(name, None if same or name == i.path else i.path), i.statement)
    made = ast.Import([alias]) if held.whole else ast.ImportFrom(held.module, [alias], 0)
    return placed(made, i.statement)


def future_import() -> ast.stmt:
    alias = ast.alias("annotations")
    return ast.ImportFrom("__future__", [alias], 0, lineno=0, col_offset=0, end_lineno=0, end_col_offset=0)


def restored_c(code: str, renames: dict[str, str]) -> str:
    if not renames:
        return code

    def words(literal: re.Match[str]) -> str:
        return reworded(ESCAPED_WORD, literal.group(), renames)

    return C_LITERAL.sub(words, code)


@dataclass(frozen=True)
class Reading:
    errors: Diagnostics
    is_app: Callable[[ast.Module], bool]
    executable: bool = True
    libraries: Libraries = field(default_factory=Libraries)
    follows: bool = True


class Unfollowed(Exception):
    pass


class Loader:
    def __init__(self, origin: Origin, reading: Reading) -> None:
        self.origin = origin
        self.errors = reading.errors
        self.executable, self.is_app = reading.executable, reading.is_app
        self.libraries = reading.libraries
        self.follows = reading.follows
        self.serves = False
        self.enters = False
        self.units: dict[str, Unit] = {}
        self.quiet_files: dict[str, QuietFile] = {}
        self.order: list[Unit] = []
        self.found: dict[str, Location | None] = {}
        self.listings: dict[Path, set[str]] = {}
        self.given = {*sys.stdlib_module_names, *provided_modules(reading.libraries)}
        self.words: set[str] = set()
        self.emitted: list[tuple[Unit, ast.stmt]] = []
        self.hoisted: list[ast.stmt] = []
        self.hoisted_keys: set[str] = set()
        self.apart: list[tuple[Unit, Imported]] = []
        self.moved: dict[str, str] = {}
        self.locals: dict[str, tuple[str, ...]] = {}
        self.holders: dict[str, list[tuple[Unit, ast.Import | ast.ImportFrom, Imported]]] = {}
        self.misplaced: list[tuple[int, CompileError]] = []
        self.typing_imports: list[tuple[Unit, ast.Import | ast.ImportFrom]] = []
        self.late_imports: list[tuple[Unit, ast.Import | ast.ImportFrom]] = []
        self.refused: list[tuple[Unit, ast.Import | ast.ImportFrom]] = []
        self.visible: set[tuple[str, str | None]] = set()
        self.guard: tuple[Unit, ast.stmt] | None = None
        self.joining = len(origin.listed) > 1
        self.left = set[str]()
        files = Files(self.locate, self.finds, self.label_of)
        self.loads = Loads(files, reading.libraries, self.run_above, self.joining, self.executable)
        self.calling = False

    def listing(self, folder: Path) -> set[str]:
        if folder not in self.listings:
            self.listings[folder] = {p.name for p in folder.iterdir()} if folder.is_dir() else set()
        return self.listings[folder]

    def child(self, folder: Path, name: str) -> Location | None:
        listing, here = self.listing(folder), folder / name
        if name in listing and "__init__.py" in self.listing(here):
            return Location(here / "__init__.py", here)
        if f"{name}.py" in listing:
            return Location(folder / f"{name}.py", None)
        if name in listing and here.is_dir() and name not in KNOWN | self.libraries.packages:
            return Location(None, here)
        return None

    def search(self, key: str) -> Location | None:
        top = key.partition(".")[0]
        if self.child(self.origin.root, top) is not None or top in self.given:
            return self.below(self.origin.root, key)
        home = shipped_with(top)
        found = None if home is None else self.below(home.root, key)
        return found if home is not None and found is not None and found.path in {None, *home.files} else None

    def below(self, root: Path, key: str) -> Location | None:
        folder: Path | None = root
        found: Location | None = None
        for part in key.split("."):
            found = None if folder is None else self.child(folder, part)
            if found is None:
                return None
            folder = found.folder
        return found

    def locate(self, key: str) -> Location | None:
        if key not in self.found:
            self.found[key] = self.search(key)
        return self.found[key]

    def folder(self, key: str) -> Path | None:
        location = self.locate(key)
        return None if location is None else location.folder

    def is_shipped(self, key: str) -> bool:
        top = key.partition(".")[0]
        return self.child(self.origin.root, top) is None and top not in self.given and shipped_with(top) is not None

    def is_project(self, key: str | None) -> bool:
        return key is not None and self.locate(key.partition(".")[0]) is not None

    def finds(self, package: str, i: Imported) -> bool:
        key = key_of(package, i)
        found = self.locate(key)
        if found is None or i.module or found.path is None:
            return found is not None
        return self.locate(f"{key}.{i.name}") is not None or i.name in WORDS.findall(read(found.path))

    def place(self, package: str) -> Place:
        refusing = partial(self.loads.refusing, package)
        return Place(
            self.libraries, self.errors, partial(self.finds, package), refusing, self.origin.packed, self.executable
        )

    def raising(self, package: str, reader: str) -> Raising:
        modules = provided_modules(self.libraries)
        given, quiet = partial(is_given, modules=modules), partial(self.loads.quiet, package, reader)
        of_function, changes = partial(self.loads.is_function, package), partial(self.changes, package)
        return Raising(given, partial(self.finds, package), quiet, of_function, changes)

    def changes(self, package: str, i: Imported) -> bool:
        tree = None if i.whole else self.loads.files.tree(key_of(package, i))
        return tree is not None and i.name in rebound_names(tree)

    def leave_packages(self, tree: ast.Module, package: str) -> None:
        if self.executable:
            return
        given = self.origin.listed or (self.origin.name,)
        above = {folder for name in given for folder in folders_above(name)} - set(given)
        reads = PackageReads(self.locate, lambda path: parse(read(path)), above)
        reads.scan(tree, package)
        self.left = reads.left

    def run_above(self, reader: str) -> set[str]:
        return set() if self.executable else set(folders_above(reader or self.origin.name))

    def reaches_project(self, node: ast.stmt) -> bool:
        if isinstance(node, ast.Import):
            return any(self.is_project(a.name) for a in node.names)
        if isinstance(node, ast.ImportFrom):
            return node.level > 0 or self.is_project(node.module)
        return isinstance(node, ast.If) and is_type_checking(node.test)

    def joins(self, tree: ast.Module) -> bool:
        return any(self.reaches_project(node) for node in tree.body)

    def seed(self, tree: ast.Module, text: str) -> Unit:
        origin = self.origin
        folder = origin.path.stem == "__init__" and origin.name != SCRIPT
        key = origin.name.removesuffix(".__init__") if folder else origin.name
        package = key if folder else key.rpartition(".")[0]
        root = Unit(key, package, text, origin.label or str(origin.path), -1, root=True, tree=tree)
        self.register(root)
        return root

    def table(self) -> list[SourceFile]:
        return [SourceFile(u.label, u.text) for u in [*self.order[:0:-1], self.order[0]]]

    def register(self, unit: Unit) -> None:
        self.units[unit.key] = unit
        self.order.append(unit)
        self.words.update(WORDS.findall(f"{unit.text} {unit.key}"))
        self.errors.files = self.table()

    def label_of(self, location: Location) -> str:
        shown = self.origin.prefix if self.origin.prefix is not None else self.origin.root
        path = location.path if location.path is not None else location.folder
        assert path is not None
        if path.is_relative_to(self.origin.root):
            return str(shown / path.relative_to(self.origin.root))
        return os.path.relpath(path) if path.is_relative_to(Path.cwd()) else str(path)

    def discover(self, key: str, location: Location, node: ast.AST) -> Unit:
        if location.path is not None and location.path.resolve() == self.origin.path.resolve():
            raise error_at(
                node,
                Code.INVALID_IMPORT,
                f"`{key}` is {ENTRY} itself: CPython runs it as `{SCRIPT}` and would load it again under this name",
                help_only("move what both files need into a third file"),
            )
        unit = Unit(key, package_of(key, location), "", self.label_of(location), -(len(self.order) + 1))
        unit.installed = self.is_shipped(key)
        if key in self.left:
            self.register(unit)
            return unit
        try:
            unit.text = read(location.path) if location.path is not None else ""
        except (OSError, UnicodeDecodeError) as e:
            self.register(unit)
            unit.broken = True
            raise error_at(node, Code.INVALID_IMPORT, f"`{key}` cannot be read: {e}") from None
        self.register(unit)
        self.parsed(unit)
        place = self.place(unit.package)
        decide(unit.tree, place)
        kept = keep_last_imports(unit.tree, place, unit.package, self.loads.files)
        load_packages(unit.tree, place)
        raised = raise_imports(unit.tree, self.raising(unit.package, unit.key))
        raised.renames |= kept.renames | raise_classes(unit.tree, self.executable)
        unit.late, unit.raised = raised.late, raised.names
        self.refused += [(unit, node) for node in raised.refused] if self.follows else []
        self.moved.update(raised.renames)
        write_package_files(
            unit.tree, Folders(unit.package, self.executable, self.folder, self.libraries.folder_class), self.errors
        )
        written = str(location.path.resolve()) if self.executable and location.path is not None else None
        write_file_names(unit.tree, written, key if self.executable else None, self.errors)
        write_versions(unit.tree, Facts(self.libraries.versioned, unit.package, self.executable), self.errors)
        return unit

    def parsed(self, unit: Unit) -> None:
        try:
            unit.tree = parse(unit.text)
        except CompileError as e:
            unit.broken = True
            raise CompileError(*(replace(d, span=replace(d.span, file=unit.file)) for d in e.diagnostics)) from None
        self.track(unit)

    def track(self, unit: Unit) -> None:
        unit.rebound = rebound_names(unit.tree)
        tagged(unit.tree, unit.file)
        path = os.path.abspath(self.origin.path if unit.root else unit.label)
        self.errors.tops[unit.file] = file_top(unit.tree, unit.text, path, unit.key)

    def unit_of(self, key: str, node: ast.AST) -> Unit:
        unit = self.units.get(key)
        if unit is not None:
            return unit
        location = self.locate(key)
        if location is None and self.is_shipped(key):
            message = f"`{key}` is not a typethon module of the installed package `{key.partition('.')[0]}`"
            raise error_at(node, Code.UNRESOLVED_IMPORT, message)
        if location is None:
            raise error_at(
                node,
                Code.UNRESOLVED_IMPORT,
                f"`{key}` is not a module of this project: there is no `{key.replace('.', '/')}.py`"
                f" or `{key.replace('.', '/')}/__init__.py` under `{self.origin.root.name}`",
            )
        return self.discover(key, location, node)

    def imported_module(self, unit: Unit, key: str, node: ast.AST, typing: bool) -> Unit:
        above = [folder for folder in folders_above(key) if not f"{unit.key}.".startswith(f"{folder}.")]
        known = {name for _, name in unit.imports}
        if not typing:
            added = [name for name in (*above, key) if name not in known]
            unit.imports += [(len(self.emitted), name) for name in added]
            unit.late_keys.update(added if self.calling else ())
        return self.import_module(key, node, listing=unit.root and self.joining)

    def import_module(self, key: str, node: ast.AST, listing: bool) -> Unit:
        parts = key.split(".")
        for k in range(1, len(parts)):
            self.load(self.unit_of(".".join(parts[:k]), node), listing)
        unit = self.unit_of(key, node)
        self.load(unit, listing)
        return unit

    def absolute(self, unit: Unit, node: ast.ImportFrom) -> str:
        if node.level == 0:
            return node.module or ""
        parts = unit.package.split(".") if unit.package else []
        if not parts:
            raise error_at(
                node, Code.INVALID_IMPORT, "attempted relative import with no known parent package, as CPython says"
            )
        if node.level > len(parts):
            raise error_at(node, Code.INVALID_IMPORT, "attempted relative import beyond the top-level package")
        base = parts[: len(parts) - node.level + 1]
        return ".".join([*base, *([node.module] if node.module else [])])

    def load(self, unit: Unit, listing: bool) -> None:
        if unit.state != "new":
            return
        unit.state = "loading"
        for node in unit.tree.body:
            with self.errors.within(file=unit.file):
                getattr(self, f"stmt_{type(node).__name__}", self.stmt_Other)(unit, node)
        self.late_imports += [(unit, node) for node in unit.late]
        unit.state = "done"
        parent_key, _, leaf = unit.key.rpartition(".")
        parent = self.units.get(parent_key)
        if parent is not None and not (listing and leaf in parent.namespace):
            parent.namespace[leaf] = Binding(unit.key)

    def emit(self, unit: Unit, node: ast.stmt) -> None:
        self.emitted.append((unit, node))

    def pass_names(self, unit: Unit, node: ast.stmt) -> None:
        for name in sorted(names_loading([node]) - unit.namespace.keys() - unit.outside):
            self.define(unit, name, node, False)
            unit.passing.add(name)

    def stmt_Other(self, unit: Unit, node: ast.stmt) -> None:
        self.pass_names(unit, node)
        self.emit(unit, node)

    def clashes(self, unit: Unit, name: str, bound: Binding) -> bool:
        existing = unit.namespace.get(name)
        return existing is not None and existing.target() != bound.target() and not attached(unit, name, existing)

    def bind(self, unit: Unit, local: str, bound: Binding, node: ast.stmt, typing: bool) -> None:
        existing = unit.namespace.get(local)
        if existing is not None and self.clashes(unit, local, bound):
            raise already_named(node, local, "imported" if existing.module != unit.key else "definition")
        if unit.state == "loading":
            unit.raised.discard(local)
        runtime = existing is not None and not existing.typing_only
        unit.namespace[local] = replace(bound, typing_only=typing and not runtime)

    def define(self, unit: Unit, name: str, node: ast.stmt, visible: bool) -> None:
        own = Binding(unit.key, name)
        if self.clashes(unit, name, own):
            raise already_named(node, name, "definition")
        unit.namespace[name] = own
        unit.passing.discard(name)
        if name not in unit.defs:
            unit.defs.append(name)
            unit.nodes[name] = node
        if visible:
            self.visible.add(own.target())

    def stmt_FunctionDef(self, unit: Unit, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> None:
        self.define(unit, node.name, node, True)
        self.emit(unit, node)

    stmt_AsyncFunctionDef = stmt_FunctionDef
    stmt_ClassDef = stmt_FunctionDef

    def stmt_Assign(self, unit: Unit, node: ast.Assign | ast.AnnAssign) -> None:
        if declares_exports(node):
            self.record_exports(unit, node)
            return
        for name in assigned_names(node):
            self.define(unit, name, node, assigned_name(node) is not None)
        self.emit(unit, node)

    stmt_AnnAssign = stmt_Assign

    def record_exports(self, unit: Unit, node: ast.Assign | ast.AnnAssign) -> None:
        found = constant(node)
        assert found is not None
        listed = found[1].value
        unit.exports = export_names(node, listed, unit.exports)
        if unit.root or (self.joining and unit.key in self.origin.listed):
            self.emit(unit, node)

    def stmt_If(self, unit: Unit, node: ast.If) -> None:
        if is_main_guard(node):
            if unit.root:
                self.pass_names(unit, node)
                self.guard = (unit, node)
        elif is_type_checking(node.test):
            self.type_checking(unit, node)
        else:
            self.stmt_Other(unit, node)

    def type_checking(self, unit: Unit, node: ast.If) -> None:
        if (CHECKING if isinstance(node.test, ast.Name) else "typing") not in unit.imported:
            fix = import_fix("typing", "TYPE_CHECKING")
            raise error_at(node.test, Code.MISSING_IMPORT, "`TYPE_CHECKING` is used without an import", fix)
        for item in node.body:
            if isinstance(item, ast.Import | ast.ImportFrom):
                self.typing_imports.append((unit, item))
            else:
                self.typing_definition(unit, item)

    def typing_definition(self, unit: Unit, item: ast.stmt) -> None:
        name = item.name if isinstance(item, ast.ClassDef) else assigned_name(item)
        if name is None:
            self.misplaced.append((unit.file, error_at(item, Code.UNSUPPORTED_SYNTAX, FOR_TYPES)))
            return
        self.define(unit, name, item, isinstance(item, ast.ClassDef))
        unit.namespace[name] = Binding(unit.key, name, typing_only=True)
        unit.for_types.add(item)
        self.emit(unit, item)

    def stmt_Import(self, unit: Unit, node: ast.Import, typing: bool = False) -> None:
        outside = [a for a in node.names if not self.is_project(a.name)]
        if outside:
            self.hoist(unit, node if len(outside) == len(node.names) else placed(ast.Import(outside), node))
        for i in imported_by(node):
            if self.is_project(i.module):
                module = self.imported_module(unit, i.module, node, typing)
                bound = self.member(module) if i.aliased else Binding(i.local)
                self.bind(unit, i.local, bound, node, typing)

    def member(self, module: Unit) -> Binding:
        parent, _, leaf = module.key.rpartition(".")
        held = self.units[parent].namespace.get(leaf) if parent in self.units else None
        return Binding(module.key) if held is None or held.typing_only else held

    def hoist(self, unit: Unit, node: ast.Import | ast.ImportFrom) -> None:
        unit.imported.update(a.name for a in node.names)
        unit.imported.update(i.local for i in imported_by(node) if i.whole and not i.aliased)
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            return
        for i in imported_by(node):
            local, target = i.local, (i.bound,) if i.whole else (HOMES.get(i.module, i.module), i.name)
            unit.outside.add(local)
            if unit.state == "loading" and local not in unit.raised:
                unit.passed[local] = i
            if self.locals.setdefault(local, target) == target:
                self.holders.setdefault(local, []).append((unit, node, i))
            elif i.whole and i.path != local:
                self.give_way(unit, node, i)
                self.locals[local] = target
            else:
                self.set_apart(unit, node, i)
        if not node.names:
            return
        key = ast.dump(node)
        if key not in self.hoisted_keys:
            self.hoisted_keys.add(key)
            self.hoisted.append(node)

    def give_way(self, unit: Unit, node: ast.Import | ast.ImportFrom, i: Imported) -> None:
        holders = self.holders.pop(i.local)
        self.holders[i.local] = [(unit, node, i)]
        if any(holder is unit for holder, _, _ in holders):
            message = f"`{i.local}` is imported twice in this file, and `{i.module}` is not the first one"
            advice = help_only(f"import what this file uses, `from {i.module} import NAME`")
            raise error_at(node, Code.NAME_CONFLICT, message, advice)
        for held in holders:
            self.set_apart(*held)
        self.hoisted = [s for s in self.hoisted if not is_emptied(s)]

    def set_apart(self, unit: Unit, node: ast.Import | ast.ImportFrom, i: Imported) -> None:
        node.names.remove(i.alias)
        alone = ast.Import([i.alias]) if i.whole else ast.ImportFrom(i.module, [i.alias], 0)
        self.apart.append((unit, i))
        self.hoisted.append(placed(alone, node))

    def stmt_ImportFrom(self, unit: Unit, node: ast.ImportFrom, typing: bool = False) -> None:
        if node.level == 0 and not self.is_project(node.module):
            self.hoist_from(unit, node)
            return
        module = self.imported_module(unit, self.absolute(unit, node), node, typing)
        for i in imported_by(node):
            if i.name == "*":
                self.star(unit, module, node, typing)
            else:
                self.take(unit, module, i, typing)

    def hoist_from(self, unit: Unit, node: ast.ImportFrom) -> None:
        kept = [a for a in node.names if not (node.module == "typing" and a.name == "TYPE_CHECKING")]
        if len(kept) != len(node.names):
            unit.imported.add("TYPE_CHECKING")
        if kept:
            self.hoist(
                unit, node if len(kept) == len(node.names) else placed(ast.ImportFrom(node.module, kept, 0), node)
            )

    def take(self, unit: Unit, module: Unit, i: Imported, typing: bool) -> None:
        inside = i.name in module.raised and not typing
        bound = None if inside else module.namespace.get(i.name)
        if bound is None or bound.target() == (f"{module.key}.{i.name}", None):
            bound = self.submodule(unit, module, i, typing)
        if bound is None and i.name in module.passed:
            self.hoist(unit, handed_on(module.passed[i.name], i))
            return
        if bound is None and module.broken:
            return
        if bound is None or (bound.typing_only and not typing):
            raise self.missing(module, i.name, i.statement)
        if not (typing or i.statement in unit.late):
            unit.taken.append((i.statement, bound))
        self.bind(unit, i.path, bound, i.statement, typing)

    def submodule(self, unit: Unit, module: Unit, i: Imported, typing: bool) -> Binding | None:
        key = f"{module.key}.{i.name}"
        if self.locate(key) is None:
            return None
        return Binding(self.imported_module(unit, key, i.statement, typing).key)

    def missing(self, module: Unit, name: str, node: ast.AST) -> CompileError:
        if module.state == "loading":
            return error_at(
                node,
                Code.INVALID_IMPORT,
                f"cannot import name `{name}` from `{module.key}`, which is only partly loaded at this line:"
                f" the import cycle reaches it before `{name}` is defined, so CPython raises ImportError",
            )
        return error_at(node, Code.UNRESOLVED_IMPORT, f"`{module.key}` has no name `{name}` to import")

    def brings(self, unit: Unit, module: Unit, name: str) -> bool:
        if name not in module.passing:
            return True
        wanted = name in WORDS.findall(unit.text) or not self.clashes(unit, name, module.namespace[name])
        return wanted and name not in names_loading(unit.tree.body)

    def star(self, unit: Unit, module: Unit, node: ast.ImportFrom, typing: bool) -> None:
        shown = [n for n in module.namespace if public(n) and self.brings(unit, module, n)]
        given = [*shown, *(n for n in module.passed if public(n) and n not in module.namespace)]
        used = set(WORDS.findall(unit.text)) - names_of_file(unit.tree)
        for name in given if module.exports is None else module.exports:
            held = None if name in module.namespace else module.passed.get(name)
            if held is not None and not typing:
                unit.passed.setdefault(name, held)
            if held is None or name in used:
                self.take(unit, module, Imported(node, ast.alias(name)), typing)
        unit.passing |= module.passing.intersection(given if module.exports is None else ())

    def finish_imports(self) -> None:
        self.calling = True
        while self.late_imports or self.typing_imports:
            typing = not self.late_imports
            unit, node = (self.typing_imports if typing else self.late_imports).pop(0)
            with self.errors.within(file=unit.file):
                if isinstance(node, ast.Import):
                    self.stmt_Import(unit, node, typing)
                else:
                    self.stmt_ImportFrom(unit, node, typing)

    def module_uses(self, unit: Unit) -> None:
        stored = set().union(*bound_in(unit.tree))
        inside = {i.local for n in walk(unit.tree) for i in imported_by(n)}
        for module in sorted({*CORE_MODULES, *self.errors.modules}):
            use = next(iter(module_reads(unit.tree, module)), None)
            given = module in unit.imported or module in unit.outside or module in unit.namespace or module in inside
            if use is not None and not given and module not in stored:
                message = f"`{module}.{use.attr}` is used without `import {module}`"
                raise error_at(use, Code.MISSING_IMPORT, message, import_fix(module))

    def generators(self, unit: Unit) -> None:
        for node in walk(unit.tree):
            if isinstance(node, ast.FunctionDef):
                validate_generator(unit.tree, node, unit.imported)

    def checks(self, unit: Unit) -> list[Callable[[], object]]:
        tops = list(members(unit.tree).values())
        taken = unit.taken if unit.taken and unit.key in self.running() else []
        ran = [node for node in unit.tree.body if unit.root or not is_main_guard(node)]
        found: list[Callable[[], object]] = [
            lambda: check_imported_names(annotations(unit.tree), unit.imported, self.errors.homes),
            lambda: check_context_imports(tops, unit.imported),
            lambda: self.module_uses(unit),
            lambda: self.generators(unit),
            lambda: self.runs_once(unit),
            *(partial(keep_import, unit, node, bound, self.units) for node, bound in taken),
            *(partial(keep_as_imported, unit, node, self.units) for node in ran),
            *(partial(keep_stated, unit, node, self.units) for node in walk(unit.tree) if isinstance(node, FUNCTIONS)),
        ]
        if unit.root:
            required = self.executable and not self.serves
            found.append(lambda: validate_guards(unit.tree, required, self.errors))
        if "annotations" not in unit.imported:
            found.append(lambda: validate_annotation_order(unit.text, self.errors, unit.file))
        return found

    def running(self) -> set[str]:
        begun = self.origin.listed if self.joining else [unit.key for unit in self.order if unit.root]
        return set(reached(list(begun), self.edges))

    def quiet_file(self, unit: Unit) -> QuietFile:
        if unit.key not in self.quiet_files:
            ours, gives = partial(self.is_ours, unit), partial(self.gives_quietly, unit)
            reach = Reach(False, lambda _: True, ours, gives, lambda _: False)
            self.quiet_files[unit.key] = QuietFile(unit.tree, self.libraries, reach)
        return self.quiet_files[unit.key]

    def is_ours(self, unit: Unit, i: Imported) -> bool:
        return i.local in unit.namespace

    def gives_quietly(self, unit: Unit, i: Imported, called: bool) -> bool:
        key, name = unit.namespace[i.local].target()
        if name is None:
            return not called
        file = self.quiet_file(self.units[key])
        return file.runs_quietly(name) if name in file.own else not called

    def runs_once(self, unit: Unit) -> None:
        if not self.origin.listed or unit.root or unit.key in self.origin.listed or unit.key not in self.running():
            return
        file = self.quiet_file(unit)
        shown = next((s for s in unit.tree.body if not (is_main_guard(s) or file.is_quiet(s))), None)
        if shown is not None:
            message = "this line would run twice: once as Python loads this file, and once in the compiled module"
            raise error_at(shown, Code.INVALID_IMPORT, message, help_only(unlisted_help(unit.label, unit.installed)))

    def check_units(self) -> None:
        for unit in self.order:
            for check in self.checks(unit):
                with self.errors.within(file=unit.file):
                    check()

    def fresh(self, unit: Unit, name: str, taken: set[str]) -> str:
        return own_name(name, taken) if unit.root else unused(f"{name}__in_{unit.key.rpartition('.')[2]}", taken)

    def replaced(self, unit: Unit) -> list[str]:
        return [*replaced_names(unit.tree), *([MAIN] if self.enters else [])]

    def written(self) -> set[str]:
        return set(filter(self.libraries.writes, self.words))

    def part_builtins(self) -> None:
        found = BUILTINS & self.holders.keys()
        read = {unit.key: set(plain_names(walk(unit.tree))) for unit in self.order} if found else {}
        for name in sorted(found):
            if any(name in read[unit.key] and name not in unit.outside for unit in self.order):
                del self.locals[name]
                for held in self.holders.pop(name):
                    self.set_apart(*held)
        self.hoisted = [s for s in self.hoisted if not is_emptied(s)]

    def internal_names(self) -> dict[tuple[str, str], str]:
        self.part_builtins()
        taken, written = set(self.words), self.written()
        for unit, i in self.apart:
            made = unit.renamed_imports.setdefault(i.local, "") or self.fresh(unit, i.local, taken)
            unit.renamed_imports[i.local] = i.alias.asname = made
        for unit in self.order:
            for name in sorted(written & set(WORDS.findall(unit.text)) - unit.outside - set(unit.defs)):
                unit.renamed_imports.setdefault(name, own_name(name, taken))
        shared = BUILTINS | FORMS | written | set(self.locals) | ({MAIN} if self.enters else set())
        counts = Counter(name for unit in self.order for name in unit.defs)
        names: dict[tuple[str, str], str] = {}
        inside = {unit.key: names_inside(unit.tree) for unit in self.order}
        for unit in self.order:
            hidden = set[str]().union(*(found for key, found in inside.items() if key != unit.key))
            replaced = self.replaced(unit) if unit.root else []
            for name in unit.defs:
                alone = counts[name] == 1 and name not in shared and name not in hidden
                free = name not in replaced and (name not in self.locals or name in unit.outside)
                kept = free if unit.root else alone
                names[(unit.key, name)] = name if kept else self.fresh(unit, name, taken)
        return names

    def offered(self, unit: Unit) -> list[tuple[str, tuple[str, str]]]:
        if unit.exports is not None:
            held = [(name, unit.namespace[name]) for name in unit.exports if name in unit.namespace]
            return [(name, b.definition()) for name, b in held if b.name is not None and not b.typing_only]
        return [
            (local, b.definition())
            for local, b in unit.namespace.items()
            if public(local) and b.name == local and b.target() in self.visible and not b.typing_only
            if not self.units[b.module].installed
        ]

    def exports_statement(self, unit: Unit, internal: dict[tuple[str, str], str]) -> list[ast.stmt]:
        if self.executable or unit.exports is not None:
            return []
        names = [internal[made] for _, made in self.offered(unit)]
        if not (names or self.joining):
            return []
        value = ast.List([ast.Constant(n) for n in names], ast.Load())
        target = ast.Name("__all__", ast.Store())
        made = ast.Assign([target], value, lineno=0, col_offset=0, end_lineno=0, end_col_offset=0)
        vars(made).update({"file": unit.file} if self.joining else {})
        return [ast.fix_missing_locations(made)]

    def shown(self, root: Unit) -> list[Unit]:
        return [self.units[key] for key in self.origin.listed] if self.joining else [root]

    def exported(self, root: Unit, internal: dict[tuple[str, str], str]) -> list[ast.stmt]:
        return [made for unit in self.shown(root) for made in self.exports_statement(unit, internal)]

    def bundle(self, root: Unit, internal: dict[tuple[str, str], str]) -> Bundle:
        before = 1 + len(self.hoisted)

        def file(unit: Unit) -> ModuleFile:
            exports = tuple((local, internal[made]) for local, made in self.offered(unit))
            imports = tuple((before + at, key) for at, key in unit.imports)
            listed, late = unit.key in self.origin.listed, frozenset(unit.late_keys)
            left, doc = unit.key in self.left, ast.get_docstring(unit.tree, clean=False)
            return ModuleFile(
                unit.key, unit.file, unit.label, listed, imports, exports, left, late, doc, unit.installed
            )

        files = {unit.key: file(unit) for unit in self.order if not (unit.root and self.joining)}
        homes = {new: key for (key, _), new in internal.items()}
        nodes = {new: self.units[key].nodes[name] for (key, name), new in internal.items()}
        stated = [n for unit in self.order for n in walk(unit.tree) if isinstance(n, ast.Global)]
        changed = {name for n in stated for name in n.names if name in homes}
        run = set(reached([unit.key for unit in self.shown(root)], self.edges))
        return Bundle(files, homes, nodes, bool(self.origin.listed), changed, idle=frozenset(self.units.keys() - run))

    def edges(self, key: str) -> list[str]:
        return [*(k for k in folders_above(key) if k in self.units), *(name for _, name in self.units[key].imports)]

    def rename(self, renamers: dict[str, Renamer], items: list[tuple[Unit, ast.stmt]]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for unit, node in items:
            renamers[unit.key].reset(node in unit.for_types)
            made = node
            with self.errors.within(file=unit.file):
                made = renamers[unit.key].visit(node)
            out.append(made)
        return out

    def assemble(self, root: Unit) -> Joined:
        unlisted = [e for unit in self.shown(root) for e in undefined_exports(unit.tree, unit.held)]
        internal = self.internal_names()
        renames = {new: key[1] for key, new in internal.items() if new != key[1]}
        renames.update(self.moved)
        renames.update({new: name for unit in self.order for name, new in unit.renamed_imports.items()})
        self.errors.renames = renames
        defined = {name for unit in self.order for name in unit.defs}
        given = {name: target for name, target in self.locals.items() if target != (name,)}
        shared = BUILTINS | set(self.locals)
        names = Names(self.units, internal, defined, shared, set(self.locals), set(self.words), given)
        renamers = {u.key: Renamer(u, names) for u in self.order}
        body = self.rename(renamers, self.emitted)
        for renamer in renamers.values():
            renames.update(renamer.moved)
        guard = self.rename(renamers, [] if self.guard is None else [self.guard])
        statements = [future_import(), *self.hoisted, *body, *self.exported(root, internal), *guard]
        statements = with_entry(statements) if self.enters else statements
        rank_statements(statements)
        return Joined(ast.Module(statements, []), renames, unlisted, self.bundle(root, internal))

    def follow(self) -> None:
        known = len(self.errors.found)
        while self.refused:
            unit, node = self.refused.pop(0)
            with self.errors.within(file=unit.file):
                for i in imported_by(node):
                    if self.is_project(i.module) or i.level:
                        key = i.module if isinstance(node, ast.Import) else self.absolute(unit, node)
                        self.import_module(key, node, listing=False)
            self.finish_imports()
        if len(self.errors.found) > known:
            raise Unfollowed

    def run(self, root: Unit) -> Joined:
        self.track(root)
        with self.errors.within(file=root.file):
            for prefix in folders_above(root.key):
                self.load(self.unit_of(prefix, root.tree), listing=False)
        self.load(root, listing=False)
        self.finish_imports()
        self.errors.abort_if_errors()
        self.follow()
        self.serves = any(self.is_app(u.tree) for u in self.order)
        for file, misplaced in self.misplaced:
            self.errors.record(misplaced, file=file)
        elsewhere = root.namespace.get(MAIN, Binding(root.key)).module != root.key
        self.enters = self.executable and enters(root.tree, self.serves, self.libraries, elsewhere)
        self.check_units()
        return self.assemble(root)


def enters(tree: ast.Module, serves: bool, libraries: Libraries, elsewhere: bool = False) -> bool:
    return (not serves or libraries.commands(tree)) and runs_more(tree, libraries.runner, elsewhere)


def by_itself(tree: ast.Module, source: str, reading: Reading, moved: dict[str, str]) -> Joined:
    taken, errors = set(WORDS.findall(source)), reading.errors
    wrapped = reading.executable and enters(tree, reading.is_app(tree), reading.libraries)
    defined = definition_names(tree.body)
    written = set(filter(reading.libraries.writes, taken)) - {i.local for i in imports_in(tree)}
    held = written & (defined | bound_names(tree))
    replaced = [*replaced_names(tree), *([MAIN] if wrapped and MAIN in defined else []), *sorted(held)]
    internal = {(SCRIPT, name): own_name(name, taken) for name in replaced}
    unlisted = undefined_exports(tree)
    if not (internal or written or wrapped):
        errors.renames = dict(moved)
        return Joined(tree, errors.renames, unlisted)
    unit = Unit(SCRIPT, "", source, "", -1, root=True, tree=tree)
    unit.namespace = {name: Binding(SCRIPT, name) for _, name in internal}
    unit.renamed_imports = {name: own_name(name, taken) for name in sorted(written - held)}
    named = {name: made for (_, name), made in internal.items()} | unit.renamed_imports
    errors.renames = {**moved, **{made: name for name, made in named.items()}}
    made = Renamer(unit, Names({SCRIPT: unit}, internal, set(), set())).visit(tree)
    made.body = with_entry(made.body) if wrapped else made.body
    return Joined(made, errors.renames, unlisted)


def nowhere(key: str) -> Path | None:
    return None


def alone(i: Imported) -> bool:
    return False


def join(tree: ast.Module, source: str, origin: Origin | None, reading: Reading) -> Joined:
    imported = any(i.local == MAIN for i in imports_in(tree))
    if not reading.executable and runs_more(tree, reading.libraries.runner, imported):
        tree.body.pop()
    path, module = ("", SCRIPT) if origin is None else (os.path.abspath(origin.path), origin.name)
    reading.errors.tops[-1] = file_top(tree, source, path, module)
    loader = None if origin is None else Loader(origin, reading)
    package = module.rpartition(".")[0]
    if loader is not None:
        loader.leave_packages(tree, package)
        loader.loads.start(tree, package)
    apart = Place(reading.libraries, reading.errors, alone, always_loads, executable=reading.executable)
    place = apart if loader is None else loader.place(package)
    decide(tree, place)
    kept = keep_last_imports(tree, place, package, None if loader is None else loader.loads.files)
    load_packages(tree, place)
    modules = provided_modules(reading.libraries)
    lonely = Raising(partial(is_given, modules=modules), alone, alone, alone, alone)
    raised = raise_imports(tree, lonely if loader is None else loader.raising(package, ""))
    raised.renames |= kept.renames | raise_classes(tree, reading.executable)
    folder = nowhere if loader is None else loader.folder
    folders = Folders(package, reading.executable, folder, reading.libraries.folder_class)
    write_package_files(tree, folders, reading.errors)
    written = str(origin.path.resolve()) if origin is not None and reading.executable else None
    shown = entry_name(tree, module, reading.libraries.imported(tree)) if reading.executable else None
    write_file_names(tree, written, shown, reading.errors)
    write_versions(tree, Facts(reading.libraries.versioned, package, reading.executable), reading.errors)
    if loader is None or not (loader.joins(tree) or raised.late or (raised.refused and reading.follows)):
        if kept.refused:
            raise reading.errors.failure()
        return by_itself(tree, source, reading, raised.renames)
    root = loader.seed(tree, source)
    root.late, root.raised = raised.late, raised.names
    loader.refused = [(root, node) for node in raised.refused if reading.follows]
    loader.moved.update(raised.renames)
    return loader.run(root)


@dataclass
class Project:
    text: str
    origin: Origin | None
    libraries: Libraries
    executable: bool = True
    runs: bool = True

    def joined(self, errors: Diagnostics) -> Joined:
        reading = Reading(errors, self.libraries.serves, self.executable, self.libraries)
        before = errors.mark()
        try:
            return join(parse(self.text), self.text, self.origin, reading)
        except Unfollowed:
            errors.undo(before)
            return join(parse(self.text), self.text, self.origin, replace(reading, follows=False))
