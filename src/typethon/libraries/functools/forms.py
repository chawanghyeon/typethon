import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.functools.partials import left_over, partial_call
from typethon.middle.function_names import public
from typethon.middle.library import Forms, Rewriting
from typethon.middle.natives import built
from typethon.resolve.rebound import changing_reads
from typethon.syntax.annotation_parts import immutable, type_names
from typethon.syntax.arguments import only_positional
from typethon.syntax.astutil import relocated, tree_text
from typethon.syntax.contracts import hand_on_borrow
from typethon.syntax.declarations import functions_by_name
from typethon.syntax.expressions import is_literal, named
from typethon.syntax.made_names import MADE
from typethon.syntax.names import texts_in
from typethon.syntax.new_nodes import lambda_of
from typethon.syntax.walk import copied

MODULE = "functools"
CACHE = "cache"
LRU_CACHE = "lru_cache"
PARTIAL = "partial"
LRU_SIZE = 128
UNFIT = 0
CACHE_ADVICE = {
    CACHE: "write `@cache` without a call",
    LRU_CACHE: "write `@lru_cache` or `@lru_cache(maxsize=n)` with `n` a literal above 0, or `None`",
}


def partial_lambda(node: ast.Call, params: list[str]) -> ast.Lambda:
    return lambda_of(node, params, partial_call(node, params))


def plain_parameters(node: ast.FunctionDef) -> bool:
    a = node.args
    return not (a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs) and bool(a.args)


def is_key(annotation: ast.expr | None) -> bool:
    return annotation is not None and immutable(annotation) and "float" not in type_names(annotation)


def untyped(node: ast.FunctionDef) -> bool:
    fits = plain_parameters(node) or (node.args.args == [] and only_positional(node.args))
    return fits and None in (node.returns, *(p.annotation for p in node.args.args))


def cache_problem(node: ast.FunctionDef) -> str | None:
    if node.args.args == [] and only_positional(node.args):
        return None
    if not plain_parameters(node):
        return "takes positional parameters"
    if not all(is_key(p.annotation) for p in node.args.args):
        return "takes only `int`, `str`, `bool` and `bytes` parameters and tuples of them, the keys of its table"
    if node.returns is None or not immutable(node.returns):
        return "of parameters returns a number, a text or a tuple of them, which its table keeps by value"
    return None


def shares_result(node: ast.FunctionDef) -> bool:
    returns = node.returns
    tupled = isinstance(returns, ast.Subscript) and named(returns.value, ("tuple",))
    return returns is not None and not tupled and not immutable(returns)


def fresh(base: str, taken: set[str]) -> str:
    name = base
    while name in taken:
        name += "_"
    return name


def cached_function(node: ast.FunctionDef, memo: str, body: str, limit: int | None) -> list[ast.stmt]:
    assert node.returns is not None
    ret, params = tree_text(node.returns), [p.arg for p in node.args.args]
    if params:
        table, steps = keyed_steps(node, (memo, body, ret), limit)
    else:
        table = f"{memo}: list[{ret}] = []"
        steps = f"if len({memo}) == 0:\n    {memo}.append({body}())\nreturn {memo}[0]"
    wrapper = copied(node)
    wrapper.decorator_list = []
    hand_on_borrow(node, wrapper)
    wrapper.body = built(steps, node)
    node.name, node.decorator_list = body, []
    return [*built(table, node), relocated(wrapper, node), node]


def keyed_steps(node: ast.FunctionDef, names: tuple[str, str, str], limit: int | None) -> tuple[str, str]:
    memo, body, ret = names
    params = [p.arg for p in node.args.args]
    kinds = [tree_text(p.annotation) for p in node.args.args if p.annotation is not None]
    key, result = fresh("key", set(params)), fresh("result", set(params))
    key_type = kinds[0] if len(kinds) == 1 else f"tuple[{', '.join(kinds)}]"
    key_value = params[0] if len(params) == 1 else f"({', '.join(params)})"
    renew = "" if limit is None else f"    {result} = {memo}.pop({key})\n    {memo}[{key}] = {result}\n"
    evict = "" if limit is None else f"if len({memo}) >= {limit}:\n    {memo}.pop(list({memo})[0])\n"
    steps = (
        f"{key} = {key_value}\nif {key} in {memo}:\n{renew}    return {memo}[{key}]\n"
        f"{result} = {body}({', '.join(params)})\n{evict}{memo}[{key}] = {result}\nreturn {result}"
    )
    return f"{memo}: dict[{key_type}, {ret}] = {{}}", steps


