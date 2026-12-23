import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.conversions import CONVERSIONS
from typethon.middle.decimals import DIGIT_CALLS, METHODS, NAMESPACES, ROUNDING
from typethon.middle.program import Intrinsic
from typethon.middle.types import DECIMAL, INT, STR, UUID, Mode, Type, show
from typethon.syntax.astutil import placed
from typethon.typeck.methods import Methods, no_keywords


class DecimalCalls(Methods):
    receivers: set[ast.Call]

    def number_call(self, e: ast.Call, name: str) -> Type:
        what = f"`{name}`"
        if name == "uuid4":
            no_keywords(e)
            self.args(e, [], what)
            self.calls[e] = Intrinsic.UUID4
            return UUID
        if name == "uuid5":
            return self.uuid5(e)
        if name in DIGIT_CALLS:
            no_keywords(e)
            self.args(e, [(DECIMAL, Mode.READ)], what)
            self.calls[e] = DIGIT_CALLS[name]
            return INT
        no_keywords(e)
        (t,) = self.args(e, [(None, Mode.READ)], what)
        intrinsic = Intrinsic.DECIMAL if name == "Decimal" else Intrinsic.UUID
        if (intrinsic, t) not in CONVERSIONS:
            taken = "a str, int, float or Decimal" if name == "Decimal" else "a str"
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`{name}` takes {taken}, got {show(t)}")
        self.calls[e] = intrinsic
        return CONVERSIONS[(intrinsic, t)].result

    def uuid5(self, e: ast.Call) -> Type:
        no_keywords(e)
        if len(e.args) != 2:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`uuid5` takes 2 argument(s), got {len(e.args)}")
        first = e.args[0]
        if isinstance(first, ast.Name) and first.id in NAMESPACES and first.id not in self.current().vars:
            self.arguments[e] = [placed(ast.Constant(NAMESPACES[first.id]), first), e.args[1]]
            self.args(e, [(INT, Mode.READ), (STR, Mode.READ)], "`uuid5`")
            self.calls[e] = Intrinsic.UUID5_NAMESPACE
        else:
            self.args(e, [(UUID, Mode.READ), (STR, Mode.READ)], "`uuid5`")
            self.calls[e] = Intrinsic.UUID5
        return UUID

    def native_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type | None:
        if recv != DECIMAL or (name not in METHODS and name != "quantize"):
            return None
        self.receive(f.value, recv, Mode.READ)
        self.receivers.add(e)
        if name == "quantize":
            return self.quantize(e)
        intrinsic, result = METHODS[name]
        no_keywords(e)
        self.args(e, [], f"`{name}`")
        self.calls[e] = intrinsic
        return result

    def quantize(self, e: ast.Call) -> Type:
        given = self.keyword_values(e, ["exp", "rounding"], "`quantize`", 2)
        if "exp" not in given:
            raise error_at(e, Code.INVALID_ARGUMENTS, "`quantize` is missing argument `exp`")
        mode = given.get("rounding")
        code = 0
        if mode is not None:
            if not isinstance(mode, ast.Name) or mode.id not in ROUNDING or mode.id in self.current().vars:
                raise error_at(
                    mode,
                    Code.INVALID_ARGUMENTS,
                    "`rounding` must be one of the `ROUND_` names of the decimal module, written out",
                    help_only("for example `rounding=ROUND_HALF_UP`"),
                )
            code = ROUNDING[mode.id]
        self.arguments[e] = [given["exp"], placed(ast.Constant(code), e)]
        self.args(e, [(DECIMAL, Mode.READ), (INT, Mode.READ)], "`quantize`")
        self.calls[e] = Intrinsic.QUANTIZE
        return DECIMAL

    def uuid_attribute(self, e: ast.Attribute) -> Type:
        if e.attr != "hex":
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"a UUID has `hex`, not `{e.attr}`")
        self.expr(e.value, None, Mode.READ)
        return STR
