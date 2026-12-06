from pathlib import Path

from native import both, build_extension, reported, run_importing

CLASSES = """from dataclasses import dataclass


@dataclass
class Item:
    name: str
    count: int = 1


@dataclass
class Shelf:
    label: str
    items: list[Item]
    spot: tuple[int, float] = (0, 0.5)
    note: str | None = None


@dataclass
class _Hidden:
    x: int


@dataclass
class Empty:
    pass
"""

CLASS_CALLS = """import mod

a = mod.Item("apple", 3)
b = mod.Item(name="pear")
print(a, b, a.name, a.count, b.count, mod.Empty())
a.count += 2
print(a.count, a == mod.Item("apple", 5), a != b, a == 1, a == a, mod.Empty() == mod.Empty())
s = mod.Shelf("A", [a, b], note="x")
print(s)
print(s.items[1].name, s.spot, s.note)
s.label = "B"
s.items = [mod.Item("plum")]
s.note = None
s.spot = (2, 3.5)
print(s, repr(s.label), mod.Item.__hash__)
print(type(a).__name__, type(a).__module__, type(a).__qualname__)
"""

BAD_CLASS_CALLS = [
    "mod.Item()",
    "mod.Item('a', 1, 2)",
    "mod.Item('a', name='b')",
    "mod.Item('a', x=1)",
    "mod.Shelf()",
    "hash(mod.Item('a'))",
    "mod.Item('a') < mod.Item('b')",
]

TYPED_CLASS_CALLS = [
    "mod.Item(3)",
    "mod.Item('a', count='b')",
    "mod.Shelf('A', [mod.Item('a'), 1])",
    "mod.Shelf('A', [], (1, 'x'))",
    "setattr(mod.Item('a'), 'count', 'x')",
    "setattr(mod.Shelf('A', []), 'items', [None])",
    "delattr(mod.Item('a'), 'count')",
    "setattr(mod.Item('a'), 'other', 1)",
    "mod._Hidden",
]


def test_a_class_becomes_a_python_type_that_builds_compares_and_shows_like_the_dataclass(tmp_path: Path) -> None:
    got, want = both(tmp_path, CLASSES, CLASS_CALLS)
    assert got == want


def test_a_wrong_constructor_call_raises_what_the_dataclass_raises(tmp_path: Path) -> None:
    got, want = both(tmp_path, CLASSES, reported(BAD_CLASS_CALLS))
    assert got == want


def test_a_field_of_the_wrong_type_raises_type_error_naming_where_it_is(tmp_path: Path) -> None:
    build_extension(CLASSES, tmp_path)
    got = run_importing(reported(TYPED_CLASS_CALLS), tmp_path)
    assert got.stdout.splitlines() == [
        "TypeError Item.__init__() argument 'name' must be str, not int",
        "TypeError Item.__init__() argument 'count' must be int, not str",
        "TypeError Shelf.__init__() argument 'items' item 1 must be Item, not int",
        "TypeError Shelf.__init__() argument 'spot' item 1 must be float, not str",
        "TypeError Item.count must be int, not str",
        "TypeError Shelf.items item 0 must be Item, not NoneType",
        "TypeError can't delete attribute",
        "AttributeError 'Item' object has no attribute 'other'",
        "AttributeError module 'mod' has no attribute '_Hidden'",
    ]


def test_a_field_read_from_python_is_a_copy(tmp_path: Path) -> None:
    build_extension(CLASSES, tmp_path)
    caller = "import mod\n\ns = mod.Shelf('A', [mod.Item('a')])\ns.items[0].count = 9\ns.items.append(mod.Item('b'))\n"
    got = run_importing(caller + "print(s)\n", tmp_path)
    assert got.stdout == "Shelf(label='A', items=[Item(name='a', count=1)], spot=(0, 0.5), note=None)\n"


def test_all_lists_the_classes_python_can_build(tmp_path: Path) -> None:
    module = CLASSES + '\n\n__all__ = ["Shelf"]\n'
    build_extension(module, tmp_path)
    caller = reported(["mod.Item('a')"]) + "print(mod.Shelf('A', []))\n"
    got = run_importing(caller, tmp_path)
    assert got.stdout == (
        "AttributeError module 'mod' has no attribute 'Item'\nShelf(label='A', items=[], spot=(0, 0.5), note=None)\n"
    )
