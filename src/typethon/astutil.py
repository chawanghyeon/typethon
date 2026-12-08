import ast

IMPURE = (ast.Call, ast.NamedExpr, ast.Lambda, ast.ListComp, ast.GeneratorExp, ast.DictComp, ast.SetComp)


def impure(e: ast.expr) -> bool:
    return any(isinstance(n, IMPURE) for n in ast.walk(e))


Comprehension = ast.ListComp | ast.GeneratorExp | ast.SetComp | ast.DictComp


def call_args(e: ast.Call) -> list[ast.expr]:
    return [*e.args, *(kw.value for kw in e.keywords)]


def method_call(e: ast.expr) -> tuple[ast.Call, ast.Attribute] | None:
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute):
        return e, e.func
    return None


def compares_identity(e: ast.Compare) -> bool:
    return isinstance(e.ops[0], ast.Is | ast.IsNot)


def same_expression(a: object, b: object) -> bool:
    if type(a) is not type(b):
        return False
    if isinstance(a, ast.AST):
        return all(same_expression(getattr(a, f), getattr(b, f)) for f in a._fields if f != "ctx")
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same_expression, a, b))
    return a == b


def access_path(e: ast.expr) -> list[ast.expr]:
    path = [e]
    while isinstance(path[0], ast.Attribute | ast.Subscript):
        path.insert(0, path[0].value)
    return path
