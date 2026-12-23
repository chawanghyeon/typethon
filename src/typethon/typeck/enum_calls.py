import ast

from typethon.middle.types import EnumT, Type
from typethon.syntax.astutil import called, written_call
from typethon.typeck.context import CheckContext


class EnumCalls(CheckContext):
    def enum_property(self, e: ast.Attribute, base: EnumT) -> Type | None:
        made = self.enums[base.name].tools.properties.get(e.attr)
        return None if made is None else self.rewritten_call(e, called(made, [e.value], e))

    def enum_method(self, e: ast.Call, f: ast.Attribute, recv: EnumT) -> Type | None:
        made = self.enums[recv.name].tools.methods.get(f.attr)
        return None if made is None else self.called_instead(e, self.funcs[made], [f.value, *e.args], f"`{f.attr}`")

    def enum_text(self, a: ast.expr, t: Type) -> ast.Call | None:
        made = self.enums[t.name].tools.text if isinstance(t, EnumT) else ""
        return written_call(made, [a], a) if made else None
