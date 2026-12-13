from typethon.c_types import c_function, ctype, mangle
from typethon.mir import Body
from typethon.program import Program
from typethon.types import NONE, ClosureT, FnT, Type, is_copy


def argument_type(t: Type) -> str:
    return ctype(t) if is_copy(t) else ctype(t) + " *"


def returned(t: Type) -> str:
    return "void" if t == NONE else ctype(t)


def thunk_name(t: ClosureT) -> str:
    return "tt_thunk_" + mangle(t)


def captured_types(prog: Program, t: ClosureT) -> list[Type]:
    params = prog.funcs[t.func].params
    return [p.type for p in params[: len(params) - len(t.sig.params)]]


def header_def(t: FnT) -> str:
    params = ", ".join([f"{ctype(t)} *", *map(argument_type, t.params)])
    return f"struct {ctype(t)} {{ {returned(t.ret)} (*call)({params}); }};"


def closure_def(prog: Program, t: ClosureT) -> str:
    fields = "".join(f" {argument_type(c)} c{i};" for i, c in enumerate(captured_types(prog, t)))
    return f"struct {ctype(t)} {{ {ctype(t.sig)} head;{fields} }};"


def thunk(prog: Program, t: ClosureT) -> str:
    captured = len(captured_types(prog, t))
    params = ", ".join([f"{ctype(t.sig)} *self", *(f"{argument_type(p)} a{i}" for i, p in enumerate(t.sig.params))])
    args = ", ".join([*(f"c->c{i}" for i in range(captured)), *(f"a{i}" for i in range(len(t.sig.params)))])
    call = f"{c_function(t.func)}({args})"
    opened = f"{ctype(t)} *c = ({ctype(t)} *)self; " if captured else "(void)self; "
    body = f"{call};" if t.sig.ret == NONE else f"return {call};"
    return f"static {returned(t.sig.ret)} {thunk_name(t)}({params}) {{ {opened}{body} }}"


def closure_value(t: ClosureT, values: str) -> str:
    return f"(({ctype(t)}){{{{{thunk_name(t)}}}{', ' if values else ''}{values}}})"


def function_types(bodies: list[Body]) -> tuple[list[FnT], list[ClosureT]]:
    found = dict.fromkeys(decl.ty for body in bodies for decl in body.locals)
    closures = [t for t in found if isinstance(t, ClosureT)]
    headers = dict.fromkeys([*(t for t in found if isinstance(t, FnT)), *(c.sig for c in closures)])
    return list(headers), closures


def function_structs(prog: Program, bodies: list[Body]) -> tuple[list[Type], list[str]]:
    headers, closures = function_types(bodies)
    return [*headers, *closures], [*map(header_def, headers), *(closure_def(prog, t) for t in closures)]


def thunks(prog: Program, bodies: list[Body]) -> list[str]:
    return [thunk(prog, t) for t in function_types(bodies)[1]]
