from collections.abc import Iterator

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, Note, Span, error_in, help_only
from typethon.middle.function_names import shown_name, starts
from typethon.middle.types import Kind
from typethon.mir.body import (
    Assign,
    Body,
    Copy,
    Local,
    Move,
    Node,
    Place,
    node_operands,
    nodes,
    span_of_node,
)
from typethon.mir.chains import End, called_in, chain, run_by
from typethon.mir.dataflow import reverse_postorder
from typethon.mir.summaries import Summaries


def module_value(body: Body, local: Local | None) -> str | None:
    held = None if local is None else body.locals[local]
    return held.text if held is not None and held.kind is Kind.GLOBAL else None


def places_read(node: Node) -> list[Place]:
    found = [op.place for op in node_operands(node) if isinstance(op, Copy | Move)]
    source = getattr(node.rvalue, "place", None) if isinstance(node, Assign) else None
    changed = node.written if node.written is not None and node.written.projection else None
    return [*found, *(place for place in (source, changed) if isinstance(place, Place))]


def values_read(summaries: Summaries, function: str) -> Iterator[tuple[str, Span]]:
    body = summaries.bodies.get(function)
    if body is None:
        return
    for node in nodes(body):
        for name in [module_value(body, place.local) for place in places_read(node)]:
            if name is not None:
                yield name, span_of_node(node)


class LoadOrder:
    def __init__(self, summaries: Summaries, errors: Diagnostics) -> None:
        self.summaries, self.errors = summaries, errors
        self.starts = [body for name, body in summaries.bodies.items() if starts(name)]
        built = [module_value(body, node.defined) for body in self.starts for node in nodes(body)]
        self.waiting = {name for name in built if name is not None}
        self.read: dict[str, set[str]] = {}

    def read_by(self, function: str) -> set[str]:
        if function not in self.read:
            reached = [function]
            for name in reached:
                reached += {callee for callee, _ in called_in(self.summaries, name, direct=True)}.difference(reached)
            self.read[function] = {value for name in reached for value, _ in values_read(self.summaries, name)}
        return self.read[function]

    def reading(self, value: str) -> End:
        def notes(name: str) -> tuple[Note, ...] | None:
            spans = [span for read, span in values_read(self.summaries, name) if read == value]
            return (Note(spans[0], f"`{shown_name(name)}` reads `{value}` here"),) if spans else None

        return notes

    def check_call(self, body: Body, node: Node) -> None:
        called = run_by(self.summaries, body, node, True) if self.waiting else []
        early = sorted(self.waiting & set[str]().union(*map(self.read_by, called)))
        if early:
            message = f"`{early[0]}` is defined below this call, which CPython runs when the module loads"
            notes = chain(self.summaries, called, self.reading(early[0]), direct=True)
            fix = help_only(f"define `{early[0]}` above it")
            self.errors.record(error_in(span_of_node(node), Code.FORWARD_REFERENCE, message, notes, fix))

    def check(self) -> None:
        for body in self.starts:
            for block in [body.blocks[at] for at in reverse_postorder(body)]:
                for node in [*block.statements, block.terminator]:
                    self.check_call(body, node)
                    self.waiting -= {module_value(body, node.defined) or ""}
