from collections.abc import Container

from typethon.middle.types import (
    BOOL,
    INT,
    STR,
    DictT,
    ListT,
    NewT,
    OptT,
    TupleT,
    Type,
    UnionT,
    components,
    json_native,
    json_shaped,
    members_of,
    present,
)


def json_key(t: Type) -> bool:
    held = members_of(present(t) or t)
    return all(m in (STR, INT, BOOL) and not (isinstance(m, NewT) and m.twin is not None) for m in held)


def json_written_as(t: Type, records: Container[str]) -> bool:
    if isinstance(t, DictT):
        return json_key(t.key) and json_written_as(t.value, records)
    if isinstance(t, ListT | OptT | TupleT | UnionT):
        return all(json_written_as(part, records) for part in components(t))
    return json_native(t) or json_shaped(t, records)
