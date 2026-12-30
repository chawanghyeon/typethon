import re
from dataclasses import dataclass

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
    setters,
    special_methods,
    told_apart,
    written_params,
)
from typethon.codegen.extension import (
    Spelling,
    class_body,
    dataclass_import,
    dataclass_source,
    record_source,
)
from typethon.codegen.python_annotations import outside_imports
from typethon.codegen.python_values import refined_header
from typethon.middle.function_names import python_method
from typethon.middle.program import Func, Param, ParamKind, Program, shown_params
from typethon.middle.special import CLASS_CONSTANT, MANAGES, RETURNS_SELF, SETTER
from typethon.middle.types import ClassT, DictT, IterT, ListT, Mode, Type, diverges, show

EXIT = "self, exc_type: object, exc_value: object, traceback: object"
WRITTEN = Spelling(lambda _: "...")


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


def copied(p: Param) -> bool:
    return p.mode is Mode.OWN and p.kind not in (ParamKind.PACKED, ParamKind.KWARGS) and told_apart(p.type)


def declared(head: str, params: list[Param], indent: str) -> str:
    names = [f"`{p.name}`" for p in params if copied(p)]
    if not names:
        return f"{indent}{head}: ..."
    told = " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))
    return f'{indent}{head}:\n{indent}    """Takes a copy of {told}: later changes to one do not show in the other."""'


def signature(func: Func, indent: str) -> str:
    if CLASS_CONSTANT in vars(func.node):
        return f"{indent}{func.name.rpartition('.')[2]}: ClassVar[{show(func.ret)}]"
    params = ["self"] if func.receiver else []
    params += parameters(func.params[len(params) :])
    managed = vars(func.node).get(MANAGES)
    ret = "Iterator[None]" if managed is False else show(func.returned if func.coroutine else func.ret)
    decorator = f"{indent}@{func.decorator}\n" if func.decorator else "" if managed is None else "@contextmanager\n"
    head = f"{'async ' if func.coroutine else ''}def {python_method(func.name)}({', '.join(params)}) -> {ret}"
    return decorator + declared(head, func.params, indent)


def special_signature(func: Func) -> str:
    owner, _, name = func.name.rpartition(".")
    if name in ("__eq__", "__ne__"):
        return f"    def {name}(self, other: object) -> bool: ..."
    if name == "__exit__":
        return f"    def __exit__({EXIT}) -> {show(func.ret)}: ..."
    if RETURNS_SELF in vars(func.node):
        head = f"def {name}({', '.join(['self', *parameters(func.params[1:])])}) -> {owner}"
        return declared(head, func.params, "    ")
    return signature(func, "    ")


def init_signature(func: Func) -> str:
    params = written_params(func)
    return declared(f"def __init__({', '.join(['self', *parameters(params)])}) -> None", params, "    ")


def setter_signature(func: Func) -> str:
    name, params = func.name.rpartition(SETTER)[2], func.params[1:]
    head = f"def {name}({', '.join(['self', *parameters(params)])}) -> None"
    return f"    @{name}.setter\n{declared(head, params, '    ')}"


def plain_signatures(plain: list[Func], assigned: dict[str, Func]) -> list[str]:
    each = [(signature(f, "    "), assigned.get(f.name.rpartition(".")[2])) for f in plain]
    return [text for shown, put in each for text in (shown, *([setter_signature(put)] if put else []))]


def calls(init: Func | None, special: list[Func], plain: list[str]) -> list[str]:
    first = [init_signature(init)] if init else []
    return [*first, *map(special_signature, special), *plain]


def class_stub(prog: Program, t: ClassT) -> str:
    special = list(special_methods(prog, t).values())
    plain = plain_signatures(methods(prog, t), setters(prog, t))
    return dataclass_source(prog, t, WRITTEN, calls(initializer(prog, t), special, plain))


def exception_body(thrown: ThrownClass) -> list[str]:
    fields = [f"    {name}: {show(t)}" for name, t in thrown.fields.items()]
    special = [f for f in thrown.methods if f.name.rpartition(".")[2].startswith("__")]
    plain = [f for f in thrown.methods if f not in special]
    return class_body(fields, calls(thrown.init, special, plain_signatures(plain, thrown.setters)))


def shown_exceptions(prog: Program) -> list[str]:
    wanted = set(exported_names(prog, list(prog.exceptions)))
    for name in reversed(prog.exceptions):
        bases = prog.exceptions.bases_of(name) if name in wanted else ()
        wanted |= {base for base in bases if base in prog.exceptions and made_outside(prog, base) is None}
    return [name for name in prog.exceptions if name in wanted]


