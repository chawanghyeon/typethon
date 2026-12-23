from collections.abc import Iterable
from dataclasses import dataclass

from typethon.libraries.json.crossing import ModelField
from typethon.libraries.pydantic.json_schema import Definitions, SchemaBook
from typethon.middle.types import ClassT, DynT, EnumT, NamedT, Type, components

Flat = dict[str, Type]


@dataclass(frozen=True)
class Asked:
    info: ModelField
    mode: str
    alone: bool = True


def add_flat(t: Type, named: Definitions, found: Flat) -> None:
    if isinstance(t, EnumT):
        found.setdefault(t.name, t)
    elif isinstance(t, ClassT | DynT):
        model = named.models.get(t.name)
        if model is None or model.dataclass or t.name in found:
            return
        found[t.name] = t
        for info in model.fields:
            add_flat(info.type, named, found)
    elif not isinstance(t, NamedT):
        for part in components(t):
            add_flat(part, named, found)


def refer_models(asked: Iterable[Asked], book: SchemaBook) -> None:
    fields = list(asked)
    settled = {a.info.type for a in fields if a.alone}
    for a in fields:
        if a.alone:
            book.mention(a.info, a.mode)
    for mode in dict.fromkeys(a.mode for a in fields):
        found: Flat = {}
        for a in fields:
            if a.mode == mode:
                add_flat(a.info.type, book.named, found)
        for name, t in found.items():
            if t not in settled:
                book.refer(name, book.shown_mode(t, mode))