def kept_results(name: str, call: ast.Call | None) -> int | None:
    given = [] if call is None else [*call.args, *(k.value for k in call.keywords if k.arg in ("maxsize", None))]
    if name == CACHE:
        return None if call is None else UNFIT
    if not given:
        return LRU_SIZE if call is None or not call.keywords else UNFIT
    size = given[0].value if isinstance(given[0], ast.Constant) else UNFIT
    extra = call is not None and len(call.args) + len(call.keywords) != 1
    if extra or not (size is None or (type(size) is int and size > 0)):
        return UNFIT
    return size


def listed_names(tree: ast.Module) -> set[str] | None:
    lists = [s.value for s in tree.body if isinstance(s, ast.Assign) and named(s.targets[0], ("__all__",))]
    return texts_in(lists) if lists else None


class FunctoolsForms(Forms):
    def __init__(self, program: Rewriting, tree: ast.Module) -> None:
        super().__init__(program, tree)
        self.listed = listed_names(tree)
        self.defined = functions_by_name(tree.body)
        self.changing = changing_reads(tree)

    def offered(self, name: str) -> bool:
        return public(name) if self.listed is None else name in self.listed

    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        return self.partial(node) if name == PARTIAL else None

    def cache_decorator(self, deco: ast.expr) -> tuple[int | None] | None:
        call = deco if isinstance(deco, ast.Call) else None
        module, name = self.program.target(call.func if call is not None else deco) or ("", "")
        if module != MODULE or name not in CACHE_ADVICE:
            return None
        size = kept_results(name, call)
        if size == UNFIT:
            text = f"typethon keeps the results of `{name}` in a table of a known size: {CACHE_ADVICE[name]}"
            self.program.refused(deco, text)
        return (size,)

    def function(self, node: ast.FunctionDef) -> list[ast.stmt] | None:
        found = [size for d in node.decorator_list if (size := self.cache_decorator(d)) is not None]
        if not found:
            return None
        if untyped(node):
            node.decorator_list = []
            return [node]
        reason = cache_problem(node) if len(node.decorator_list) == 1 else "has no other decorator"
        if reason is None and not self.program.executable and self.offered(node.name) and shares_result(node):
            reason = "that Python calls returns a value that never changes: CPython gives every caller the same object"
        if reason is not None:
            self.program.problems.append(error_at(node, Code.UNSUPPORTED_SYNTAX, f"a cached function {reason}"))
        if reason is not None or found[0][0] == UNFIT:
            node.decorator_list = []
            return [node]
        once = f"{MADE}once_{node.name}"
        memo = self.program.internal((MODULE, f"memo_{node.name}"), node.name) if node.args.args else once
        body = self.program.internal((MODULE, f"body_{node.name}"), node.name)
        return cached_function(node, memo, body, found[0][0])

    def partial(self, node: ast.Call) -> ast.expr:
        function = node.args[0] if node.args else None
        target = self.defined.get(function.id) if isinstance(function, ast.Name) else None
        bound = [*node.args[1:], *(kw.value for kw in node.keywords)]
        left = None if target is None else left_over(target, node)
        if left is None or not all(is_literal(b) or isinstance(b, ast.Name) for b in bound) or self.changing & {*bound}:
            text = (
                "`partial` stands where its place says how many arguments it is given, as `key=`, `map` or a parameter "
                "`Callable[[int], str]` does, and where its bound values can be kept on the line before; "
                "write a lambda or a `def` that makes the call"
            )
            return self.program.refused(node, text)
        return partial_lambda(node, [self.program.internal((MODULE, f"partial{i}"), PARTIAL) for i in range(left)])
