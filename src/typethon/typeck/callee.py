import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    CHANGING_COPY,
    Applicability,
    Edit,
    Fix,
    error_at,
    help_only,
    inserted,
    replaced,
    span_of,
)
from typethon.expand.dataclass_tools import check_asdict
from typethon.lowering.file_lowering import PRINT_KEYWORDS, PRINT_SHAPE
from typethon.lowering.key_arguments import NOT_A_KEY
from typethon.lowering.keywords import Hidden, given_twice, keyword_binding, spread_arguments, takes_keywords
from typethon.middle.conversions import CONVERSIONS, REDUCIBLE, shown
from typethon.middle.datetimes import class_of
from typethon.middle.decimals import NATIVE_CALLS
from typethon.middle.fs import is_path_name
from typethon.middle.program import (
    FnDef,
    Func,
    Gather,
    Intrinsic,
    Keyed,
    Param,
    ParamKind,
    RefMode,
    Rewrite,
    Taken,
    Taking,
    Var,
    positional_params,
)
from typethon.middle.special import CONVERTING, method_of
from typethon.middle.typed_keys import SET
from typethon.middle.types import (
    BOOL,
    DECIMAL,
    EXCEPTION,
    FLOAT,
    INT,
    JSONV,
    NONE,
    ORDER_KINDS,
    PRIMS,
    STR,
    ZERO_IS_FALSE,
    AsyncIterT,
    ClassT,
    DictT,
    DynT,
    EnumT,
    Kind,
    ListT,
    Mode,
    NewT,
    OptT,
    Prim,
    SetT,
    TaskT,
    Type,
    VarTupleT,
    copied_items,
    copy_call,
    is_copy,
    lendable_type,
    listed_item,
    member_help,
    ordered,
    printable,
    set_type,
    shared_items,
    show,
    sized,
    temporal,
)
from typethon.syntax.arguments import with_defaults
from typethon.syntax.astutil import (
    generic_name,
    is_none,
    is_place,
    loaded,
    part_of,
    placed,
    source_text,
    write_as,
)
from typethon.syntax.walk import copied, walk
from typethon.typeck.collect import float_fix, is_field_parameter
from typethon.typeck.exception_values import ExceptionValues
from typethon.typeck.files import SPECIAL_CALLS
from typethon.typeck.inferred_params import ParamInference
from typethon.typeck.math_calls import MathCalls
from typethon.typeck.methods import (
    KEYWORD_METHODS,
    METHOD_OWNERS,
    TUPLE_METHODS,
    no_keywords,
)
from typethon.typeck.number_methods import demand
from typethon.typeck.operators import require_value
from typethon.typeck.temporals import Temporals
from typethon.validate.syntax import (
    BUILTINS,
    undefined,
)

SPECIAL_BUILTINS = {
    "isinstance": "instance_call",
    "callable": "callable_call",
    "next": "next_item",
    "anext": "anext_call",
    "pow": "pow_mod",
}
ASYNC_ITERATOR_METHODS = ("aclose", "asend", "athrow")
MODULE_CALLS = {
    "math": "math_call",
    "copy": "deepcopy",
    "bytes": "bytes_static",
    "int": "int_static",
    "float": "float_static",
    "str": "str_static",
}
LOOP_BUILTINS = {"range", "enumerate", "zip", "reversed"}
SIZED_BUILTINS = {"len": (Intrinsic.LEN, INT), "bool": (Intrinsic.NONEMPTY, BOOL)}
REDUCED = {"any": Intrinsic.ANY_OF, "all": Intrinsic.ALL_OF, "min": Intrinsic.MIN_OF, "max": Intrinsic.MAX_OF}
DEFAULTED = {"min": Intrinsic.MIN_OR, "max": Intrinsic.MAX_OR}
REDUCERS = {"sorted", "sum", "any", "all"}
KEYED_TARGETS = {
    "sorted": Intrinsic.SORTED_BY,
    "min": Intrinsic.MIN_BY,
    "max": Intrinsic.MAX_BY,
}
KEYED_INDEXES = {"min": Intrinsic.MIN_AT, "max": Intrinsic.MAX_AT}
HEADER_READS = ("WebHeaders.get", "HttpxHeaders.get", "RequestsHeaders.get")
PRINT_DEFAULTS = {"sep": " ", "end": "\n"}


MODEL_BUILTINS = ("pydantic_dumps", "pydantic_loads")


def qualified_name(callee: Func) -> str:
    name = callee.node.name.replace(CHANGING_COPY, "")
    return f"{callee.owner}.{name}" if callee.owner else name


def packed_tuple(e: ast.Call, extra: list[ast.expr]) -> ast.expr:
    if len(extra) == 1 and isinstance(extra[0], ast.Starred):
        return extra[0].value
    packed = ast.Tuple(list(extra), ast.Load())
    if not extra:
        return placed(packed, e)
    placed(packed, extra[0])
    packed.end_lineno, packed.end_col_offset = extra[-1].end_lineno, extra[-1].end_col_offset
    return packed


def method_owner(t: Type) -> str:
    kinds = {"dict": DictT, "list": ListT, "set": SetT}
    return next((kind for kind, held in kinds.items() if isinstance(t, held)), t.name if isinstance(t, Prim) else "")


def written_method(name: str) -> str:
    if name.startswith(SET):
        return "`update`"
    updated = name.removeprefix("model_with_")
    return f"`{name}`" if updated == name else f"the update of `{updated}`"


