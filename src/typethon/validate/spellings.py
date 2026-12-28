import ast
from keyword import iskeyword

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, replaced
from typethon.middle.types import JSON_CONTAINERS, JSON_VALUE
from typethon.middle.version import PYTHON
from typethon.syntax.astutil import in_order, placed, tree_text
from typethon.syntax.calls import calls_builtin
from typethon.syntax.declarations import definition_names
from typethon.syntax.expressions import display_items, is_literal, named, string_literal
from typethon.syntax.loose_types import loosened
from typethon.syntax.names import without_names
from typethon.syntax.new_nodes import called, loaded
from typethon.syntax.scopes import Comprehension, own_parameters
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.class_shape import named_base
from typethon.validate.own_class import says_not_equal

KEYWORDS = {
    "int": ("", "base"),
    "round": ("number", "ndigits"),
    "sum": ("", "start"),
    "pow": ("base", "exp", "mod"),
    "str": ("object", "encoding", "errors"),
    "bytes": ("source", "encoding", "errors"),
    "enumerate": ("iterable", "start"),
}


EXITS = ("__exit__", "__aexit__")
OTHER_NAMES = {"IOError": "OSError", "EnvironmentError": "OSError"}
EMPTY = {"list": "[]", "dict": "{}", "tuple": "()", "str": "''", "bytes": "b''"}
CODECS = {"str": "decode", "bytes": "encode"}
FUNCTIONS = ast.FunctionDef | ast.AsyncFunctionDef
FRAMES = FUNCTIONS | ast.Lambda | (ast.GeneratorExp if PYTHON >= 312 else Comprehension)
FRAME_OF_SUPER = (
    "`super()` takes its object from the function, lambda or generator it stands in, and this one is inside the "
    "method, where CPython finds none or another"
)


def by_place(node: ast.Call) -> None:
    names = KEYWORDS.get(node.func.id, ()) if isinstance(node.func, ast.Name) else ()
    given = {kw.arg: kw.value for kw in node.keywords}
    places = names[len(node.args) : len(node.args) + len(given)]
    if given and places and set(places) == set(given):
        node.args, node.keywords = [*node.args, *(given[name] for name in places)], []
    turned = next((method for name, method in CODECS.items() if calls_builtin(node, name)), None)
    if turned is not None and len(node.args) > 1 and not node.keywords:
        node.func = placed(ast.Attribute(node.args[0], turned, ast.Load()), node.func)
        node.args = node.args[1:]


def one_by_name(item: ast.stmt) -> list[ast.stmt]:
    if not isinstance(item, ast.Assign):
        return [item]
    first, values = item.targets[0], display_items(item.value) or []
    if len(item.targets) > 1:
        pairs = [(target, copied(item.value)) for target in item.targets]
    elif isinstance(first, ast.Tuple) and len(first.elts) == len(values):
        pairs = list(zip(first.elts, values, strict=True))
    else:
        return [item]
    if not all(isinstance(target, ast.Name) and is_literal(value) for target, value in pairs):
        return [item]
    return [placed(ast.Assign([target], value), item) for target, value in pairs]


def bare_supers(node: ast.AST) -> set[ast.Call]:
    return {n for n in walk(node) if isinstance(n, ast.Call) and calls_builtin(n, "super") and not n.args}


def supers_inside(method: ast.AST) -> set[ast.Call]:
    found: set[ast.Call] = set()
    for frame in (n for n in walk(method) if n is not method and isinstance(n, FRAMES)):
        outside = bare_supers(frame.generators[0].iter) if isinstance(frame, Comprehension) else set[ast.Call]()
        found |= bare_supers(frame) - outside
    return found


def check_supers(node: ast.stmt) -> None:
    for cls in [n for n in walk(node) if isinstance(n, ast.ClassDef)]:
        for method in [item for item in cls.body if isinstance(item, FUNCTIONS) and item.args.args]:
            whole = not any(isinstance(n, ast.ClassDef) for n in walk(method))
            for call in in_order(supers_inside(method)) if whole else ():
                text = f"super({cls.name}, {method.args.args[0].arg})"
                fix = Fix(f"write `{text}`", Applicability.UNSAFE, (replaced(call, text),))
                raise error_at(call, Code.INVALID_CALL, FRAME_OF_SUPER, fix)


def super_call(at: ast.AST) -> ast.Call:
    return placed(ast.Call(loaded("super", at), [], []), at)


def member_named(node: ast.expr, builtin: str, count: int) -> tuple[ast.expr, str] | None:
    if not isinstance(node, ast.Call) or not calls_builtin(node, builtin) or len(node.args) != count or node.keywords:
        return None
    name = string_literal(node.args[1])
    return (node.args[0], name) if name is not None and name.isidentifier() and not iskeyword(name) else None


