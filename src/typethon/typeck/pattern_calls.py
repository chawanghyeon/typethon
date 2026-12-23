import ast

from typethon.middle.program import Func, FunctionValue
from typethon.middle.types import BoxFnT, ClassT, ClosureT, FnT
from typethon.syntax.astutil import keyword_values
from typethon.typeck.method_values import MethodValues

TEXT_FORMS = {
    "$re_compiled": ("$re_compiled_text", 0, "pattern"),
    "$re_subn_f": ("$re_subn_s", 1, "repl"),
    "RePattern.sub": ("RePattern.sub_text", 0, "repl"),
    "RePattern.subn": ("RePattern.subn_text", 0, "repl"),
}


class PatternCalls(MethodValues):
    def for_text(self, e: ast.Call, callee: Func) -> Func:
        if callee.name not in TEXT_FORMS:
            return callee
        name, position, parameter = TEXT_FORMS[callee.name]
        given = e.args[position] if len(e.args) > position else keyword_values(e).get(parameter)
        form = self.funcs.get(name)
        return callee if form is None or given is None or not self.is_text(given) else form

    def is_text(self, e: ast.expr) -> bool:
        if isinstance(e, FunctionValue) or self.plan_of(e) is not None:
            return False
        return not isinstance(self.base_type(e), ClassT | FnT | BoxFnT | ClosureT)
