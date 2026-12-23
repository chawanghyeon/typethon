import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.program import InstanceOf, Intrinsic, NewException
from typethon.middle.special import family, generated_from_fields, runs_user_code
from typethon.middle.types import (
    BOOL,
    EXCEPTION,
    EXCEPTIONS,
    EXIT_CODE,
    INT,
    NONE,
    STR,
    BoxFnT,
    ClassT,
    DynT,
    Kind,
    ListT,
    Mode,
    OptT,
    Type,
    VarTupleT,
    ancestors,
    components,
    show,
)
from typethon.syntax.astutil import is_none, source_text, starred
from typethon.typeck.decimal_check import DecimalCalls
from typethon.typeck.methods import no_keywords

KEY_TYPES = (INT, BOOL, STR)
ATTRIBUTES: dict[str, Type] = {
    "args": VarTupleT(STR),
    "__notes__": ListT(STR),
    "__cause__": OptT(EXCEPTION),
    "__context__": OptT(EXCEPTION),
    "__suppress_context__": BOOL,
    "errno": OptT(INT),
    "strerror": OptT(STR),
    "filename": OptT(STR),
    "code": EXIT_CODE,
}
OS_ATTRIBUTES = ("errno", "strerror", "filename")


class ExceptionValues(DecimalCalls):
    def start_exceptions(self) -> None:
        self.handed: set[str] = set()
        self.noted: dict[str, ast.Call] = {}
        self.causes: dict[ast.Raise, ast.expr | None] = {}

    def read(self, e: ast.expr) -> Type:
        return self.expr(e, None, Mode.READ)

    def names_exception(self, name: str) -> bool:
        taken = name in self.current().vars or name in self.funcs
        return not taken and (name in EXCEPTIONS or name in self.exceptions)

    def new_exception(self, e: ast.Call, name: str) -> Type:
        no_keywords(e)
        if starred(e.args) or len(e.args) > 1:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes at most one argument, the message")
        for given in e.args:
            keyed = "KeyError" in ancestors(name, self.exceptions)
            if self.expr(given, None if keyed else STR, Mode.READ) not in (KEY_TYPES if keyed else (STR,)):
                what = f"a `{name}` made here holds an int, bool or str" if keyed else "an exception message is a str"
                raise error_at(given, Code.INVALID_ARGUMENT_TYPE, what)
        self.calls[e] = NewException(name)
        return EXCEPTION

    def native_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type | None:
        if recv != EXCEPTION:
            return super().native_method(e, f, name, recv)
        if name != "add_note":
            raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"an exception has the method `add_note`, not `{name}`")
        no_keywords(e)
        target = f.value
        key = self.bindings.key(target) if isinstance(target, ast.Name) else None
        if key is None or key not in self.bindings.handlers.values():
            raise error_at(
                e,
                Code.UNSUPPORTED_SYNTAX,
                "`add_note` is accepted on the name an `except ... as` gives, where no other name holds the exception",
                help_only("add the note there, or make a new exception with the note in its message"),
            )
        self.noted[key] = e
        self.receive(target, recv, Mode.INOUT)
        self.receivers.add(e)
        self.args(e, [(STR, Mode.READ)], "`add_note`")
        self.calls[e] = Intrinsic.ADD_NOTE
        return NONE

    def exception_object(self, e: ast.Attribute, base: Type) -> bool:
        return (
            isinstance(base, ClassT)
            and base.name in self.module.thrown.bases
            and e.attr in ATTRIBUTES
            and e.attr != "code"
            and (e.attr not in OS_ATTRIBUTES or "OSError" in ancestors(base.name, self.exceptions))
            and e.attr not in self.classes[base.name].fields
            and self.method_of(base, e.attr) is None
        )

    def many_arguments(self, name: str) -> bool:
        line = ancestors(name, self.exceptions)
        return "UnicodeError" in line or ("OSError" in line[1:] and "TimeoutError" not in line)

    def caught_as(self, value: ast.expr) -> tuple[str, ...]:
        handler = self.bindings.caught_by(value)
        return () if handler is None else self.catches.get(handler, ())

    def reject_args(self, e: ast.Attribute, base: Type) -> None:
        caught = self.caught_as(e.value)
        known = isinstance(base, ClassT)
        if isinstance(base, ClassT):
            caught = (base.name,)
        if known or (caught and all(self.many_arguments(name) for name in caught)):
            raise error_at(
                e,
                Code.UNRESOLVED_ATTRIBUTE,
                f"`args` of `{caught[0]}` is not one text in CPython, and typethon keeps only the message",
                help_only(f"read `str({source_text(e.value)})`, the whole message"),
            )

    def never_exits(self, e: ast.Attribute) -> bool:
        caught = self.caught_as(e.value)
        return bool(caught) and not any("SystemExit" in ancestors(name, self.exceptions) for name in caught)

    def exception_attribute(self, e: ast.Attribute, base: Type) -> Type:
        found = ATTRIBUTES.get(e.attr)
        if found is None or (e.attr == "code" and self.never_exits(e)):
            raise error_at(
                e,
                Code.UNRESOLVED_ATTRIBUTE,
                "an exception has `args`, `__notes__`, `__cause__`, `__context__` and `__suppress_context__`, an "
                "`OSError` has `errno`, `strerror` and `filename`, and a `SystemExit` has `code`; "
                f"this one has no `{e.attr}`",
            )
        if e.attr == "args":
            self.reject_args(e, base)
        self.expr(e.value, EXCEPTION, Mode.READ)
        return found

    def exception_conversion(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
        if expected != EXCEPTION or use is Mode.INOUT or not isinstance(t, ClassT):
            return None
        if t.name not in self.module.thrown.bases:
            return None
        fresh = isinstance(e, ast.Call) and e not in self.lookups
        given = use is Mode.OWN and (self.names_owner(e) or self.finalized(t))
        made = Intrinsic.EXC_MADE if fresh or given else Intrinsic.EXC_OF
        self.json_calls[e] = Intrinsic.EXC_HELD if self.caught_object(e) else made
        self.value_reads[e] = EXCEPTION
        return EXCEPTION

    def names_owner(self, e: ast.expr) -> bool:
        var = self.named_variable(e)
        return var is not None and var.kind in (Kind.LOCAL, Kind.OWN)

    def finalized(self, t: Type) -> bool:
        return runs_user_code(self.funcs, self.classes, t, ("__del__",))

    def kept_cause(self, cause: ast.expr) -> None:
        copied = self.json_calls.get(cause) is Intrinsic.EXC_OF and cause not in self.lookups
        if copied and self.finalized(self.types[cause]):
            self.json_calls[cause] = Intrinsic.EXC_MADE

    def exception_test(self, e: ast.Call, tested: ast.Name) -> bool:
        if e.keywords or len(e.args) != 2 or not self.names_exception(tested.id):
            return False
        if self.read(e.args[0]) != EXCEPTION:
            return False
        self.calls[e] = InstanceOf(tested.id)
        return True

    def reject_exception_compare(self, e: ast.Compare, t: Type) -> None:
        if t == EXCEPTION:
            raise error_at(
                e,
                Code.UNSUPPORTED_OPERATOR,
                f"exceptions compare by identity in CPython, and {show(t)} values here are copies",
                help_only("compare `type(e).__name__` or `str(e)`"),
            )
        if not is_none(e.left) and not is_none(e.comparators[0]) and self.compares_exceptions(t):
            raise error_at(
                e,
                Code.UNSUPPORTED_OPERATOR,
                f"exceptions compare by identity in CPython, and those that {show(t)} values hold are copies here",
                help_only("compare `str(e)` of each, or leave the field out with `field(compare=False)`"),
            )

    def compares_exceptions(self, t: Type) -> bool:
        work, seen = [t], set[str]()
        while work:
            t = work.pop()
            if t == EXCEPTION:
                return True
            work += [] if isinstance(t, BoxFnT) else components(t)
            names = family(self.classes, t) if isinstance(t, ClassT | DynT) else []
            for name in [n for n in names if n not in seen and generated_from_fields(self.funcs, n, "eq")]:
                seen.add(name)
                held = self.classes[name]
                work += [held.fields[f] for f in held.fields if held.dataclass and f not in held.uncompared]
        return False
