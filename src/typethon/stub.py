from typethon.extension import crossing, dataclass_source, exported, exported_names, methods
from typethon.program import Func, Program
from typethon.types import NONE, ClassT, show


def signature(func: Func, indent: str) -> str:
    params = ["self"] if func.receiver else []
    params += [f"{p.name}: {show(p.type)}{'' if p.default is None else ' = ...'}" for p in func.params[len(params) :]]
    ret = "None" if func.ret == NONE else show(func.ret)
    decorator = f"{indent}@{func.decorator}\n" if func.decorator else ""
    return f"{decorator}{indent}def {func.name.rpartition('.')[2]}({', '.join(params)}) -> {ret}: ..."


def class_stub(prog: Program, t: ClassT) -> str:
    return dataclass_source(prog, t, lambda _: "...", [signature(f, "    ") for f in methods(prog, t)])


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
    blocks = ["from dataclasses import dataclass"] if classes else []
    if prog.exports is not None:
        blocks.append("__all__ = [" + ", ".join(f'"{name}"' for name in prog.exports) + "]")
    blocks += exception_stubs(prog)
    blocks += [class_stub(prog, t) for t in classes]
    if funcs:
        blocks.append("\n".join(signature(f, "") for f in funcs))
    return "\n\n\n".join(blocks) + "\n"
