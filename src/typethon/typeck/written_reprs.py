import ast

from typethon.diagnostics.errors import Applicability, Fix, help_only, inserted, of_file, span_of
from typethon.diagnostics.private_names import written_tree
from typethon.middle.types import BoxFnT, TaskT, Type, components
from typethon.syntax.walk import walk
from typethon.typeck.state import FnCtxt

LONGEST = 100


def runs(t: Type) -> bool:
    return isinstance(t, BoxFnT | TaskT) or any(map(runs, components(t)))


def shown_fields(name: str, fields: list[str]) -> list[str]:
    parts = [f"{field}={{self.{field}!r}}" for field in fields]
    whole = f'return f"{name}({", ".join(parts)})"'
    if len(whole) <= LONGEST:
        return [whole]
    texts = [f"{name}({parts[0]}, ", *(f"{part}, " for part in parts[1:-1]), f"{parts[-1]})"]
    return ["return (", *(f'    f"{text}"' for text in texts), ")"]


def written_repr(cx: FnCtxt, name: str) -> Fix:
    said, cls = "add `@dataclass` for a repr", cx.classes.get(name)
    if cls is None or cls.node.lineno < 1 or cls.protocol:
        return help_only(said)
    text = cx.errors.text_at(cls.node)
    nodes = [n for n in walk(written_tree(text)) if isinstance(n, ast.ClassDef) and n.lineno == cls.node.lineno]
    if not nodes or nodes[0].body[0].lineno == nodes[0].lineno or not text.endswith("\n"):
        return help_only(said)
    fields = [field for field, t in cls.fields.items() if field.isidentifier() and not runs(t)]
    margin = " " * nodes[0].body[0].col_offset
    level = margin[nodes[0].col_offset :]
    lines = ["def __repr__(self) -> str:", *(f"{level}{line}" for line in shown_fields(nodes[0].name, fields))]
    method = "".join(f"{margin}{line}\n" for line in lines)
    edit = inserted((nodes[0].end_lineno or 0) + 1, f"\n{method}")
    fix = f"{said}, or a `__repr__` that shows its fields"
    return Fix(fix, Applicability.UNSAFE, (of_file(edit, span_of(cls.node).file),))