class Callee(ParamInference, MathCalls, ExceptionValues, Temporals):
    math: bool
    copy_module: bool
    import_line: int
    generators: dict[ast.GeneratorExp, Gather]
    receivers: set[ast.Call]
    types: dict[ast.expr, Type]

    def args(self, e: ast.Call, expected: list[tuple[Type | None, Mode]], what: str) -> list[Type]:
        given = self.arguments.get(e, e.args)
        self.arity(e, given, len(expected), what)
        return [
            self.typed_argument(a, t, mode, i, what)
            for i, (a, (t, mode)) in enumerate(zip(given, expected, strict=True))
        ]

    def typed_argument(self, a: ast.expr, t: Type | None, mode: Mode, i: int, what: str) -> Type:
        got = self.expr(a, t, mode)
        if t is not None and got != t:
            raise error_at(
                a,
                Code.INVALID_ARGUMENT_TYPE,
                f"argument {i + 1} of {what} must be {show(t)}, got {show(got)}",
                self.value_fix(a, got, t),
            )
        return got

    def value_fix(self, a: ast.expr, got: Type, wanted: Type) -> Fix | None:
        if not isinstance(got, EnumT) or self.enums[got.name].value_type() != wanted:
            return float_fix(a, got, wanted) or self.typed_hint(got, wanted)
        text = f"{source_text(a)}.value"
        return Fix(f"pass its value: `{text}`", Applicability.UNSAFE, (replaced(a, text),))

    def arity(self, e: ast.Call, given: list[ast.expr], count: int | tuple[int, ...], what: str) -> None:
        counts = (count,) if isinstance(count, int) else count
        if len(given) not in counts:
            takes = " or ".join(map(str, counts))
            raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} takes {takes} argument(s), got {len(given)}")

    def bind(self, e: ast.Call, params: list[tuple[str, ast.expr | None]], what: str) -> None:
        names = [name for name, _ in params]
        if len(e.args) > len(names):
            return
        self.bound(e, params, self.keyword_values(e, names, what), what)

    def bound(
        self, e: ast.Call, params: list[tuple[str, ast.expr | None]], given: dict[str, ast.expr], what: str
    ) -> None:
        demand(e, given, (name for name, default in params if default is None), what)
        self.arguments[e] = [
            given[name] if default is None else given.get(name) or self.default_value(default, e)
            for name, default in params
        ]

    def default_value(self, default: ast.expr, at: ast.Call) -> ast.expr:
        made = placed(copied(default), at)
        self.defaulted |= {n for n in walk(made) if isinstance(n, ast.Name)}
        return made

    def keyword_values(
        self, e: ast.Call, names: list[str], what: str, positional: int | None = None
    ) -> dict[str, ast.expr]:
        given = dict(zip(names[:positional], e.args, strict=False))
        for kw in e.keywords:
            if kw.arg is None:
                raise error_at(
                    kw.value,
                    Code.UNSUPPORTED_SYNTAX,
                    "`**` in a call fills only a `**kwargs` parameter, and this one has none",
                )
            if kw.arg not in names:
                raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"{what} has no parameter `{kw.arg}`")
            if kw.arg in given:
                raise given_twice(kw, what)
            given[kw.arg] = kw.value
        return given

    def infer_Starred(self, e: ast.Starred, expected: Type | None, use: Mode) -> Type:
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, "`*` unpacks a tuple only into the `*args` parameter of a function")

    def bind_packed(self, e: ast.Call, params: list[Param], what: str, name: str | None = None) -> None:
        positional = [p.name for p in positional_params(params)]
        packed = next((p.name for p in params if p.kind is ParamKind.PACKED), None)
        extra = e.args[len(positional) :]
        if extra and packed is None:
            raise error_at(
                extra[0],
                Code.INVALID_ARGUMENTS,
                f"{what} takes {len(positional)} positional argument(s), got {len(e.args)}",
                help_only("pass the rest by keyword"),
            )
        if takes_keywords(params):
            given = keyword_binding(e, params, what, name or what.strip("`"), Hidden(self.fresh, self.taken))
        else:
            given = self.keyword_values(e, [p.name for p in params if p.name != packed], what, len(positional))
        if packed is not None:
            given[packed] = packed_tuple(e, extra)
        self.bound(e, [(p.name, p.default) for p in params], given, what)

    def starred_type(self, name: ast.Name) -> Type | None:
        var = self.named_variable(name)
        return None if var is None else var.type

    def call(self, e: ast.Call) -> Type:
        if isinstance(e.func, ast.Name):
            self.require_known(e.func)
            t = self.local_call(e, e.func.id)
            return self.call_name(e, e.func.id) if t is None else t
        if isinstance(e.func, ast.Attribute):
            return self.asyncio_call(e, e.func) if self.is_asyncio(e.func) else self.call_attribute(e, e.func)
        if isinstance(e.func, ast.Subscript) and generic_name(e.func) in self.generic_classes:
            return self.call_named(e, self.class_instance(e.func).name)
        if isinstance(e.func, ast.Call | ast.Subscript):
            return self.call_expression(e)
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, "unsupported call")

    def call_name(self, e: ast.Call, name: str) -> Type:
        assert isinstance(e.func, ast.Name)
        self.not_type_var(e.func)
        hidden = name in BUILTINS and is_field_parameter(name, self.current(), self.classes)
        if name in self.current().vars and not hidden:
            return self.call_object(e, e.func)
        if name in self.funcs or name in self.classes or name in self.record_nodes:
            return self.call_named(e, name)
        if self.names_value(name):
            return self.named_value(e, name)
        if e in self.keyed or name in ("set", "frozenset", "tuple"):
            return self.keyed_call(e, name) if e in self.keyed else getattr(self, f"{name}_of")(e)
        if name in MODEL_BUILTINS or name in SPECIAL_CALLS:
            return self.special_call(e, name) if name in SPECIAL_CALLS else self.model_call(e, name)
        if name in BUILTINS or name in NATIVE_CALLS:
            return self.number_call(e, name) if name in NATIVE_CALLS else self.builtin_call(e, name)
        if self.is_type_call(e):
            raise error_at(
                e,
                Code.INVALID_CALL,
                "`type(x)` is only supported as `type(x).__name__`",
                help_only("compare `type(x).__name__` with a name, or test a class with `isinstance(x, C)`"),
            )
        raise undefined(e.func, name, Code.UNRESOLVED_REFERENCE, f"`{name}` is not defined")

    def call_object(self, e: ast.Call, held: ast.Name) -> Type:
        if self.method_of(self.current().vars[held.id].type, "__call__") is None:
            raise error_at(held, Code.INVALID_CALL, f"`{held.id}` is not a function")
        f = placed(ast.Attribute(held, "__call__", ast.Load()), held)
        e.func = f
        return self.call_attribute(e, f)

    def names_value(self, name: str) -> bool:
        known = name in self.new_types or name in self.enums or class_of(name, self.temporal) is not None
        return known or self.names_exception(name)

    def named_value(self, e: ast.Call, name: str) -> Type:
        if self.names_exception(name):
            return self.new_exception(e, name)
        cls = class_of(name, self.temporal)
        if cls is not None and name not in self.new_types and name not in self.enums:
            return self.temporal_new(e, cls)
        if name in self.new_types and is_path_name(name):
            return self.path_new(e, name)
        t = EnumT(name) if name in self.enums else self.named_type(name)
        assert isinstance(t, EnumT | NewT)
        if name in self.enums and self.enums[name].data:
            raise error_at(
                e,
                Code.INVALID_CALL,
                f"`{name}` has tuple, float or `__init__` values, so a member is looked up by name",
                help_only(f'write `{name}["NAME"]`'),
            )
        no_keywords(e)
        self.args(
            e, [(self.enums[name].value_type() if isinstance(t, EnumT) else PRIMS[t.name], Mode.READ)], f"`{name}`"
        )
        self.calls[e] = t if isinstance(t, EnumT) else Intrinsic(t.name)
        return t

    def call_named(self, e: ast.Call, name: str) -> Type:
        callee = self.funcs.get(name) or (None if e in self.assembled else self.funcs.get(f"{name}.__init__"))
        if e in self.only_read and (callee is None or callee.name == f"{name}.__init__"):
            self.copy_borrowed(e, callee)
        if callee is not None:
            callee = self.for_text(e, callee)
            return self.invoke(e, callee, callee.params, f"`{name}`")
        return self.construct(e, name)

    def construct(self, e: ast.Call, name: str) -> Type:
        if name in self.record_nodes:
            t = self.record_type(name)
            self.bind(e, list(zip(t.names, self.record_defaults[name], strict=True)), f"`{name}`")
            self.args(e, [(ft, Mode.OWN) for ft in t.elems], f"`{name}`")
            self.calls[e] = t
            return t
        if e in self.assembled:
            for a in e.args:
                self.expr(a, None, Mode.OWN)
        else:
            cls = self.classes[name]
            self.bind(e, [(field, cls.defaults.get(field)) for field in cls.fields], f"`{name}`")
            self.args(e, [(t, Mode.OWN) for t in cls.fields.values()], f"`{name}`")
        return self.new_object(e, name)

    def new_object(self, e: ast.Call, name: str) -> Type:
        self.calls[e] = ClassT(name)
        return ClassT(name)

    def model_call(self, e: ast.Call, name: str) -> Type:
        if name == "pydantic_dumps":
            t, *_ = self.args(e, [(None, Mode.READ), (INT, Mode.READ), (INT, Mode.READ)], f"`{name}`")
            check_asdict(e, t, self.classes, self.module.model_names)
            self.calls[e] = Intrinsic.MODEL_DUMPS
            return STR
        text, target = e.args
        self.arguments[e] = [text]
        given = self.only_argument(e, name)
        if given not in (STR, JSONV):
            raise error_at(text, Code.INVALID_ARGUMENT_TYPE, f"`{name}` reads a `str` or an `Any`, not {show(given)}")
        self.calls[e] = Intrinsic.MODEL_LOADS
        return self.resolve(target)

    def builtin_call(self, e: ast.Call, name: str) -> Type:
        if name in LOOP_BUILTINS:
            advice = help_only(f"write `list({source_text(e)})` to hold the items in a list")
            raise error_at(e, Code.INVALID_CALL, f"{name}(...) can only be used in a for loop", advice)
        if name in SPECIAL_BUILTINS:
            return getattr(self, SPECIAL_BUILTINS[name])(e)
        self.calls[e] = Intrinsic(name)
        if name in DEFAULTED and len(e.args) == 1:
            return self.extreme(e, name)
        if name not in ("sorted", "print"):
            no_keywords(e)
        if name in REDUCERS:
            return self.reduce_call(e, name)
        return self.builtin(e, name)

    def pow_mod(self, e: ast.Call) -> Type:
        no_keywords(e)
        if len(e.args) != 3:
            raise error_at(e, Code.INVALID_ARGUMENTS, "`pow` takes two arguments, or three ints with a modulus")
        self.args(e, [(INT, Mode.READ)] * 3, "`pow`")
        self.calls[e] = Intrinsic.POW_MOD
        return INT

    def is_asyncio(self, f: ast.Attribute) -> bool:
        return isinstance(f.value, ast.Name) and f.value.id == "asyncio" and "asyncio" not in self.current().vars

    def call_attribute(self, e: ast.Call, f: ast.Attribute) -> Type:
        if self.is_system(f):
            return self.system_call(e, f)
        if isinstance(f.value, ast.Name) and f.value.id in MODULE_CALLS and f.value.id not in self.current().vars:
            return getattr(self, MODULE_CALLS[f.value.id])(e, f)
        if e in self.keyed:
            return self.keyed_call(e, "sort")
        found = self.class_call(e, f)
        if found is not None:
            return found
        t = self.bound_call(e, f)
        if self.calls.get(e) is not Intrinsic.CALL:
            self.receivers.add(e)
        return t

    def class_call(self, e: ast.Call, f: ast.Attribute) -> Type | None:
        owner = self.temporal_owner(f.value)
        if owner is not None:
            return self.temporal_static(e, f, owner)
        static = self.static_method(f)
        return None if static is None else self.invoke_static(e, f, static)

    def invoke_static(self, e: ast.Call, f: ast.Attribute, callee: Func) -> Type:
        return self.invoke(e, callee, callee.params, f"`{f.attr}`")

    def special_receiver(self, e: ast.Call, f: ast.Attribute, recv: Type) -> Type | None:
        if temporal(recv):
            return self.temporal_method(e, f, recv)
        if isinstance(recv, TaskT):
            return self.task_call(e, f, recv)
        if isinstance(recv, AsyncIterT):
            return self.async_iter_call(e, f, recv)
        if self.stored_function(recv, f.attr):
            return self.call_field(e, f)
        if isinstance(recv, EnumT):
            return self.enum_method(e, f, recv)
        return self.path_method(e, f, recv) if self.is_path(recv) else None

    def fill_update(self, e: ast.Call, f: ast.Attribute, name: str) -> Type:
        given = self.first_owned(e)
        if not isinstance(given, DictT):
            raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, f"`update` takes a dict, got {show(given)}")
        self.fill(name, given)
        return self.bound_call(e, f)

    def fill_partial(self, e: ast.Call, f: ast.Attribute) -> Type | None:
        partial = self.partial_kind(f.value, ast.List)
        if partial is not None and f.attr == "append":
            no_keywords(e)
            self.calls[e] = Intrinsic.APPEND
            return self.fill_list(e, f, partial)
        filling = self.partial_kind(f.value, ast.Dict)
        if filling is not None and f.attr == "update" and len(e.args) == 1 and not e.keywords:
            return self.fill_update(e, f, filling)
        started = self.partial_kind(f.value, ast.Call)
        if started is None or f.attr != "add":
            return None
        no_keywords(e)
        self.calls[e] = Intrinsic.SET_ADD
        (item,) = self.args(e, [(None, Mode.OWN)], "`add`")
        self.fill(started, set_type(item, e.args[0]))
        self.expr(f.value, None, Mode.INOUT)
        return NONE

    def bound_call(self, e: ast.Call, f: ast.Attribute) -> Type:
        filled = self.fill_partial(e, f)
        if filled is not None:
            return filled
        if f.attr in ASYNC_ITERATOR_METHODS:
            self.pinned.add(f.value)
        recv = self.base_type(f.value)
        made = self.typed_method(e, f, recv) or self.special_receiver(e, f, recv)
        if made is not None:
            return made
        callee = self.method_of(recv, f.attr)
        rows = None if callee is None else self.sqlite_rows(e, f, callee, recv)
        if rows is not None:
            return rows
        if callee is not None and callee.decorator == "property":
            raise error_at(
                e,
                Code.INVALID_CALL,
                f"`{f.attr}` is a property",
                Fix("read it without `()`", Applicability.UNSAFE, (replaced(e, source_text(f)),)),
            )
        if callee is not None:
            return self.user_method(e, f, self.for_text(e, self.with_default(e, callee, recv)), recv)
        if f.attr not in KEYWORD_METHODS and not (isinstance(recv, DictT) and f.attr == "update"):
            no_keywords(e)
        t = self.method(e, f, recv)
        if e not in self.calls:
            self.calls[e] = Intrinsic(f.attr)
        return t

    def with_default(self, e: ast.Call, callee: Func, recv: Type) -> Func:
        if callee.name not in HEADER_READS:
            return callee
        given = [*e.args[1:], *(kw.value for kw in e.keywords if kw.arg == "default")]
        var = self.named_variable(given[0]) if given else None
        empty = not given or is_none(given[0]) or (var is not None and isinstance(var.type, OptT))
        return callee if empty else self.method_of(recv, "get_or") or callee

    def deepcopy(self, e: ast.Call, f: ast.Attribute) -> Type:
        if not self.copy_module:
            raise error_at(
                f, Code.MISSING_IMPORT, f"`copy.{f.attr}` is used without `import copy`", self.import_fix("copy")
            )
        if f.attr != "deepcopy":
            raise error_at(
                f,
                Code.UNRESOLVED_IMPORT,
                f"`copy.{f.attr}` is not supported",
                Fix("use `copy.deepcopy`", Applicability.UNSAFE, (replaced(f, "copy.deepcopy"),)),
            )
        (t,) = self.args(e, [(None, Mode.READ)], "`copy.deepcopy`")
        self.require_owned_copy(e, e, e.args[0], t)
        if t == JSONV:
            return self.rewrite_as(e, Rewrite(self.operator_call(e, "own_copy", e.args[0], [], t)[0]))
        self.calls[e] = Intrinsic.DEEPCOPY
        return t

    def static_owner(self, base: ast.expr) -> tuple[str | None, Var | None]:
        if isinstance(base, ast.Subscript) and generic_name(base) in self.generic_classes:
            return self.class_instance(base).name, None
        if not isinstance(base, ast.Name) or self.partial_kind(base, ast.expr) is not None:
            return None, None
        var = self.visible(base)
        if var is not None:
            return (var.type.name if isinstance(var.type, ClassT) else None), var
        return (base.id if base.id in self.classes else None), None

    def static_method(self, f: ast.Attribute) -> Func | None:
        owner, var = self.static_owner(f.value)
        callee = self.funcs.get(f"{owner}.{f.attr}")
        if var is None and owner is not None and (callee is None or callee.receiver):
            raise error_at(
                f, Code.INVALID_CALL, f"`{owner}.{f.attr}` is not a static method", help_only("call it on an instance")
            )
        return callee if callee is not None and not callee.receiver else None

    def getter(self, e: ast.expr, base: Type) -> Func | None:
        found = self.method_of(base, e.attr) if isinstance(e, ast.Attribute) else None
        return found if found is not None and found.decorator == "property" else None

    def user_method(self, e: ast.Call, f: ast.Attribute, callee: Func, recv: Type) -> Type:
        if not callee.receiver and is_place(f.value):
            return self.invoke_static(e, f, callee)
        if not callee.receiver:
            raise error_at(
                f,
                Code.INVALID_CALL,
                f"`{callee.name}` is a static method",
                help_only("call it on the class or on a variable"),
            )
        callee = self.changing_call(e, callee)
        receiver, *params = callee.params
        if isinstance(recv, DynT) and (callee.generator or callee.coroutine or callee.patterns):
            code, why = (
                (Code.INVALID_GENERATOR, "is a generator, and each subclass's override makes its own iterator")
                if callee.generator
                else (Code.INVALID_ASYNC, "is a coroutine, and each subclass's override makes its own frame")
                if callee.coroutine
                else (Code.INVALID_GENERIC, "is generic, and each subclass compiles its own copy for each type")
            )
            raise error_at(
                f,
                code,
                f"`{callee.name}` {why}",
                help_only("call it on the subclass, or narrow the object with `isinstance` first"),
            )
        if isinstance(recv, DynT):
            self.virtual_call(e, f, callee, recv)
        if isinstance(f.value, ast.Call):
            self.temporaries.add(f.value)
        self.receive(f.value, recv, receiver.mode)
        ret = self.invoke(e, callee, params, written_method(f.attr))
        if isinstance(recv, DynT):
            self.calls[e] = FnDef(callee.name, virtual=True)
        return ret

    def method_of(self, t: Type, name: str) -> Func | None:
        if not isinstance(t, ClassT | DynT):
            return None
        return method_of(self.funcs, self.bounds.get(t.name, t.name), name)

    def operator_call(
        self, e: ast.expr, name: str, base: ast.expr, args: list[ast.expr], recv: Type
    ) -> tuple[ast.Call, Type]:
        callee = self.method_of(recv, name)
        assert callee is not None and isinstance(recv, ClassT | DynT)
        if base is not e and span_of(e) in self.lowered.doubled and not self.from_library(callee):
            self.module.modes.computed.add(span_of(e))
        f = part_of(base, name, base)
        call = placed(ast.Call(f, args, []), e)
        write_as(call, e)
        t = self.user_method(call, f, callee, recv)
        self.types[call], self.uses[call] = t, Mode.OWN
        self.receivers.add(call)
        return call, t

    def object_builtin(self, e: ast.Call, name: str, t: ClassT | DynT) -> Type | None:
        if name in SIZED_BUILTINS:
            return self.sized_object(e, name, t)
        return self.converted_object(e, name, t) if name in CONVERTING else None

    def converted_object(self, e: ast.Call, name: str, t: ClassT | DynT) -> Type | None:
        if self.method_of(t, CONVERTING[name]) is None:
            return None
        call, ret = self.operator_call(e, CONVERTING[name], e.args[0], [], t)
        self.rewrites[e] = Rewrite(call)
        return ret

    def sized_object(self, e: ast.Call, name: str, t: ClassT | DynT) -> Type | None:
        wanted = [("__bool__", False), ("__len__", True)] if name == "bool" else [("__len__", True)]
        for method, counted in wanted:
            if self.method_of(t, method) is None:
                continue
            call, ret = self.operator_call(e, method, e.args[0], [], t)
            self.rewrites[e] = Rewrite(call, nonzero=counted and name == "bool", length=counted)
            return BOOL if name == "bool" else ret
        return None

    def passed(self, a: ast.expr, p: Param) -> Mode:
        if p.inferred:
            self.temporaries.add(a)
        return p.mode

    def bind_call(self, e: ast.Call, params: list[Param], what: str, name: str | None = None) -> list[ast.expr]:
        spread_arguments(e, self.starred_type)
        only = set() if takes_keywords(params) else {p.name for p in params if p.only}
        by_name = next((kw for kw in e.keywords if kw.arg in only), None)
        if by_name is not None:
            raise error_at(by_name.value, Code.INVALID_ARGUMENTS, f"{what} takes `{by_name.arg}` by position only")
        if any(p.kind is not ParamKind.POSITIONAL for p in params):
            self.bind_packed(e, params, what, name)
        else:
            self.bind(e, [(p.name, p.default) for p in params], what)
        return self.arguments.get(e, e.args)

    def changing_call(self, e: ast.Call, callee: Func) -> Func:
        site = self.current().name, span_of(e)
        return self.funcs.get(f"{callee.name}{CHANGING_COPY}", callee) if site in self.module.modes.changing else callee

    def invoke(self, e: ast.Call, callee: Func, params: list[Param], what: str) -> Type:
        if callee is not (changing := self.changing_call(e, callee)):
            return self.invoke(e, changing, changing.params, what)
        self.sqlite_params(e, callee)
        if callee.patterns and callee.template is None:
            return self.call_generic(e, callee, params)
        self.bind_call(e, params, what, qualified_name(callee))
        given = self.arguments.get(e, e.args)
        self.learn_arguments(callee, params, given)
        for a, p in zip(given, params, strict=False):
            self.passed(a, p)
        self.args(e, [(p.type, p.mode) for p in params], self.from_calls(callee, params, what))
        return self.called(e, callee)

    def called(self, e: ast.Call, callee: Func) -> Type:
        self.settled(callee, e)
        self.calls[e] = FnDef(callee.name)
        if callee.lends is not RefMode.NEVER and not callee.coroutine:
            self.lookups.add(e)
        if callee.viewing and not callee.coroutine:
            self.borrowed.add(e)
        return callee.ret

    def builtin(self, e: ast.Call, name: str) -> Type:
        if name == "print":
            return self.print_arguments(e)
        intrinsic = Intrinsic(name)
        if len(e.args) == 2 and any(len(key) == 3 and key[0] is intrinsic for key in CONVERSIONS):
            left, right = self.args(e, [(None, Mode.READ), (None, Mode.READ)], f"`{name}`")
            if (intrinsic, left, right) not in CONVERSIONS:
                raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`{name}` does not take {show(left)} and {show(right)}")
            return CONVERSIONS[(intrinsic, left, right)].result
        t = self.only_argument(e, name)
        spoken = self.enum_text(e.args[0], t) if intrinsic is Intrinsic.STR else None
        if spoken is not None:
            e.args[0] = spoken
            return self.builtin(e, name)
        return self.builtin_result(e, name, t)

    def only_argument(self, e: ast.Call, name: str) -> Type:
        [given] = self.args(e, [(None, Mode.READ)], f"`{name}`")
        return given

    def builtin_result(self, e: ast.Call, name: str, t: Type) -> Type:
        intrinsic = Intrinsic(name)
        found = self.object_builtin(e, name, t) if isinstance(t, ClassT | DynT) else self.number_held(e, name, t)
        if found is not None:
            return found
        if (name in SIZED_BUILTINS and sized(t)) or (name == "bool" and t in ZERO_IS_FALSE):
            intrinsic, result = SIZED_BUILTINS[name]
            self.calls[e] = intrinsic
            return result
        if (intrinsic, t) in CONVERSIONS:
            return CONVERSIONS[(intrinsic, t)].result
        if shown(intrinsic, t):
            self.require_shown(
                t, e.args[0], Code.INVALID_ARGUMENT_TYPE, "repr" if intrinsic is Intrinsic.REPR else "str"
            )
            return STR
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`{name}` does not take {show(t)}", member_help(t))

    def print_arguments(self, e: ast.Call) -> Type:
        for k, arg in enumerate(e.args):
            t = self.expr(arg, None, Mode.READ)
            spoken = self.enum_text(arg, t)
            a = arg
            if spoken is not None:
                a = e.args[k] = spoken
                t = self.expr(a, None, Mode.READ)
            if not printable(t) and t != EXCEPTION:
                raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"cannot print {show(t)}")
            self.require_shown(t, a, Code.INVALID_ARGUMENT_TYPE)
        self.print_keywords(e)
        return NONE

    def print_keywords(self, e: ast.Call) -> None:
        names = [kw.arg for kw in e.keywords]
        if len(set(names)) != len(names) or not set(names) <= set(PRINT_KEYWORDS):
            raise error_at(e, Code.INVALID_ARGUMENTS, PRINT_SHAPE)
        if alone := {"file", "flush"} & set(names):
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"`print(..., {min(alone)}=...)` is a statement of its own")
        given = {kw.arg: kw.value for kw in e.keywords}
        separators: list[ast.expr] = []
        for name, value in with_defaults(given, PRINT_DEFAULTS, e).items():
            if self.expr(value, STR, Mode.READ) != STR:
                raise error_at(value, Code.INVALID_ARGUMENT_TYPE, f"`{name}` must be a str")
            separators.append(value)
        self.arguments[e] = [*e.args, *separators]

    def method(self, e: ast.Call, f: ast.Attribute, recv: Type) -> Type:
        name = f.attr
        native = self.native_method(e, f, name, recv)
        if native is not None:
            return native
        if isinstance(recv, VarTupleT) and name not in TUPLE_METHODS:
            raise error_at(
                f,
                Code.UNRESOLVED_ATTRIBUTE,
                f"a tuple has no method `{name}`, as it cannot be changed",
                help_only(f"annotate list[{show(recv.elem)}] to change it in place, or build a new tuple"),
            )
        owner = method_owner(recv)
        if owner in ("file", "bfile", "bytes") or name in METHOD_OWNERS.get(owner, ()):
            return getattr(self, f"{owner}_method")(e, f, name, recv)
        if name == "copy":
            self.receive(f.value, recv, Mode.READ)
            self.require_owned_copy(f, e, f.value, recv)
            self.check_shallow_copy(e, f, recv)
            self.args(e, [], "`copy`")
            return recv
        owners = [kind for kind, names in METHOD_OWNERS.items() if name in names]
        if name in ("format", "format_map") and recv == STR:
            raise error_at(
                f,
                Code.INVALID_FORMAT,
                f"`{name}` takes a literal template, which typethon checks when it compiles",
                help_only(f"write the template where `{name}` is called, or write an f-string"),
            )
        if name == "decode" and recv == STR:
            advice = help_only('open the file with `open(path, "rb")` to read bytes')
            raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, "a str has no method `decode`, which reads bytes", advice)
        if not owners:
            if isinstance(recv, OptT):
                require_value(recv, f.value)
            raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"unknown method `{name}`")
        raise error_at(
            f, Code.UNRESOLVED_ATTRIBUTE, f"`{name}` needs a {' or '.join(owners)}, got {show(recv)}", member_help(recv)
        )

    def reduce_call(self, e: ast.Call, name: str) -> Type:
        if not e.args or len(e.args) > (2 if name == "sum" else 1):
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes one list or generator")
        mode = Gather.LIST if name == "sorted" else Gather(name)
        if isinstance(e.args[0], ast.GeneratorExp):
            self.generators[e.args[0]] = mode
        given = self.expr(e.args[0], None, Mode.READ)
        if not isinstance(given, ListT) and not isinstance(e.args[0], ast.GeneratorExp):
            given = self.expr(self.looped(e, given, mode), None, Mode.READ)
        if name == "sorted":
            assert isinstance(given, ListT)
            self.sort_order(e, given, "sorted", [e.args[0]])
            return copied_items(ListT(given.elem), e, "`sorted`")
        listed = not isinstance(e.args[0], ast.GeneratorExp)
        item = listed_item(given, listed)
        if name == "sum":
            return self.sum_start(e, item)
        self.reduced_item(e, name, item)
        if listed:
            self.calls[e] = REDUCED[name]
        return BOOL if name in ("any", "all") else item

    def extreme(self, e: ast.Call, name: str) -> Type:
        for kw in e.keywords:
            if kw.arg != "default":
                raise error_at(
                    kw.value, Code.INVALID_ARGUMENTS, f"`{name}` takes only the `key` or the `default` keyword"
                )
        elem = self.reduce_call(e, name)
        for kw in e.keywords:
            if self.expr(kw.value, elem, Mode.OWN) != elem:
                raise error_at(
                    kw.value,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"the default of `{name}` must be {show(elem)}, the type of its items",
                )
            self.calls[e] = DEFAULTED[name]
            self.arguments[e] = [e.args[0], kw.value]
        return elem

    def sum_start(self, e: ast.Call, elem: Type) -> Type:
        self.reduced_item(e, "sum", elem)
        if len(e.args) == 2 and self.expr(e.args[1], elem, Mode.READ) != elem:
            raise error_at(e.args[1], Code.INVALID_ARGUMENT_TYPE, f"the start of this sum must be {show(elem)}")
        if len(e.args) == 1 and elem in (FLOAT, DECIMAL):
            start = "0.0" if elem == FLOAT else "Decimal(0)"
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                f"a {show(elem)} sum needs a start, like `sum(xs, {start})`; CPython gives the int 0 for no items",
            )
        return elem

    def reduced_item(self, node: ast.AST, name: str, t: Type) -> None:
        allowed = REDUCIBLE[name]
        if t not in allowed:
            raise error_at(
                node,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{name}` takes {' or '.join(map(show, allowed))} items, got {show(t)}",
            )

    def sort_order(self, e: ast.Call, items: Type, what: str, operands: list[ast.expr]) -> None:
        by_user = isinstance(items, ListT) and self.orders_by_user(items.elem)
        if not isinstance(items, ListT) or not (ordered(items.elem) or by_user):
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{what}` orders items that are {ORDER_KINDS}, and objects of a class with `__lt__`; "
                f"got {show(items)}",
            )
        self.arguments[e] = [*operands, self.sort_keywords(e, what)]

    def orders_by_user(self, t: Type) -> bool:
        return isinstance(t, ClassT) and self.method_of(t, "__lt__") is not None

    def sort_keywords(self, e: ast.Call, what: str) -> ast.expr:
        allowed = ("key", "reverse") if what in ("sort", "sorted") else ("key",)
        reverse: ast.expr = placed(ast.Constant(False), e)
        for kw in e.keywords:
            if kw.arg not in allowed:
                names = " and ".join(f"`{a}`" for a in allowed)
                raise error_at(
                    kw.value,
                    Code.INVALID_ARGUMENTS,
                    f"`{what}` takes only the {names} keyword{'s' * (len(allowed) > 1)}",
                )
            if kw.arg == "reverse":
                reverse = kw.value
            elif e not in self.keyed:
                raise error_at(kw.value, Code.INVALID_ARGUMENT_TYPE, NOT_A_KEY)
        t = self.expr(reverse, BOOL, Mode.READ)
        if t != BOOL:
            raise error_at(reverse, Code.INVALID_ARGUMENT_TYPE, f"`reverse` must be a bool, got {show(t)}")
        return reverse

    def keyed_call(self, e: ast.Call, name: str) -> Type:
        keyed = self.keyed[e]
        reverse = self.sort_keywords(e, name)
        hidden = self.hidden_list(e, name, keyed.hidden)
        keys = self.expr(keyed.keys, None, Mode.READ)
        assert isinstance(keys, ListT)
        if not ordered(keys.elem):
            raise error_at(
                keyed.keys,
                Code.INVALID_ARGUMENT_TYPE,
                f"a key must give {ORDER_KINDS}; got {show(keys.elem)}",
            )
        if isinstance(e.func, ast.Attribute):
            return self.sort_by(e, e.func.value, [keyed.keys, e.func.value, reverse])
        if hidden is None:
            return self.keyed_index(e, name, keyed.keys)
        items = self.types[hidden]
        assert isinstance(items, ListT)
        self.calls[e] = KEYED_TARGETS[name]
        self.arguments[e] = [keyed.keys, hidden, reverse][: 3 if name == "sorted" else 2]
        return items if name == "sorted" else items.elem

    def hidden_list(self, e: ast.Call, name: str, hidden: tuple[str, ast.expr] | None) -> ast.Name | None:
        if hidden is None:
            return None
        local, source = hidden
        copying = name == "sorted" and self.is_variable_place(source)
        lending = name == "sorted" and e in self.viewable
        if lending and isinstance(source, ast.ListComp):
            self.viewable.add(source)
        t = self.expr(source, None, Mode.READ if copying else Mode.OWN)
        if not isinstance(t, ListT):
            source = placed(self.listed_over(source, t, name), source)
            self.keyed[e] = Keyed(self.keyed[e].keys, (local, source))
            t, copying = self.expr(source, None, Mode.OWN), False
        assert isinstance(t, ListT)
        kind = self.sorted_view(e, source, t) if lending else Kind.LOCAL
        if copying and kind is Kind.LOCAL:
            copied_items(t, e, "`sorted`")
        self.define_local(local, t, source_text(source), kind)
        listed = loaded(local, source)
        self.expr(listed, None, Mode.OWN)
        return listed

    def sorted_view(self, e: ast.Call, source: ast.expr, t: ListT) -> Kind:
        gathered = self.gathers_lent(source)
        placed_items = self.is_variable_place(source) and type(t) is ListT and lendable_type(t.elem)
        if not (gathered or (placed_items and shared_items(t))):
            return Kind.LOCAL
        self.lent_items.add(e)
        return Kind.GATHER

    def listed_over(self, source: ast.expr, t: Type, name: str) -> ast.ListComp:
        how = Taking.LISTS if name == "sorted" else Taking.HANDS_OUT
        item, loop = self.over(source, t, f"`{name}`", Taken(source, name, source_text(source), how))
        return placed(ast.ListComp(item, [loop]), source)

    def sort_by(self, e: ast.Call, receiver: ast.expr, arguments: list[ast.expr]) -> Type:
        self.listed(receiver, "sort", self.expr(receiver, None, Mode.INOUT))
        self.calls[e] = Intrinsic.SORT_BY
        self.arguments[e] = arguments
        return NONE

    def keyed_index(self, e: ast.Call, name: str, keys: ast.ListComp) -> Type:
        source = keys.generators[0].iter
        if not self.loopable(self.types[source]):
            self.listed(source, name, self.types[source])
        self.calls[e] = KEYED_INDEXES[name]
        self.arguments[e] = [keys]
        return INT

    def listed(self, source: ast.expr, name: str, t: Type) -> ListT:
        if not isinstance(t, ListT):
            raise error_at(source, Code.INVALID_ARGUMENT_TYPE, f"`{name}` with a key takes a list, got {show(t)}")
        return t

    def import_fix(self, module: str) -> Fix:
        return Fix(f"add `import {module}`", Applicability.SAFE, (inserted(self.import_line, f"import {module}\n"),))

    def require_owned_copy(self, node: ast.AST, call: ast.Call, value: ast.expr, t: Type) -> None:
        if is_copy(t):
            text = source_text(value)
            fix = Fix(f"use `{text}` itself", Applicability.UNSAFE, (replaced(call, text),))
            raise error_at(node, Code.INVALID_COPY, f"{show(t)} values are copied automatically", fix)

    def copy_fix(self, call: ast.expr, hint: str) -> Fix:
        edits = (replaced(call, hint),)
        return Fix(
            f"use `{hint}`", Applicability.UNSAFE, self.with_copy_module(edits) if hint.startswith("copy.") else edits
        )

    def with_copy_module(self, edits: tuple[Edit, ...]) -> tuple[Edit, ...]:
        return edits if self.copy_module else edits + self.import_fix("copy").edits

    def check_shallow_copy(self, call: ast.Call, f: ast.Attribute, t: Type) -> None:
        fix = self.copy_fix(call, copy_call(t, source_text(f.value)))
        if t == STR:
            raise error_at(f, Code.INVALID_COPY, "a str has no `.copy()` in CPython", fix)
        if not isinstance(t, ListT | DictT | SetT):
            raise error_at(f, Code.INVALID_COPY, f"{show(t)} has no `.copy()` in CPython", fix)
        if shared_items(t):
            raise error_at(f, Code.SHARED_REFERENCE, f"`.copy()` copies only the outer {show(t)} in CPython", fix)

    def base_type(self, base: ast.expr) -> Type:
        t = self.variable_place(base)
        return self.expr(base, None, Mode.READ) if t is None else t

    def receive(self, base: ast.expr, recv: Type, use: Mode) -> None:
        if use is Mode.INOUT or self.is_variable_place(base):
            self.expr(base, None, use)
        elif use is Mode.OWN:
            self.uses[base] = use