def shown_bases(prog: Program, name: str) -> str:
    bases = prog.exceptions.bases_of(name)
    return ", ".join(".".join(made_outside(prog, base) or (base,)) for base in bases)


def base_imports(prog: Program, shown: list[str]) -> list[str]:
    found = [made_outside(prog, base) for name in shown for base in prog.exceptions.bases_of(name)]
    return sorted({f"import {source[0]}" for source in found if source is not None})


def exception_stubs(prog: Program, thrown: dict[str, ThrownClass], shown: list[str]) -> list[str]:
    bodies = {name: exception_body(thrown[name]) if name in thrown else [] for name in shown}
    return [
        "\n".join([f"class {name}({shown_bases(prog, name)}):{'' if body else ' ...'}", *body])
        for name, body in bodies.items()
    ]


@dataclass(frozen=True)
class Shown:
    funcs: list[Func]
    classes: list[ClassT]
    records: list[str]
    exceptions: list[str]

    def thrown(self, crossing: Crossing) -> list[ThrownClass]:
        return [crossing.thrown[name] for name in self.exceptions if name in crossing.thrown]


def shown_in(prog: Program, crossing: Crossing, away: frozenset[str]) -> Shown:
    public = set(exported_names(prog, list(prog.records)))
    return Shown(
        exported(prog),
        [ClassT(name) for name in prog.class_order if ClassT(name) in crossing.classes and name not in away],
        [n for n, (t, _) in prog.records.items() if (n in public or t in crossing.types) and n not in away],
        [name for name in shown_exceptions(prog) if name not in away],
    )


def imports(prog: Program, crossing: Crossing, shown: Shown) -> list[str]:
    called = [*shown.funcs, *reached_functions(prog, crossing, shown)]
    fields = [t for thrown in shown.thrown(crossing) for t in thrown.fields.values()]
    iterators = [f.ret for f in called if isinstance(f.ret, IterT)]
    items = [part for t in iterators for part in (t.item, t.result)]
    taken: list[Type] = [*(p.type for f in called for p in f.params), *(f.ret for f in called), *items]
    held = [t for t, _ in prog.constants.values()]
    lines = [
        *base_imports(prog, shown.exceptions),
        *outside_imports(crossing.types, crossing.twins, iterators),
        *dataclass_import(prog, shown.classes),
        *(["from contextlib import contextmanager"] if any(MANAGES in vars(f.node) for f in shown.funcs) else []),
        *(["from typing import NamedTuple"] if shown.records else []),
        *(["from typing import Any"] if prog.held_by_python else []),
        *(["from typing import ClassVar"] if any(CLASS_CONSTANT in vars(f.node) for f in called) else []),
        *(["from typing import NoReturn"] if any(diverges(f.ret) for f in called) else []),
        *refined_header([*crossing.types, *taken, *field_types(prog, shown.classes), *fields, *held]),
    ]
    return list(dict.fromkeys(lines))


def reached_functions(prog: Program, crossing: Crossing, shown: Shown) -> list[Func]:
    of_classes = [f for t in shown.classes for f in [*methods(prog, t), *special_methods(prog, t).values()]]
    thrown = shown.thrown(crossing)
    built = [t.init for t in thrown if t.init is not None]
    return [*of_classes, *built, *(f for t in thrown for f in t.methods)]


def listing(names: list[str]) -> str:
    return "__all__ = [" + ", ".join(f'"{name}"' for name in names) + "]"


def stub_source(prog: Program, away: frozenset[str] = frozenset(), listed: list[str] | None = None) -> str:
    crossing = Crossing(prog, exported(prog))
    shown = shown_in(prog, crossing, away)
    header = imports(prog, crossing, shown)
    blocks = ["\n".join(header)] if header else []
    if prog.exports is not None:
        blocks.append(listing(prog.exports if listed is None else listed))
    if prog.constants:
        blocks.append("\n".join(f"{name}: {show(t)}" for name, (t, _) in prog.constants.items()))
    if prog.held_by_python:
        blocks.append("\n".join(f"{name}: Any" for name in prog.held_by_python))
    blocks += exception_stubs(prog, crossing.thrown, shown.exceptions)
    blocks += [record_source(prog, name, WRITTEN) for name in prog.records if name in shown.records]
    blocks += [class_stub(prog, t) for t in shown.classes]
    if shown.funcs:
        blocks.append("\n".join(signature(f, "") for f in shown.funcs))
    text = re.sub(r'(?<="""\n)(?= *(?:def|@))', "\n", "\n\n\n".join(blocks) + "\n")
    return named_outside(text, crossing.types)
