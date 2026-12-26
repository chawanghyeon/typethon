import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.asyncio.prelude import GROUPS, SYNC_HANDLE
from typethon.middle.library import CText, DerivedCall, Site
from typethon.middle.natives import PREFIX
from typethon.middle.types import Mode, TaskT, Type
from typethon.syntax.astutil import placed
from typethon.syntax.import_forms import module_named
from typethon.syntax.new_nodes import part_of

HOLD = "taskgroup_hold"
PLAIN_CALL = (
    "`create_task` of a task group takes only the call of a coroutine function, as a task has no name or context"
)


def create_task(site: Site, e: ast.Call, expected: Type | None) -> Type:
    f = e.func
    assert isinstance(f, ast.Attribute)
    if e.keywords:
        given = e.keywords[0]
        advice = help_only(f"leave out `{given.arg}=`" if given.arg else "write `tg.create_task(f(x))`")
        raise error_at(given.value, Code.INVALID_ARGUMENTS, PLAIN_CALL, advice)
    site.arity(e, e.args, 1, "`create_task`")
    start = placed(ast.Call(part_of(module_named("asyncio", f), "create_task", f), e.args, []), e)
    return site.call_instead(e, f"{PREFIX}{HOLD}", [part_of(f.value, "$h", f), start], [])


def check_hold(site: Site, e: ast.Call, expected: Type | None) -> Type:
    handle, task = site.args(e, [(None, Mode.READ), (None, Mode.OWN)], HOLD)
    assert handle == SYNC_HANDLE and isinstance(task, TaskT)
    site.derive(e, HOLD)
    return task


def hold(call: DerivedCall) -> CText:
    return CText(f"tt_taskgroup_hold({', '.join(call.args)}, {call.line})", (), (GROUPS,))
