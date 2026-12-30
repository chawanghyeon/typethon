import ast
from collections.abc import Iterable
from dataclasses import dataclass
from typing import cast

from typethon.libraries.re.regex_compile import Item, Regex, subpattern
from typethon.syntax.expressions import int_literal

REPEATS = ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT")
NEVER: frozenset[int] = frozenset()


@dataclass(frozen=True)
class Groups:
    count: int | None
    certain: frozenset[int]
    places: dict[str, int]
    named: bool

    def place(self, text: str | bytes | None, key: ast.expr) -> int | None:
        return int_literal(key) if text is None else self.places.get(text) if isinstance(text, str) else None

    @property
    def all_certain(self) -> bool:
        return self.count is not None and len(self.certain) == self.count


def certain_groups(items: Iterable[Item]) -> frozenset[int]:
    return NEVER.union(*(groups_of(op.name, argument) for op, argument in list(items)))


def groups_of(name: str, argument: object) -> frozenset[int]:
    if name == "SUBPATTERN":
        group, _, _, body = subpattern(argument)
        return certain_groups(body) | ({group} if group else NEVER)
    if name in REPEATS:
        least, _, repeated = cast(tuple[int, object, Iterable[Item]], argument)
        return certain_groups(repeated) if least > 0 else NEVER
    if name == "ATOMIC_GROUP":
        return certain_groups(cast(Iterable[Item], argument))
    if name == "ASSERT":
        _, ahead = cast(tuple[object, Iterable[Item]], argument)
        return certain_groups(ahead)
    return NEVER


def shared_groups(regexes: list[Regex], certain: list[frozenset[int]]) -> Groups:
    counts = {r.groups for r in regexes}
    places = dict(enumerate(regexes[0].names))
    agreed = {name: k for k, name in places.items() if name and all(name in r.names[k : k + 1] for r in regexes)}
    named = all(k in sure for r, sure in zip(regexes, certain, strict=True) for k, name in enumerate(r.names) if name)
    return Groups(counts.pop() if len(counts) == 1 else None, frozenset.intersection(*certain), agreed, named)
