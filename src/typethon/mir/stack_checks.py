from typethon.mir.body import Assert, Assign, Body, Fits, Goto
from typethon.mir.summaries import Summaries


def recursive(calls: dict[str, set[str]]) -> set[str]:
    left, size = set(calls), -1
    while size != len(left):
        size = len(left)
        left = {name for name in left if calls[name] & left}
        left &= {called for name in left for called in calls[name]}
    return left


def drop_stack_check(body: Body) -> None:
    for block in body.blocks:
        checks = [s for s in block.statements if isinstance(s, Assign) and s.rvalue == Fits("Stack", ())]
        if checks and isinstance(block.terminator, Assert):
            block.statements = [s for s in block.statements if s not in checks]
            block.terminator = Goto(block.terminator.target)


def keep_stack_checks_of_recursion(bodies: list[Body], summaries: Summaries) -> None:
    deep = recursive(summaries.calls)
    for body in bodies:
        if body.name not in deep:
            drop_stack_check(body)
