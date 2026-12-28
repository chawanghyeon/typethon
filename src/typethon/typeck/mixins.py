import ast
import builtins
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from typethon.diagnostics.errors import (
    Applicability,
    Edit,
    Fix,
    Span,
    help_only,
    inserted,
    replaced,
    restore,
    source_lines,
    span_of,
    written_after,
)
from typethon.diagnostics.private_names import written_tree
from typethon.middle.program import Func
from typethon.middle.types import NONE, immutable, show
from typethon.syntax.annotation_parts import last_name, name_of
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import called_name
from typethon.syntax.contracts import BORROW
from typethon.syntax.declarations import decorated_by, functions_by_name, functions_in
from typethon.syntax.expressions import named
from typethon.syntax.imports import Imported, imported_by, imports_in, loads_from
from typethon.syntax.names import IDENTIFIER
from typethon.syntax.rebinding import module_names
from typethon.syntax.scopes import own_parameters
from typethon.syntax.walk import own_nodes, walk
from typethon.typeck.state import FnCtxt

MARK = "@abstractmethod"
CLASS_NAME = re.compile(rb"class\s+(\w+\s*(?:\(\s*\))?)\s*:")
STUB = f"write its body; a method that only the subclasses define is an `{MARK}` of a class that extends `ABC`"
Needs = tuple[tuple[str, str], ...]
ASKED = {"super": 0, "isinstance": 1, "issubclass": 1}


@dataclass(frozen=True)
class Home:
    cls: ast.ClassDef
    tree: ast.Module
    text: str
    file: int | None

    def edited(self, edits: list[Edit]) -> tuple[Edit, ...]:
        return tuple(replace(e, span=replace(e.span, file=self.file)) for e in edits)


@dataclass(frozen=True)
class Declared:
    lines: tuple[str, ...]
    names: frozenset[str]
    home: Home


def home_of(cx: FnCtxt, cls: str) -> Home | None:
    node = cx.classes[cls].node
    text = cx.errors.text_at(node)
    tree = written_tree(text)
    found = next((n for n in walk(tree) if isinstance(n, ast.ClassDef) and n.lineno == node.lineno), None)
    return None if found is None else Home(found, tree, text, span_of(node).file)


def below(cx: FnCtxt, owner: str) -> list[str]:
    return [c for c, order in cx.module.markers.orders.items() if owner in order and c in cx.classes]


def defines(cx: FnCtxt, cls: str, name: str) -> bool:
    func = cx.funcs.get(f"{cls}.{name}")
    return func is not None and func.node not in cx.copies


def class_names(n: ast.AST) -> Sequence[ast.expr | None]:
    if isinstance(n, ast.arg | ast.AnnAssign):
        return [n.annotation]
    if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef):
        return [n.returns]
    if isinstance(n, ast.Call):
        return n.args[ASKED.get(called_name(n) or "", len(n.args)) :]
    return n.bases if isinstance(n, ast.ClassDef) else []


def only_named(tree: ast.Module) -> set[ast.AST]:
    nodes = [*walk(tree)]
    parts = [part for n in nodes for part in class_names(n) if part is not None]
    read = {n.value for n in nodes if isinstance(n, ast.Attribute)}
    return read | {n for part in parts for n in walk(part)} | {n.cls for n in nodes if isinstance(n, ast.MatchClass)}


def builds(tree: ast.Module, name: str, makers: set[str]) -> bool:
    nodes, quiet = [*walk(tree)], only_named(tree)
    valued = (n for n in nodes if isinstance(n, ast.Name | ast.Attribute) and n not in quiet)
    made = (last_name(n.value) for n in nodes if isinstance(n, ast.Attribute) and n.attr in makers)
    aliased = (i.name for n in nodes for i in imported_by(n) if i.aliased)
    return name in {*map(last_name, valued), *made, *aliased}