def tested_name(e: ast.expr) -> str | None:
    if not isinstance(e, ast.Call) or not calls_builtin(e, "isinstance") or len(e.args) != 2 or e.keywords:
        return None
    return e.args[0].id if isinstance(e.args[0], ast.Name) else None


def tests_joined(values: list[ast.expr]) -> list[ast.expr]:
    joined: list[ast.expr] = []
    for value in values:
        before = joined[-1] if joined else None
        if isinstance(value, ast.Call) and isinstance(before, ast.Call) and tested_name(value) is not None:
            if tested_name(value) == tested_name(before):
                classes = [part for test in (before, value) for part in display_items(test.args[1]) or [test.args[1]]]
                either = placed(ast.Tuple(classes, ast.Load()), before.args[1])
                joined[-1] = placed(ast.Call(before.func, [before.args[0], either], []), before)
                continue
        joined.append(value)
    return joined


class OneSpelling(Transformer):
    def __init__(self, tree: ast.Module) -> None:
        self.single = not any(isinstance(n, ast.ClassDef) and len(n.bases) > 1 for n in tree.body)
        self.taken = definition_names(tree.body)
        self.described = {*self.taken, *(JSON_CONTAINERS if JSON_VALUE in self.taken else ())}
        self.other_names = without_names(OTHER_NAMES, self.taken)
        self.owner: ast.ClassDef | None = None
        self.receiver: str | None = None

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        kept = [item for item in node.body if not says_not_equal(node, item)] or node.body
        node.body = [part for item in kept for part in one_by_name(item)]
        around, self.owner = self.owner, node
        self.generic_visit(node)
        self.owner = around
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        around = self.receiver
        if self.owner is not None and node in self.owner.body:
            self.receiver = node.args.args[0].arg if node.args.args else None
        self.generic_visit(node)
        self.receiver = around
        if node.name not in EXITS:
            node.returns = loosened(node, node.returns, self.described)
            for arg in own_parameters(node.args):
                arg.annotation = loosened(arg, arg.annotation, self.described)
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.stmt:
        self.generic_visit(node)
        in_class = self.owner is not None and node in self.owner.body
        if loosened(node.target, node.annotation, self.described) is not None or node.value is None or in_class:
            return node
        return placed(ast.Assign([node.target], node.value), node)

    def visit_List(self, node: ast.List) -> ast.expr:
        self.generic_visit(node)
        return placed(ast.Tuple(node.elts, node.ctx), node) if isinstance(node.ctx, ast.Store) else node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        return loaded(self.other_names[node.id], node) if node.id in self.other_names else node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if node.attr != "__class__" or not isinstance(node.ctx, ast.Load):
            return node
        return called("type", [node.value], node)

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.expr:
        self.generic_visit(node)
        if isinstance(node.op, ast.Or) and "isinstance" not in self.taken:
            node.values = tests_joined(node.values)
        return node if len(node.values) > 1 else node.values[0]

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        self.generic_visit(node)
        value = node.operand.value if isinstance(node.operand, ast.Constant) else None
        if isinstance(node.op, ast.USub) and type(value) in (int, float):
            assert isinstance(value, int | float)
            return placed(ast.Constant(-value), node)
        return node

    def visit_Expr(self, node: ast.Expr) -> ast.stmt:
        self.generic_visit(node)
        stored = member_named(node.value, "setattr", 3)
        if stored is not None and isinstance(node.value, ast.Call):
            target = placed(ast.Attribute(*stored, ast.Store()), node)
            return placed(ast.Assign([target], node.value.args[2]), node)
        rootless = self.owner is not None and all(named(base, ("object",)) for base in self.owner.bases)
        return placed(ast.Pass(), node) if rootless and tree_text(node) == "super().__init__()" else node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        by_place(node)
        if calls_builtin(node, "vars") and len(node.args) == 1 and "vars" not in self.taken and not node.keywords:
            return placed(ast.Attribute(node.args[0], "__dict__", ast.Load()), node)
        if not node.args and not node.keywords and isinstance(node.func, ast.Name) and node.func.id not in self.taken:
            return placed(ast.parse(EMPTY[node.func.id], mode="eval").body, node) if node.func.id in EMPTY else node
        read = member_named(node, "getattr", 2)
        if read is not None:
            return placed(ast.Attribute(*read, ast.Load()), node)
        f, own = node.func, (self.receiver or "",)
        if self.owner is None or not node.args:
            return node
        if calls_builtin(node, "super") and named(node.args[0], (self.owner.name,)) and named(node.args[-1], own):
            return super_call(node)
        base = named_base(self.owner.bases[0]) if self.single and len(self.owner.bases) == 1 else None
        if isinstance(f, ast.Attribute) and base and named(f.value, (base,)) and named(node.args[0], own):
            f.value, node.args = super_call(f.value), node.args[1:]
        return node
