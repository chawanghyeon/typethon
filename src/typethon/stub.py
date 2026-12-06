from typethon.extension import crossing, exported, exported_names, methods
from typethon.program import Func, Program
from typethon.types import NONE, ClassT, show


def signature(func: Func, indent: str) -> str:
    params = ["self"] if func.owner is not None else []
    params += [f"{p.name}: {show(p.type)}{'' if p.default is None else ' = ...'}" for p in func.params[len(params) :]]
    ret = "None" if func.ret == NONE else show(func.ret)
    return f"{indent}def {func.name.rpartition('.')[2]}({', '.join(params)}) -> {ret}: ..."


def class_stub(prog: Program, t: ClassT) -> str:
    cls = prog.classes[t.name]
    fields = [f"    {n}: {show(ft)}{' = ...' if n in cls.defaults else ''}" for n, ft in cls.fields.items()]
    calls = [signature(f, "    ") for f in methods(prog, t)]
    body = [*fields, *([""] if fields and calls else []), *calls] or ["    pass"]
    return "\n".join(["@dataclass", f"class {t.name}:", *body])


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
