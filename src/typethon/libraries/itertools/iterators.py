import ast

from typethon.lowering.map_calls import READING_METHODS, READS_ITEMS
from typethon.middle.library import Key, Rewriting
from typethon.syntax.astutil import placed
from typethon.syntax.calls import calls_builtin, sole_arg
from typethon.syntax.expressions import int_literal, named
from typethon.syntax.names import plain_names
from typethon.syntax.new_nodes import assigning, called, loaded, store_name
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import Transformer, copied, own_nodes
from typethon.validate.class_shape import members
from typethon.validate.generator_types import yields

MODULE = "itertools"
ISLICE: Key = (MODULE, "islice")
TEE: Key = (MODULE, "tee")
COUNT: Key = (MODULE, "count")
COUNTER = "count_object"
MOST_ARGUMENTS = 4
STEPPED = ("range", "zip")
VIEWS = ("keys", "values")
READERS = (*READS_ITEMS, "next")
TEE_ONLY = (
    "as `a, b = tee(xs)`, one name for each copy, and each copy is then read by `next` or a loop; "
    "to read `xs` twice, loop over `xs` twice"
)
TEE_OF_ITERATOR = (
    "`tee` of an iterator would let two names change one iterator; keep the items first, as `items = list(...)`, "
    "and write `tee(items)`"
)


def generators_in(tree: ast.Module) -> tuple[set[str], set[str]]:
    methods = [members(cls) for cls in tree.body if isinstance(cls, ast.ClassDef)]
    plain = {name for found in methods for name, method in found.items() if not yields(method)}
    stepping = {name for found in methods for name, method in found.items() if yields(method)}
    return {name for name, function in members(tree).items() if yields(function)}, stepping - plain


class Iterators(Transformer):
    def __init__(self, program: Rewriting, tree: ast.Module) -> None:
        self.program = program
        self.functions, self.methods = generators_in(tree)
        self.held: frozenset[str] = frozenset()
        self.made = 0
        self.inside = False

    def fresh(self, kind: str) -> str:
        self.made += 1
        return f"${kind}{self.made}"

    def helper(self, node: ast.expr, name: str, shown: str) -> ast.expr:
        self.program.internal((MODULE, name), shown)
        return self.program.definition(node, (MODULE, name))

    def steps(self, call: ast.Call) -> bool:
        if isinstance(call.func, ast.Attribute) and call.func.attr in self.methods:
            return True
        key = self.program.target(call.func)
        return named(call.func, self.functions) or (key is not None and self.program.makes_generator(key))

    def source(self, e: ast.expr) -> ast.expr | None:
        if isinstance(e, ast.Name):
            return e if e.id in self.held else None
        if not isinstance(e, ast.Call):
            return None
        inner = sole_arg(e) if calls_builtin(e, "iter") else None
        if inner is not None:
            return self.source(inner) or inner
        viewed = isinstance(e.func, ast.Attribute) and e.func.attr in VIEWS and not e.args
        return e if viewed or named(e.func, STEPPED) or self.steps(e) else None

    def bound_by(self, s: ast.AST) -> list[str]:
        if not isinstance(s, ast.Assign) or not isinstance(s.value, ast.Call):
            return []
        if self.program.target(s.value.func) == TEE:
            return self.copies(s, s.value)
        name = assigned_name(s)
        return [name] if name is not None and self.steps(s.value) else []

    def scoped(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        before, inside = self.held, self.inside
        self.held, self.inside = before.union(*(self.bound_by(s) for s in own_nodes(node))), True
        self.generic_visit(node)
        self.held, self.inside = before, inside
        return node

    def kept_count(self, target: ast.expr, value: ast.expr | None) -> ast.expr | None:
        kept = isinstance(target, ast.Attribute) or not self.inside
        if not kept or not isinstance(value, ast.Call) or self.program.target(value.func) != COUNT:
            return None
        value.func = self.helper(value.func, COUNTER, "itertools.count")
        return value.func

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AnnAssign:
        made = self.kept_count(node.target, node.value)
        node.annotation = node.annotation if made is None else placed(copied(made), node.annotation)
        self.generic_visit(node)
        return node

    visit_FunctionDef = visit_AsyncFunctionDef = scoped

    def picked(self, target: ast.expr, e: ast.expr) -> tuple[ast.expr, ast.expr, list[ast.expr]] | None:
        if not isinstance(e, ast.Call) or self.program.target(e.func) != ISLICE or e.keywords:
            return None
        source = self.source(e.args[0]) if 1 < len(e.args) <= MOST_ARGUMENTS else None
        if source is None:
            return None
        bounds, kept = e.args[1:], self.fresh("kept")
        chosen = "islice_first" if len(bounds) == 1 else "islice_picks"
        picks = placed(ast.Call(self.helper(e.func, chosen, "islice"), bounds, []), e)
        pair = placed(ast.Tuple([store_name(kept, target), target], ast.Store()), target)
        return pair, called("zip", [picks, source], e), [] if len(bounds) == 1 else [loaded(kept, e)]

    def visit_For(self, node: ast.For) -> ast.For:
        found = self.picked(node.target, node.iter)
        if found is not None:
            node.target, node.iter, tests = found
            node.body = [placed(ast.If(test, node.body, []), node) for test in tests] or node.body
        self.generic_visit(node)
        return node

    def visit_comprehension(self, node: ast.comprehension) -> ast.comprehension:
        found = self.picked(node.target, node.iter)
        if found is not None:
            node.target, node.iter, tests = found
            node.ifs = [*tests, *node.ifs]
        self.generic_visit(node)
        return node

    def generated(self, e: ast.expr) -> ast.expr:
        item = self.fresh("item")
        found = self.picked(store_name(item, e), e)
        if found is None:
            return e
        target, source, tests = found
        return placed(ast.GeneratorExp(loaded(item, e), [ast.comprehension(target, source, tests, 0)]), e)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if isinstance(node.func, ast.Attribute) and node.func.attr in READING_METHODS:
            node.args = [self.generated(a) for a in node.args]
        elif node.args and named(node.func, READERS):
            node.args[0] = self.generated(node.args[0])
        self.generic_visit(node)
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        call = node.value
        if isinstance(call, ast.Call) and self.program.target(call.func) == TEE and call.args:
            names = self.copies(node, call)
            if names:
                return self.teed(node, call, names)
        self.kept_count(node.targets[0], call)
        self.generic_visit(node)
        return node

    def copies(self, node: ast.Assign, call: ast.Call) -> list[str]:
        target = node.targets[0]
        if len(node.targets) != 1 or not isinstance(target, ast.Tuple | ast.List):
            return []
        names = plain_names(target.elts)
        given = [*call.args[1:], *(kw.value for kw in call.keywords)]
        count = int_literal(given[0]) if len(given) == 1 else None if given else 2
        return names if len(names) == len(target.elts) == count else []

    def teed(self, node: ast.Assign, call: ast.Call, names: list[str]) -> list[ast.stmt]:
        items, out = call.args[0], list[ast.stmt]()
        if self.source(items) is not None or isinstance(items, ast.GeneratorExp):
            self.program.refused(call, TEE_OF_ITERATOR)
            return [placed(ast.Pass(), node)]
        shared = items.id if isinstance(items, ast.Name) else self.fresh("tee")
        if not isinstance(items, ast.Name):
            out.append(assigning(shared, items, node))
        for name in names:
            func = self.helper(call.func, "tee_items", "tee")
            out.append(assigning(name, placed(ast.Call(func, [loaded(shared, items)], []), call), node))
        return out
