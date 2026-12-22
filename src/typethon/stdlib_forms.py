import ast
import copy

from typethon.astutil import N, int_literal, is_literal, named, placed, string_literal, tree_text
from typethon.natives import built

LOCATED = (ast.expr, ast.stmt, ast.arg, ast.keyword, ast.alias, ast.excepthandler, ast.pattern)
KEY_TYPES = ("int", "str", "bool")
VALUE_TYPES = ("int", "float", "str", "bool")
CLONE = "defaultdict_of_"
EXTRA_VARS = ("V", "W")
HEADS: dict[str, tuple[int, str, str]] = {
    "int": (0, "0", "int"),
    "float": (0, "0.0", "float"),
    "str": (0, '""', "str"),
    "bool": (0, "False", "bool"),
    "list": (1, "[]", "list"),
    "set": (1, "set()", "set"),
    "dict": (2, "{}", "dict"),
    "deque": (1, "deque()", "collections.deque"),
    "Counter": (1, "Counter()", "collections.Counter"),
    "OrderedDict": (2, "OrderedDict()", "collections.OrderedDict"),
}
CONTAINERS = ("list", "set", "dict", "deque", "Counter", "OrderedDict")
LIBRARY_HEADS = ("deque", "Counter", "OrderedDict")


REPEATS = (2, 3)


def has_keyword(call: ast.Call, name: str) -> bool:
    return any(k.arg == name for k in call.keywords)


def repeated_inputs(node: ast.Call) -> list[ast.expr] | str | None:
    given = [k for k in node.keywords if k.arg == "repeat"]
    if not given:
        return None
    count = int_literal(given[0].value)
    if len(node.keywords) != 1 or len(node.args) != 1 or count not in REPEATS:
        return "`product` repeats one input as `product(xs, repeat=2)` or `product(xs, repeat=3)`"
    only = node.args[0]
    if not isinstance(only, ast.Name | ast.Attribute):
        return "`product(xs, repeat=n)` reads `xs` once for each repeat, so `xs` is a variable or a field"
    return [only, *(copy.deepcopy(only) for _ in range((count or 0) - 1))]


def relocated(node: N, at: ast.AST) -> N:
    for part in ast.walk(node):
        if isinstance(part, LOCATED):
            placed(part, at)
    return node


def getter_part(arg: ast.expr, item: ast.Name, name: str) -> ast.expr | None:
    base = copy.deepcopy(item)
    if name == "itemgetter":
        return ast.Subscript(base, copy.deepcopy(arg), ast.Load()) if is_literal(arg) else None
    names = (string_literal(arg) or "").split(".")
    if not all(n.isidentifier() for n in names):
        return None
    out: ast.expr = base
    for attr in names:
        out = ast.Attribute(out, attr, ast.Load())
    return out


def lambda_of(node: ast.AST, params: list[str], body: ast.expr) -> ast.Lambda:
    arguments = ast.arguments([], [ast.arg(p) for p in params], None, [], [], None, [])
    return relocated(ast.Lambda(arguments, body), node)


def getter_lambda(node: ast.Call, name: str, param: str) -> ast.Lambda | None:
    item = ast.Name(param, ast.Load())
    parts = [getter_part(arg, item, name) for arg in node.args]
    if not parts or node.keywords or None in parts:
        return None
    found = [p for p in parts if p is not None]
    return lambda_of(node, [param], found[0] if len(found) == 1 else ast.Tuple(found, ast.Load()))


def partial_lambda(node: ast.Call, function: ast.expr, bound: list[ast.expr], params: list[str]) -> ast.Lambda:
    call = ast.Call(function, [*bound, *(ast.Name(p, ast.Load()) for p in params)], [])
    return lambda_of(node, params, call)


def plain_parameters(node: ast.FunctionDef) -> bool:
    a = node.args
    return not (a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs or a.defaults) and bool(a.args)


def cache_problem(node: ast.FunctionDef, executable: bool) -> str | None:
    if not executable:
        return "keeps its results only in a program, as the values of an extension module are read-only"
    if node.args.args == [] and not (node.args.vararg or node.args.kwarg or node.args.kwonlyargs):
        return None if node.returns is not None else "needs its return type"
    if not plain_parameters(node):
        return "takes positional parameters without defaults"
    if not all(named(p.annotation, KEY_TYPES) for p in node.args.args):
        return "takes only `int`, `str` and `bool` parameters, which can be keys of its table"
    if not named(node.returns, VALUE_TYPES):
        return "of parameters returns an `int`, `float`, `str` or `bool`, which its table keeps by value"
    return None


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
    wrapper = copy.deepcopy(node)
    wrapper.decorator_list = []
    wrapper.body = built(steps, node)
    node.name, node.decorator_list = body, []
    return [*built(table, node), relocated(wrapper, node), node]


def keyed_steps(node: ast.FunctionDef, names: tuple[str, str, str], limit: int | None) -> tuple[str, str]:
    memo, body, ret = names
    params = [p.arg for p in node.args.args]
    kinds = [p.annotation.id for p in node.args.args if isinstance(p.annotation, ast.Name)]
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


def value_type(head: str) -> ast.expr:
    count = HEADS[head][0]
    text = head if count == 0 else f"{head}[{', '.join(EXTRA_VARS[:count])}]"
    return ast.parse(text, mode="eval").body


def clone_bases(head: str) -> ast.expr:
    params = ["K", *EXTRA_VARS[: HEADS[head][0]]]
    return ast.parse(f"Generic[{', '.join(params)}]", mode="eval").body


class Specialize(ast.NodeTransformer):
    def __init__(self, head: str, name: str) -> None:
        self.head = head
        self.name = name

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id == "V":
            return relocated(value_type(self.head), node)
        if node.id == "FACTORY":
            return relocated(ast.Constant(f"<class '{HEADS[self.head][2]}'>"), node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == "made":
            return relocated(ast.parse(HEADS[self.head][1], mode="eval").body, node)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.generic_visit(node)
        node.name = self.name
        node.bases = [relocated(clone_bases(self.head), node)]
        return node


def specialized(template: ast.ClassDef, head: str, name: str) -> ast.ClassDef:
    node = Specialize(head, name).visit(copy.deepcopy(template))
    return ast.fix_missing_locations(node)
