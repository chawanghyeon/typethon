import ast

from typethon.middle.function_names import MODULE, WRITTEN_AS
from typethon.syntax.astutil import placed, source_at
from typethon.syntax.declarations import functions_by_name
from typethon.syntax.expressions import dotted_name, is_none
from typethon.syntax.new_nodes import called
from typethon.syntax.scopes import bound_in, own_parameters
from typethon.syntax.statements import assigned_names
from typethon.validate.entry_guard import calls_main, is_main_guard
from typethon.validate.function_rules import values_returned

MAIN = "main"
ENDLESS = ("NoReturn", "Never")


def gives_nothing(main: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    written = main.returns is None or is_none(main.returns)
    endless = main.returns is not None and (dotted_name(main.returns) or "").rpartition(".")[2] in ENDLESS
    return not own_parameters(main.args) and all(map(is_none, values_returned(main))) and (written or endless)


def runs_more(tree: ast.Module, runner: str, elsewhere: bool = False) -> bool:
    guards = [node for node in tree.body if is_main_guard(node)]
    if len(guards) != 1 or tree.body[-1] is not guards[0]:
        return False
    main = functions_by_name(tree.body).get(MAIN)
    body = guards[0].body
    plain = len(body) == 1 and calls_main(body[0], runner) and (main is None or gives_nothing(main))
    return elsewhere or not plain


def with_entry(statements: list[ast.stmt]) -> list[ast.stmt]:
    *body, guard = statements
    assert isinstance(guard, ast.If)
    values = [node for node in body if isinstance(node, ast.Assign | ast.AnnAssign)]
    outside = {name for node in values for name in assigned_names(node)}
    shared = sorted(outside & bound_in(guard)[0])
    declared = [placed(ast.Global(shared), guard)] if shared else []
    [entry] = source_at(f"def {MAIN}() -> None: pass", guard)
    assert isinstance(entry, ast.FunctionDef)
    setattr(entry, WRITTEN_AS, MODULE)
    entry.body = [*declared, *guard.body]
    guard.body = [placed(ast.Expr(called(MAIN, [], guard)), guard)]
    return [*body, entry, guard]
