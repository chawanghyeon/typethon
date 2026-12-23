from typethon.codegen.exports import (
    crossing,
    exported,
    exported_names,
    field_types,
    initializer,
    methods,
    signature_types,
)
from typethon.codegen.extension import dataclass_import, dataclass_source, record_sources, refined_header
from typethon.middle.program import Func, Param, ParamKind, Program, shown_params
from typethon.middle.types import ClassT, DictT, ListT, diverges, show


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


def init_signature(func: Func) -> str:
    return f"    def __init__({', '.join(['self', *parameters(func.params)])}) -> None: ..."


def class_stub(prog: Program, t: ClassT) -> str:
    init = initializer(prog, t)
    calls = [*([init_signature(init)] if init else []), *(signature(f, "    ") for f in methods(prog, t))]
    return dataclass_source(prog, t, lambda _: "...", calls)


def exception_stubs(prog: Program) -> list[str]:
    wanted = set(exported_names(prog, list(prog.exceptions)))
    for name in reversed(prog.exceptions):
        if name in wanted and prog.exceptions[name] in prog.exceptions:
            wanted.add(prog.exceptions[name])
    return [f"class {name}({base}): ..." for name, base in prog.exceptions.items() if name in wanted]


def stub_source(prog: Program) -> str:
    funcs = exported(prog)
    reached = crossing(prog, funcs)
    classes = [ClassT(name) for name in prog.class_order if ClassT(name) in reached]
    public = set(exported_names(prog, list(prog.records)))
    records = [n for n, (t, _) in prog.records.items() if n in public or t in reached]
    imports = dataclass_import(prog, classes)
    imports += ["from typing import NamedTuple"] if records else []
    members = [f for t in classes for f in methods(prog, t)]
    imports += ["from typing import NoReturn"] if any(diverges(f.ret) for f in [*funcs, *members]) else []
    imports += refined_header([*reached, *signature_types([*funcs, *members]), *field_types(prog, classes)])
    blocks = ["\n".join(imports)] if imports else []
    if prog.exports is not None:
        blocks.append("__all__ = [" + ", ".join(f'"{name}"' for name in prog.exports) + "]")
    blocks += exception_stubs(prog)
    blocks += [
        source
        for name, source in zip(prog.records, record_sources(prog, lambda _: "..."), strict=True)
        if name in records
    ]
    blocks += [class_stub(prog, t) for t in classes]
    if funcs:
        blocks.append("\n".join(signature(f, "") for f in funcs))
    return "\n\n\n".join(blocks) + "\n"
