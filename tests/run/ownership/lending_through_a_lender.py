import copy
from dataclasses import dataclass, field

from typethon import borrow


@dataclass
class Value:
    text: str = ""
    items: list["Value"] = field(default_factory=list)
    members: dict[str, "Value"] = field(default_factory=dict)


@dataclass
class Record:
    fields: dict[str, Value] = field(default_factory=dict)


def descend(value: Value, parts: list[str], start: int) -> borrow[Value | None]:
    if start == len(parts):
        return value
    part = parts[start]
    if part in value.members:
        return descend(value.members[part], parts, start + 1)
    if part.isdigit() and int(part) < len(value.items):
        return descend(value.items[int(part)], parts, start + 1)
    return None


def find_field(record: Record, name: str, parts: list[str]) -> borrow[Value | None]:
    if name in record.fields:
        return record.fields[name]
    if parts[0] in record.fields:
        return descend(record.fields[parts[0]], parts, 1)
    return None


def field_value(record: Record, name: str) -> Value:
    found = find_field(record, name, name.split("."))
    if found is None:
        return Value("none")
    return copy.deepcopy(found)


def main() -> None:
    inner = Value("inner", [Value("first"), Value("second")])
    record = Record({"a": Value("outer", [], {"b": inner}), "a.x": Value("dotted")})
    for name in ["a", "a.b", "a.b.1", "a.x", "a.b.7", "z"]:
        print(name, field_value(record, name).text)
    shared = find_field(record, "a.b.0", ["a", "b", "0"])
    print(shared is not None and shared.text == "first")


if __name__ == "__main__":
    main()
