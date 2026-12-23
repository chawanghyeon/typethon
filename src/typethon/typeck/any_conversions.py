import ast
from collections.abc import Callable

from typethon.diagnostics.errors import Code, CompileError, InternalError, span_of
from typethon.middle.program import DerivedFn
from typethon.middle.types import (
    BYTES,
    FROM_ANY,
    JSON_VALUE,
    JSONV,
    NONE,
    STR,
    TO_ANY,
    TO_ANY_OBJECTS,
    ClassT,
    CoroT,
    DictT,
    EnumT,
    IterT,
    ListT,
    Mode,
    OpaqueT,
    SetT,
    Type,
    json_native,
    json_shaped,
    present,
)
from typethon.syntax.astutil import parsed_at
from typethon.typeck.choices import Again
from typethon.typeck.context import CheckContext

MIXED = (Code.MISMATCHED_TYPES, Code.OPTIONAL_VALUE, Code.MISSING_ANNOTATION)
JSON_DISPLAYS: dict[type, Type] = {ast.Dict: DictT(STR, JSONV), ast.List: ListT(JSONV)}


class AnyConversions(CheckContext):
    def written_type(self, text: str, at: ast.expr) -> Type:
        return self.resolve(parsed_at(text, at), allow_none=True)

    def result_of(self, name: str, at: ast.expr) -> Type:
        func = self.funcs.get(name)
        if func is None:
            raise InternalError(f"the compiler named `{name}`, which is no function")
        self.settled(func, at)
        if isinstance(func.ret, IterT):
            return func.ret.item
        return func.ret.result if isinstance(func.ret, CoroT) else func.ret

    def freeze(self, e: ast.expr) -> None:
        self.only_read.add(e)
        if isinstance(e, ast.IfExp):
            self.freeze(e.body)
            self.freeze(e.orelse)

    def json_objects(self, t: Type) -> bool:
        return JSON_VALUE in self.classes and json_shaped(t, self.record_names())

    def alone(self, t: Type) -> bool:
        if isinstance(t, EnumT):
            enum = self.enums[t.name]
            return not (enum.mixin or enum.prints_value)
        if isinstance(t, ClassT):
            return t != JSONV and not self.classes[t.name].typed and not t.name.startswith("_")
        return t == BYTES or isinstance(t, SetT | OpaqueT) or self.distinct_of(t) is not None

    def loosened(self, e: ast.expr) -> bool:
        return span_of(e) in self.choices.loose - self.choices.strict

    def loosen(self, e: ast.expr) -> None:
        made, span = self.choices, span_of(e)
        if JSON_VALUE not in self.classes or span in made.strict:
            return
        (made.strict if span in made.loose else made.loose).add(span)
        raise Again()

    def mixed_display(self, e: ast.expr, infer: Callable[[Type | None], Type]) -> Type:
        loose = self.loosened(e)
        try:
            return infer(JSON_DISPLAYS[type(e)] if loose else None)
        except CompileError as error:
            if loose or any(d.code in MIXED for d in error.diagnostics):
                self.loosen(e)
            raise

    def json_hint(self, e: ast.expr, expected: Type | None) -> Type | None:
        return JSON_DISPLAYS.get(type(e), expected) if present(expected) == JSONV else expected

    def json_conversion(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
        if expected is None or use is Mode.INOUT or t == expected or JSON_VALUE not in self.classes:
            return None
        if t == JSONV and present(expected) == JSONV:
            return None
        records = self.record_names()
        if present(expected) == JSONV:
            return self.json_written(e, t, expected, records)
        if t == JSONV and e not in self.hinted and json_shaped(expected, records):
            return self.any_conversion(e, FROM_ANY, expected)
        return None

    def record_names(self) -> set[str]:
        return {name for name, c in self.classes.items() if c.dataclass and not c.typed}

    def json_written(self, e: ast.expr, t: Type, expected: Type, records: set[str]) -> Type | None:
        nothing = t == NONE and isinstance(e, ast.Constant) and expected == JSONV
        objects = not (nothing or json_native(t))
        if objects and not json_shaped(t, records):
            return None
        return self.any_conversion(e, TO_ANY_OBJECTS if objects else TO_ANY, expected)

    def any_conversion(self, e: ast.expr, conversion: str, target: Type) -> Type:
        runs = self.libraries.derived[conversion].runs
        self.json_calls[e], self.value_reads[e] = DerivedFn(conversion, runs=runs), target
        return target