def built(cx: FnCtxt, cls: str) -> bool:
    trees = [written_tree(top.text) for top in cx.errors.tops.values()]
    makers = {f.name for tree in trees for f in functions_in(tree) if decorated_by(f, "classmethod")}
    return any(builds(tree, restore(cls, cx.errors.renames), makers) for tree in trees)


def overriders(cx: FnCtxt, owner: str, name: str) -> list[Func]:
    found: dict[str, Func] = {}
    for cls in below(cx, owner):
        order = cx.module.markers.orders[cls]
        ahead = [cls, *order[: order.index(owner)]]
        own = next((c for c in ahead if defines(cx, c, name)), None)
        if own is not None:
            found[own] = cx.funcs[f"{own}.{name}"]
        elif built(cx, cls) or any(defines(cx, c, name) for c in order if c != owner):
            return []
    return list(found.values())


def hidden_by(cx: FnCtxt, owner: str, name: str) -> tuple[str, str] | None:
    for cls in below(cx, owner):
        order = [cls, *cx.module.markers.orders[cls]]
        own = next((c for c in order if defines(cx, c, name)), None)
        if own is not None and order.index(own) > order.index(owner):
            return cls, own
    return None


def may_declare(cx: FnCtxt, owner: str, name: str) -> bool:
    cls = cx.classes.get(owner)
    if cls is None or cls.thrown or cls.typed or cls.protocol or name.startswith("__"):
        return False
    listed = owner in (cx.module.exports or ())
    return not (listed or owner in cx.instances or owner in cx.generic_classes or built(cx, owner))


def written_method(home: Home, raw: ast.FunctionDef | ast.AsyncFunctionDef) -> Declared | None:
    params, marks = own_parameters(raw.args), raw.decorator_list
    notes = [*(p.annotation for p in params[1:]), raw.returns, *(p.annotation for p in params[:1] if p.annotation)]
    parts = [n for note in notes if note is not None for n in walk(note)]
    defaults = [d for d in (*raw.args.defaults, *raw.args.kw_defaults) if d is not None]
    plain = not marks or (len(marks) == 1 and named(marks[0], ("property",)))
    names = frozenset(n.id for n in parts if isinstance(n, ast.Name))
    quoted = any(isinstance(n, ast.Constant) and isinstance(n.value, str) for n in parts)
    if None in notes or not plain or quoted or BORROW in names or raw.returns is None:
        return None
    if any(isinstance(n, ast.Yield | ast.YieldFrom) for n in own_nodes(raw)):
        return None
    if not params or not all(isinstance(d, ast.Constant) for d in defaults):
        return None
    head = "async def" if isinstance(raw, ast.AsyncFunctionDef) else "def"
    line = f"{head} {raw.name}({tree_text(raw.args)}) -> {tree_text(raw.returns)}: ..."
    return Declared((*(["@property"] if marks else []), MARK, line), names, home)


def declared_by(cx: FnCtxt, func: Func, name: str) -> Declared | None:
    home = home_of(cx, func.owner or "")
    raw = None if home is None else functions_by_name(home.cls.body).get(name)
    if home is None or raw is not None:
        return None if home is None or raw is None else written_method(home, raw)
    if func.decorator != "property" or func.lends or func.ret == NONE or not immutable(func.ret):
        return None
    held = cx.errors.show(show(func.ret))
    return Declared(("@property", MARK, f"def {name}(self) -> {held}: ..."), frozenset(IDENTIFIER.findall(held)), home)


def visible(home: Home, name: str) -> bool:
    postponed = any(loads_from(s, ("__future__",)) for s in home.tree.body)
    above = [s for s in home.tree.body if postponed or s.lineno < home.cls.lineno]
    if name in module_names(ast.Module(above, [])):
        return True
    return hasattr(builtins, name) and name not in module_names(home.tree)


def imported_as(home: Home, name: str) -> Imported | None:
    return next((i for i in imports_in(home.tree) if i.local == name), None)


