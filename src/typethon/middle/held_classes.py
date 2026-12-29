from collections.abc import Mapping

from typethon.middle.types import ClassT, OptT, Type, UnionT, embedded


def held_classes(t: Type) -> list[tuple[str, bool]]:
    if isinstance(t, ClassT):
        return [(t.name, False)]
    if isinstance(t, OptT) and isinstance(t.inner, ClassT):
        return [(t.inner.name, True)]
    if isinstance(t, UnionT):
        inside = [(m.name, True) for m in t.members if isinstance(m, ClassT)]
        return inside + [edge for m in t.members if not isinstance(m, ClassT) for edge in held_classes(m)]
    return [edge for part in embedded(t) for edge in held_classes(part)]


def boxed_classes(fields: Mapping[str, Mapping[str, Type]]) -> set[str]:
    edges = {name: [e for t in held.values() for e in held_classes(t)] for name, held in fields.items()}

    def reaches(start: str) -> set[str]:
        seen: set[str] = set()
        work = [target for target, _ in edges[start]]
        while work:
            name = work.pop()
            if name not in seen:
                seen.add(name)
                work += [target for target, _ in edges[name]]
        return seen

    return {name for name in fields if name in reaches(name)}
