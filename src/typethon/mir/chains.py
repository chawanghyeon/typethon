from collections.abc import Callable, Iterable

from typethon.diagnostics.errors import Note, Span
from typethon.middle.function_names import shown_name
from typethon.middle.special import SPECIAL
from typethon.mir.body import nodes, span_of_node
from typethon.mir.summaries import Effect, Slot, Summaries

End = Callable[[str], tuple[Note, ...] | None]


def step(caller: str, callee: str, at: Span) -> Note:
    verb = "runs" if callee.rpartition(".")[2] in SPECIAL else "calls"
    return Note(at, f"`{shown_name(caller)}` {verb} `{shown_name(callee)}` here")


def called_in(summaries: Summaries, name: str) -> list[tuple[str, Span]]:
    body = summaries.bodies.get(name)
    if body is None:
        return []
    return [(callee, span_of_node(node)) for node in nodes(body) for callee in summaries.callees(body, node)]


def chain(summaries: Summaries, start: Iterable[str], end: End) -> tuple[Note, ...]:
    came: dict[str, tuple[Note, ...]] = dict.fromkeys(start, ())
    pending = list(came)
    for name in pending:
        found = end(name)
        if found is not None:
            return (*came[name], *found)
        for callee, at in called_in(summaries, name):
            if callee not in came:
                came[callee] = (*came[name], step(name, callee, at))
                pending.append(callee)
    return ()


def chain_to_effect(
    summaries: Summaries, start: Iterable[str], act: str, wanted: Callable[[Effect], bool]
) -> tuple[Note, ...]:
    def acting(name: str) -> tuple[Note, ...] | None:
        body = summaries.bodies.get(name)
        for node, effect in [] if body is None else summaries.direct(body):
            if wanted(effect):
                return (Note(span_of_node(node), f"`{shown_name(name)}` {act} here"),)
        return None

    return chain(summaries, start, acting)


def chain_to_store(summaries: Summaries, start: Iterable[str], slots: Iterable[Slot | None]) -> tuple[Note, ...]:
    held = {slot for slot in slots if slot is not None}
    return chain_to_effect(
        summaries, start, "gives it another value", lambda effect: not held.isdisjoint(effect.stores)
    )


def chain_to_function(summaries: Summaries, start: Iterable[str], func: str) -> tuple[Note, ...]:
    return chain(summaries, start, lambda name: () if name == func else None)