def brought(cx: FnCtxt, name: str, given: Home, owner: Home) -> Needs | None:
    if given.file == owner.file:
        return () if visible(owner, name) else None
    held, here = imported_as(given, name), imported_as(owner, name)
    taken = name in module_names(owner.tree)
    if held is None:
        return () if hasattr(builtins, name) and not taken and name not in module_names(given.tree) else None
    ours = any(top.module == held.module for top in cx.errors.tops.values())
    if not held.absolute or held.aliased or ours or (taken and (here is None or here.qualified != held.qualified)):
        return None
    return ((held.module, "" if held.whole else held.name),)


def with_abc(cx: FnCtxt, owner: str, home: Home) -> list[Edit] | None:
    if owner in cx.module.markers.abstract:
        return []
    homes = [found for cls in below(cx, owner) if (found := home_of(cx, cls)) is not None]
    if any(name_of(base) == "ABC" for found in homes for base in found.cls.bases[:-1]):
        return None
    if home.cls.bases:
        last = home.cls.bases[-1]
        return [replaced(last, "ABC") if name_of(last) == "object" else written_after(last, ", ABC")]
    line = home.cls.lineno
    written = CLASS_NAME.match(source_lines(home.text)[line - 1].encode(), home.cls.col_offset)
    if written is None:
        return None
    return [Edit(Span(line, written.start(1), line, written.end(1)), f"{home.cls.name}(ABC)")]


def indent_of(home: Home, method: ast.stmt) -> str:
    return source_lines(home.text)[method.lineno - 1][: method.col_offset]


def marked(cx: FnCtxt, owner: str, home: Home, edits: list[Edit], needs: Needs) -> Fix:
    said = f"declare it in `{owner}` as an `{MARK}`, as the classes that extend `{owner}` define it"
    used = (*([("abc", "ABC")] if len(edits) > 1 else []), ("abc", "abstractmethod"), *needs)
    kind = Applicability.SAFE if cx.module.executable else Applicability.UNSAFE
    return Fix(said, kind, home.edited(edits), used)


def declared_abstract(cx: FnCtxt, owner: str, name: str, read: bool) -> Fix | None:
    found = overriders(cx, owner, name) if may_declare(cx, owner, name) else []
    home = home_of(cx, owner) if found else None
    given = [declared_by(cx, func, name) for func in found if (func.decorator == "property") is read]
    alike = [d for d in given if d is not None and given[0] is not None and d.lines == given[0].lines]
    if home is None or not alike or len(alike) < len(found):
        return None
    needs = [brought(cx, word, alike[0].home, home) for word in sorted(alike[0].names)]
    base, first = with_abc(cx, owner, home), next(iter(functions_by_name(home.cls.body).values()), None)
    if None in needs or base is None or first is None:
        return None
    indent = indent_of(home, first)
    line = min([first.lineno, *(d.lineno for d in first.decorator_list)])
    text = "".join(f"{indent}{part}\n" for part in alike[0].lines)
    edits = [*base, inserted(line, f"{text}\n")]
    return marked(cx, owner, home, edits, tuple(n for need in needs for n in need or ()))


def stub_fix(cx: FnCtxt, e: ast.Constant) -> Fix | None:
    func = cx.func
    body = func.node.body if func is not None else []
    if func is None or func.owner is None or not isinstance(body[0], ast.Expr) or body[0].value is not e:
        return None
    owner, name = func.owner, func.name.rpartition(".")[2]
    home = home_of(cx, owner) if may_declare(cx, owner, name) and overriders(cx, owner, name) else None
    raw = None if home is None else functions_by_name(home.cls.body).get(name)
    base = None if home is None else with_abc(cx, owner, home)
    if home is None or raw is None or base is None or not all(named(d, ("property",)) for d in raw.decorator_list):
        return help_only(STUB)
    return marked(cx, owner, home, [*base, inserted(raw.lineno, f"{indent_of(home, raw)}{MARK}\n")], ())
