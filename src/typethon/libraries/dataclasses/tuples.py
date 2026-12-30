import ast
from collections.abc import Callable, Container
from dataclasses import dataclass, replace

from typethon.syntax.annotation_parts import generic_name, immutable, subscripts, union_parts, unquoted
from typethon.syntax.astutil import tree_text
from typethon.syntax.expressions import is_ellipsis, is_none

Part = tuple[str, str]


def listed(parts: list[Part]) -> tuple[str, str]:
    return ", ".join(t for t, _ in parts), ", ".join(value for _, value in parts)


@dataclass(frozen=True)
class Tuples:
    unchanging: Container[str]
    extended: Container[str]
    items_of: Callable[[str], list[ast.AnnAssign] | None]
    seen: tuple[str, ...] = ()

    def of_class(self, name: str) -> list[Part] | None:
        items = None if name in self.seen else self.items_of(name)
        inner = replace(self, seen=(*self.seen, name))
        parts = [inner.part(item.annotation, f"self.{tree_text(item.target)}") for item in items or []]
        met = [part for part in parts if part is not None]
        return met if met and len(met) == len(parts) else None

    def part(self, annotation: ast.expr, value: str) -> Part | None:
        written = unquoted(annotation)
        if immutable(written, self.unchanging):
            return tree_text(written), value
        if isinstance(written, ast.Name):
            held = None if written.id in self.extended else self.of_class(written.id)
            types = ", ".join(t for t, _ in held or [])
            return (f"tuple[{types}]", f"${written.id}__astuple({value})") if held else None
        sides = union_parts(written)
        if sides is not None:
            inner = self.part(sides[0], value) if len(sides) == 2 and is_none(sides[1]) else None
            return inner and (f"{inner[0]} | None", f"(None if {value} is None else {inner[1]})")
        return self.container(written, value) if isinstance(written, ast.Subscript) else None

    def container(self, written: ast.Subscript, value: str) -> Part | None:
        name, held = generic_name(written), subscripts(written)
        item = f"held{len(self.seen)}_{value.count('held')}"
        if name in ("list", "set") or (name == "tuple" and len(held) == 2 and is_ellipsis(held[1])):
            inner = self.part(held[0], item)
            return inner and self.gathered(name, inner, f"for {item} in {value}")
        if name == "dict" and len(held) == 2:
            key, inner = self.part(held[0], "key"), self.part(held[1], item)
            each = f"{{key: {inner[1]} for key, {item} in {value}.items()}}" if inner else ""
            return key and inner and (f"dict[{key[0]}, {inner[0]}]", each)
        if name != "tuple":
            return None
        parts = [self.part(t, f"{value}[{i}]") for i, t in enumerate(held)]
        met = [part for part in parts if part is not None]
        types, values = listed(met)
        return (f"tuple[{types}]", f"({values},)") if len(met) == len(parts) else None

    def gathered(self, name: str, inner: Part, loop: str) -> Part:
        forms = {
            "list": (f"list[{inner[0]}]", f"[{inner[1]} {loop}]"),
            "set": (f"set[{inner[0]}]", f"{{{inner[1]} {loop}}}"),
            "tuple": (f"tuple[{inner[0]}, ...]", f"tuple([{inner[1]} {loop}])"),
        }
        return forms[name]
