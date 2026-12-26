from typethon.codegen.exports import (
    Crossing,
    ThrownClass,
    exported,
    exported_names,
    field_types,
    initializer,
    made_outside,
    methods,
    named_outside,
    special_methods,
    written_params,
)
from typethon.codegen.extension import (
    class_body,
    dataclass_import,
    dataclass_source,
    outside_imports,
    record_sources,
)
from typethon.codegen.python_values import refined_header
from typethon.middle.program import Func, Param, ParamKind, Program, shown_params
from typethon.middle.special import RETURNS_SELF
from typethon.middle.types import ClassT, DictT, IterT, ListT, Type, diverges, show

EXIT = "self, exc_type: object, exc_value: object, traceback: object"


def parameter(p: Param) -> str:
    if p.kind is ParamKind.PACKED:
        assert isinstance(p.type, ListT)
        return f"{p.name}: {show(p.type.elem)}"
    if p.kind is ParamKind.KWARGS:
        assert isinstance(p.type, DictT)
        return f"{p.name}: {show(p.type.value)}"
    return f"{p.name}: {show(p.type)}{'' if p.default is None else ' = ...'}"


def parameters(params: list[Param]) -> list[str]:
    return shown_params(params, parameter)


def signature(func: Func, indent: str) -> str:
    params = ["self"] if func.receiver else []
    params += parameters(func.params[len(params) :])
    ret = show(func.ret)
    decorator = f"{indent}@{func.decorator}\n" if func.decorator else ""
    return f"{decorator}{indent}def {func.name.rpartition('.')[2]}({', '.join(params)}) -> {ret}: ..."


def special_signature(func: Func) -> str:
    owner, _, name = func.name.rpartition(".")
    if name in ("__eq__", "__ne__"):
        return f"    def {name}(self, other: object) -> bool: ..."
    if name == "__exit__":
        return f"    def __exit__({EXIT}) -> None: ..."
    if RETURNS_SELF in vars(func.node):
        return f"    def {name}({', '.join(['self', *parameters(func.params[1:])])}) -> {owner}: ..."
    return signature(func, "    ")


def init_signature(func: Func) -> str:
    return f"    def __init__({', '.join(['self', *parameters(written_params(func))])}) -> None: ..."


def calls(init: Func | None, special: list[Func], plain: list[Func]) -> list[str]:
    first = [init_signature(init)] if init else []
    return [*first, *map(special_signature, special), *(signature(f, "    ") for f in plain)]


def class_stub(prog: Program, t: ClassT) -> str:
    special = list(special_methods(prog, t).values())
    return dataclass_source(prog, t, lambda _: "...", calls(initializer(prog, t), special, methods(prog, t)))


def exception_body(thrown: ThrownClass) -> list[str]:
    fields = [f"    {name}: {show(t)}" for name, t in thrown.fields.items()]
    special = [f for f in thrown.methods if f.name.rpartition(".")[2].startswith("__")]
    plain = [f for f in thrown.methods if f not in special]
    return class_body(fields, calls(thrown.init, special, plain))


def shown_exceptions(prog: Program) -> list[str]:
    wanted = set(exported_names(prog, list(prog.exceptions)))
    for name in reversed(prog.exceptions):
        base = prog.exceptions[name]
        if name in wanted and base in prog.exceptions and made_outside(prog, base) is None:
            wanted.add(base)
    return [name for name in prog.exceptions if name in wanted]


def shown_base(prog: Program, name: str) -> str:
    source = made_outside(prog, prog.exceptions[name])
    return prog.exceptions[name] if source is None else ".".join(source)


def base_imports(prog: Program) -> list[str]:
    found = [made_outside(prog, prog.exceptions[name]) for name in shown_exceptions(prog)]
    return sorted({f"import {source[0]}" for source in found if source is not None})


def exception_stubs(prog: Program, thrown: dict[str, ThrownClass]) -> list[str]:
    bodies = {name: exception_body(thrown[name]) if name in thrown else [] for name in shown_exceptions(prog)}
    return [
        "\n".join([f"class {name}({shown_base(prog, name)}):{'' if body else ' ...'}", *body])
        for name, body in bodies.items()
    ]


def shown_thrown(prog: Program, crossing: Crossing) -> list[ThrownClass]:
    return [crossing.thrown[name] for name in shown_exceptions(prog) if name in crossing.thrown]


def imports(prog: Program, crossing: Crossing, called: list[Func], records: list[str]) -> list[str]:
    fields = [t for thrown in shown_thrown(prog, crossing) for t in thrown.fields.values()]
    iterators = [f.ret for f in called if isinstance(f.ret, IterT)]
    items = [part for t in iterators for part in (t.item, t.result)]
    taken: list[Type] = [*(p.type for f in called for p in f.params), *(f.ret for f in called), *items]
    held = [t for t, _ in prog.constants.values()]
    lines = [
        *base_imports(prog),
        *outside_imports(crossing.types, crossing.twins, iterators),
        *dataclass_import(prog, crossing.classes),
        *(["from typing import NamedTuple"] if records else []),
        *(["from typing import NoReturn"] if any(diverges(f.ret) for f in called) else []),
        *refined_header([*crossing.types, *taken, *field_types(prog, crossing.classes), *fields, *held]),
    ]
    return list(dict.fromkeys(lines))


def reached_functions(prog: Program, crossing: Crossing, classes: list[ClassT]) -> list[Func]:
    of_classes = [f for t in classes for f in [*methods(prog, t), *special_methods(prog, t).values()]]
    thrown = shown_thrown(prog, crossing)
    built = [t.init for t in thrown if t.init is not None]
    return [*of_classes, *built, *(f for t in thrown for f in t.methods)]


def stub_source(prog: Program) -> str:
    funcs = exported(prog)
    crossing = Crossing(prog, funcs)
    classes = [ClassT(name) for name in prog.class_order if ClassT(name) in crossing.classes]
    public = set(exported_names(prog, list(prog.records)))
    records = [n for n, (t, _) in prog.records.items() if n in public or t in crossing.types]
    header = imports(prog, crossing, [*funcs, *reached_functions(prog, crossing, classes)], records)
    blocks = ["\n".join(header)] if header else []
    if prog.exports is not None:
        blocks.append("__all__ = [" + ", ".join(f'"{name}"' for name in prog.exports) + "]")
    if prog.constants:
        blocks.append("\n".join(f"{name}: {show(t)}" for name, (t, _) in prog.constants.items()))
    blocks += exception_stubs(prog, crossing.thrown)
    blocks += [
        source
        for name, source in zip(prog.records, record_sources(prog, lambda _: "..."), strict=True)
        if name in records
    ]
    blocks += [class_stub(prog, t) for t in classes]
    if funcs:
        blocks.append("\n".join(signature(f, "") for f in funcs))
    return named_outside("\n\n\n".join(blocks) + "\n", crossing.types)
