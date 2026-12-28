import ast

from typethon.middle.function_names import WRITTEN_AS
from typethon.syntax.expressions import named
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import copied


def second_name(item: ast.stmt, methods: dict[str, ast.FunctionDef]) -> ast.stmt:
    name = assigned_name(item)
    if name is None or not isinstance(item, ast.Assign) or not named(item.value, methods):
        return item
    made = copied(methods[item.value.id])
    made.name = name
    vars(made).setdefault(WRITTEN_AS, item.value.id)
    return made


def write_method_aliases(tree: ast.Module) -> None:
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        methods: dict[str, ast.FunctionDef] = {}
        for i, item in enumerate(node.body):
            made = node.body[i] = second_name(item, methods)
            bound = made.name if isinstance(made, ast.FunctionDef) else assigned_name(made)
            methods.pop(bound or "", None)
            if isinstance(made, ast.FunctionDef) and not made.decorator_list:
                methods[made.name] = made
