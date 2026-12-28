import ast
import builtins
from collections.abc import Container, Mapping

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only

ONE_LAYOUT = help_only(
    "list a class before the classes it extends, and name at most one builtin exception with values of its own, as "
    "`OSError` and `ImportError` have"
)
ONE_OWNER = help_only("extend one of them, and name the other class where this one is caught: `except (A, B):`")


class StandIns:
    def __init__(self, bases: Mapping[str, tuple[str, ...]]) -> None:
        self.bases = bases
        self.made: dict[str, type] = {}

    def of(self, name: str) -> type:
        builtin = getattr(builtins, name, None)
        if isinstance(builtin, type):
            return builtin
        if name not in self.made:
            self.made[name] = type(name, tuple(map(self.of, self.bases[name])), {})
        return self.made[name]

    def buildable(self, name: str) -> bool:
        try:
            self.of(name)
        except TypeError:
            return False
        return True


def check_exception_bases(node: ast.ClassDef, bases: list[str], stand_ins: StandIns, holding: Container[str]) -> None:
    first, *others = bases
    if not stand_ins.buildable(node.name):
        shown = ", ".join(bases)
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, f"CPython cannot build a class of `{shown}`", ONE_LAYOUT)
    made = stand_ins.of(node.name)
    if issubclass(made, KeyError) and made.__str__ is not KeyError.__str__:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            f"CPython shows the message of `{node.name}` without the quotes that `KeyError` puts around it, because "
            "another base decides the text",
            help_only("name `KeyError` before the other exceptions, or leave it out"),
        )
    held = next((name for name in others if name in holding), None)
    if held is None:
        return
    if first in holding:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            f"`{first}` and `{held}` each have fields or methods or stand in an annotation, and an exception class "
            "extends one such class",
            ONE_OWNER,
        )
    order = ", ".join([held, first, *(name for name in others if name != held)])
    raise error_at(
        node,
        Code.INVALID_CLASS_DEFINITION,
        f"`{held}` has fields or methods, or stands in an annotation, so it is the first base of `{node.name}`",
        help_only(f"write `class {node.name}({order})`"),
    )


def check_shown_key(
    node: ast.ClassDef, bases: list[str], keyed: Container[str], told: Container[str], holding: Container[str]
) -> None:
    first, *others = bases
    key = next((name for name in others if name in keyed), None)
    if key is None or first in keyed or first in told or first not in holding:
        return
    raise error_at(
        node,
        Code.INVALID_CLASS_DEFINITION,
        f"`{node.name}` shows its message in quotes, as `{key}` does, and `{first}.__init__` makes it without them",
        help_only(f"leave `{key}` out, and catch `{node.name}` by its own name"),
    )
