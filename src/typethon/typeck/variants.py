import ast

from typethon.middle.library import Libraries
from typethon.middle.program import Func, FunctionValue
from typethon.middle.types import BoxFnT, ClassT, ClosureT, FnT, OptT
from typethon.syntax.astutil import keyword_values
from typethon.typeck.method_values import MethodValues
from typethon.validate.class_shape import is_none


class Variants(MethodValues):
    libraries: Libraries

    def variant(self, e: ast.Call, callee: Func) -> Func:
        found = self.libraries.variants.get(callee.name)
        if found is None:
            return callee
        given = e.args[found.position] if len(e.args) > found.position else keyword_values(e).get(found.parameter)
        if given is None or not (self.is_text(given) if found.text else self.is_value(given)):
            return callee
        return self.funcs.get(found.name, callee)

    def is_text(self, e: ast.expr) -> bool:
        if isinstance(e, FunctionValue) or self.plan_of(e) is not None:
            return False
        return not isinstance(self.base_type(e), ClassT | FnT | BoxFnT | ClosureT)

    def is_value(self, e: ast.expr) -> bool:
        var = self.named_variable(e)
        return not is_none(e) and (var is None or not isinstance(var.type, OptT))
