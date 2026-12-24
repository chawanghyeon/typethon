import ast
from collections.abc import Callable, Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.lowering.iterables import CONSUMERS, is_fromkeys
from typethon.lowering.key_arguments import key_function
from typethon.lowering.unpacking import Reads
from typethon.middle.program import SET_METHODS
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.comprehensions import each_of
from typethon.syntax.expressions import named
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import loaded, rows_listed, store_name
from typethon.syntax.scopes import Comprehension
from typethon.syntax.substitution import renamed
from typethon.syntax.walk import Transformer

MAPPED = ("map", "filter")
READS_ITEMS = (*CONSUMERS, "list", "tuple", "dict")
READING_METHODS = ("join", "extend", *SET_METHODS)


class MapRewriter(Transformer):
    def __init__(self, fresh: Callable[[], str], shadowed: Container[str], reads: Reads) -> None:
        self.fresh = fresh
        self.reads = reads
        self.shadowed = shadowed

    def mapped(self, e: ast.expr) -> ast.Call | None:
        if isinstance(e, ast.Call) and named(e.func, MAPPED) and e.func.id not in self.shadowed:
            return e
        return None

    def is_map(self, call: ast.Call) -> bool:
        return named(call.func, ("map",))

    def applied(self, call: ast.Call) -> tuple[str, ast.expr, ast.expr]:
        assert isinstance(call.func, ast.Name)
        name = call.func.id
        if len(call.args) != 2 or call.keywords:
            raise error_at(call, Code.INVALID_ARGUMENTS, f"`{name}` takes a function and one iterable")
        function, source = call.args
        if not isinstance(function, ast.Lambda | ast.Name | ast.Attribute):
            raise error_at(
                function, Code.INVALID_ARGUMENT_TYPE, f"`{name}` takes a lambda, the name of a function or a method"
            )
        if isinstance(function, ast.Attribute) and not self.reads.settled(function.value):
            shown = source_text(function.value)
            raise error_at(
                function.value,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{name}` would work out `{shown}` again for each item, where CPython does so once",
                help_only("keep the object in a variable first"),
            )
        param, body = key_function(function, self.fresh)
        return param, body, source

    def generator(self, call: ast.Call) -> ast.GeneratorExp:
        param, body, source = self.applied(call)
        picks = not self.is_map(call)
        loop = ast.comprehension(store_name(param, call), source, [body] if picks else [], 0)
        return placed(ast.GeneratorExp(loaded(param, call) if picks else body, [loop]), call)

    def generated(self, e: ast.expr) -> ast.expr:
        call = self.mapped(e)
        return e if call is None else self.generator(call)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if isinstance(node.func, ast.Attribute) and node.func.attr in READING_METHODS:
            node.args = [self.generated(a) for a in node.args]
        elif node.args and (named(node.func, READS_ITEMS) or is_fromkeys(node)):
            node.args[0] = self.generated(node.args[0])
        self.generic_visit(node)
        if self.mapped(node) is not None:
            raise error_at(
                node,
                Code.INVALID_CALL,
                f"`{source_text(node.func)}(...)` can only be read where it is written, by a `for` loop, a "
                "comprehension or a function such as `list`, `sum` or `join`; write the generator expression "
                "`(f(x) for x in xs)` or a list comprehension",
            )
        return node

    def mapped_source(self, loop: ast.For | ast.comprehension) -> ast.Call | None:
        loop.iter = rows_listed(loop.iter)
        return self.mapped(loop.iter)

    def visit_For(self, node: ast.For) -> ast.stmt:
        call = self.mapped_source(node)
        if call is None:
            self.generic_visit(node)
            return node
        param, body, source = self.applied(call)
        loop = f"$m{self.fresh()}"
        body = renamed(param, loop).visit(body)
        value = body if self.is_map(call) else loaded(loop, call)
        steps: list[ast.stmt] = [placed(ast.Assign([node.target], value), node), *node.body]
        if not self.is_map(call):
            steps = [placed(ast.If(body, steps, []), node)]
        made = ast.For(store_name(loop, node), source, steps, node.orelse)
        self.generic_visit(made)
        return placed(made, node)

    def comprehension(self, node: Comprehension) -> ast.expr:
        node.generators = [part for g in node.generators for part in self.expanded(g)]
        self.generic_visit(node)
        return node

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = comprehension

    def expanded(self, g: ast.comprehension) -> list[ast.comprehension]:
        call = self.mapped_source(g)
        if call is None:
            return [g]
        param, body, source = self.applied(call)
        shadowed = read_names(g.target) & (read_names(body) - {param})
        if shadowed:
            raise error_at(
                g.target,
                Code.NAME_CONFLICT,
                f"the function given to `{'map' if self.is_map(call) else 'filter'}` reads another `{min(shadowed)}`",
                help_only("give this loop variable another name"),
            )
        if self.is_map(call):
            loop = f"$m{self.fresh()}"
            single = placed(ast.List([renamed(param, loop).visit(body)], ast.Load()), call)
            return [
                each_of(loop, source, call),
                ast.comprehension(g.target, single, g.ifs, 0),
            ]
        if not isinstance(g.target, ast.Name):
            raise error_at(g.target, Code.INVALID_LOOP, "a loop over `filter` needs one loop variable")
        test = renamed(param, g.target.id).visit(body)
        return [ast.comprehension(g.target, source, [test, *g.ifs], 0)]
