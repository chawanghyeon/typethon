from collections.abc import Callable
from typing import Protocol, Self

from typethon import inout, own

__all__ = []

CLASS_MADE = """
def tt_record(name, title, how, members, kinds):
    from collections import namedtuple
    made = namedtuple(name, list(kinds), defaults=[part for _, part in members], module=__name__)
    made.__qualname__ = title
    made.__annotations__ = made.__new__.__annotations__ = kinds
    return made

def tt_enum(name, title, how, members, kinds):
    import enum
    *mixed, base = how.split()
    more = {"type": {"int": int, "str": str, "float": float, "bytes": bytes}[mixed[0]]} if mixed else {}
    return getattr(enum, base)(name, members, module=__name__, qualname=title, **more)

def tt_class(own, lines, parts):
    name, title, how, *about = lines
    home, known = globals(), own.setdefault("tt_known", {})
    body, kinds, reads, writes, members, data = {}, {}, {}, {}, [], None
    made, hides = None, False
    def same(part):
        def call(self, other):
            return part(self, other) if type(other) is made else NotImplemented
        return call
    bases = []
    for line, part in zip(about, parts):
        kind, word, *rest = line.split(" ", 2)
        if kind in ("method", "value"):
            body[word] = part
        elif kind == "same":
            body[word] = same(part)
        elif kind == "free":
            body[word] = staticmethod(part)
        elif kind == "read":
            reads[word] = part
        elif kind == "write":
            writes[word] = part
        elif kind in ("abstract", "hidden"):
            from abc import abstractmethod
            hides, left = True, abstractmethod(lambda self, *args, **more: None)
            body[word] = property(left) if kind == "hidden" else left
        elif kind == "base":
            bases.append(part)
        elif kind == "member":
            members.append((word, part))
        elif kind == "data":
            data = word == "frozen"
        elif kind == "field":
            try:
                kinds[word] = eval(rest[0], home, known)
            except NameError:
                from typing import ForwardRef
                kinds[word] = ForwardRef(rest[0])
    if "__eq__" in body:
        body.setdefault("__hash__", None)
    parts = {word: property(part, writes.get(word)) for word, part in reads.items()}
    if how == "class":
        body |= {word: part for word, part in parts.items() if word not in kinds}
        if hides:
            body["__init__"] = lambda self, *args, **more: None
        slots = () if bases else ("__weakref__",)
        head = {"__slots__": slots, "__module__": __name__, "__qualname__": title}
        maker = type
        if hides:
            from abc import ABCMeta as maker
        own["tt_making"] = True
        made = maker(name, tuple(bases) or (own["tt_base"],), head | body | ({"__annotations__": kinds} if kinds else {}))
        own["tt_making"], body = False, {}
    elif how == "error":
        made = type(name, tuple(bases), {"__module__": __name__, "__qualname__": title} | body)
        body = {}
    else:
        made = own["tt_record" if how == "record" else "tt_enum"](name, title, how, members, kinds)
    if data is not None:
        from dataclasses import dataclass
        dataclass(init=False, repr=False, eq=False, frozen=data)(made)
    for word, part in body.items():
        setattr(made, word, part)
    for word, part in parts.items():
        setattr(made, word, part)
    def refused(cls, **more):
        if not own["tt_making"]:
            raise TypeError(f"type '{made.__module__}.{title}' is not an acceptable base type")
    if how == "class":
        made.__init_subclass__ = classmethod(refused)
    known[title] = made
    return made
"""


def py_argument(args: int, at: int) -> int: ...


def py_function(about: str, held: Raw[Callable[[int], int]]) -> int: ...


def py_offer(name: str, of: int) -> int: ...


def py_home(is_hidden: bool) -> int: ...


def py_base() -> int: ...


def py_method(of: int) -> int: ...


def py_class_put(at: int, of: int, ends: Raw[Callable[[int], int]]) -> int: ...


def py_class_at(at: int) -> int: ...


def py_class_known(at: int) -> bool: ...


def py_hold[T](at: int, held: Raw[T], is_part: bool) -> int: ...


def py_start[T](of: int, at: int, held: Raw[T]) -> int: ...


def py_is_held(of: int, at: int) -> bool: ...


def py_lend(of: int, at: int, changes: bool) -> int: ...


def py_lent[T](of: int) -> Raw[T]: ...


def py_give_back(of: int) -> int: ...


def py_address[T](at: int) -> Raw[T]: ...


def outside_call(held: Raw[Callable[[int], int]], args: int) -> int:
    return raw_at(held, 0)(args)


def outside_end(held: Raw[Callable[[int], int]]) -> None:
    raw_drop(held, 0)
    raw_free(held)


def outside_function(about: str, call: own[Callable[[int], int]]) -> PackageObject:
    held: Raw[Callable[[int], int]] = raw_new(1)
    raw_put(held, 0, call)
    made = py_function(about, held)
    if made == 0:
        outside_end(held)
    return package(made)


def outside_offer(name: str, of: PackageObject) -> None:
    package_done(py_offer(name, of.at))


def outside_absent(args: int, at: int) -> bool:
    given = py_argument(args, at)
    if given != 0:
        py_end(given)
    return given == 0


def outside_argument(args: int, at: int) -> PackageObject:
    return PackageObject(py_argument(args, at))


def outside_result(of: PackageObject) -> int:
    return py_share(of.at)


def outside_back_list(args: int, at: int, now: PackageObject) -> None:
    nothing = package_of_none()
    package_put(outside_argument(args, at), package_slice(nothing, nothing, nothing), now)


def outside_back_other(args: int, at: int, now: PackageObject) -> None:
    of = outside_argument(args, at)
    none: list[PackageObject] = []
    package_call(package_read(of, "clear"), none, "")
    package_call(package_read(of, "update"), [now], "")


def outside_run(source: str, home: PackageObject, names: PackageObject) -> None:
    package_call(package_part("builtins", "builtins", "exec"), [package_of_str(source), home, names], "")


def outside_shell(about: list[str], values: list[PackageObject], lasts: bool) -> PackageObject:
    home, hidden = package(py_home(False)), package(py_home(True))
    key = package_of_str(about[0])
    if not package_holds(key, hidden):
        names = about[3].split()
        start = len(values) - len(names)
        for at, name in enumerate(names):
            package_put(home, package_of_str(name), values[start + at])
        outside_run(about[1], home, home)
        outside_run(about[2], home, hidden)
        made = package_call(package_read(hidden, "pop"), [package_of_str("tt_make")], "")
        if lasts:
            made = package_call(made, values[:start], "")
        package_put(hidden, key, made)
    made = package_call(package_read(hidden, "get"), [key], "")
    if lasts:
        return made
    return package_call(made, values[: len(values) - len(about[3].split())], "")


class PythonTwin(Protocol):
    def sent_out(self) -> PackageObject: ...

    @staticmethod
    def is_outside(of: PackageObject) -> bool: ...

    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> Self: ...


@handle
class Lending[T]:
    def __init__(self, of: int, items: Raw[T]) -> None:
        self.of: int = of
        self.items: Raw[T] = items

    @inner
    def __del__(self: inout[Self]) -> None:
        py_give_back(self.of)


def outside_held(answer: int, of: PackageObject, wanted: str) -> None:
    if answer == 1:
        not_expected(of, wanted)
    if answer == 2:
        raise RuntimeError(f"this {wanted} is in use by a call that has not ended")
    if answer == 3:
        raise TypeError(f"this {wanted} is a copy of a part of another object, so changing it would change nothing else")
    if answer == 4:
        raise TypeError(f"this {wanted} was made without its `__init__`")


def outside_lending[T](of: PackageObject, at: int, changes: bool, wanted: str) -> Lending[T]:
    outside_held(py_lend(of.at, at, changes), of, wanted)
    return Lending(py_share(of.at), py_lent(of.at))


def outside_read[T](of: PackageObject, at: int, wanted: str) -> T:
    lending: Lending[T] = outside_lending(of, at, False, wanted)
    return raw_copy(raw_at(lending.items, 0))


def outside_start[T](of: PackageObject, at: int, made: own[T], wanted: str) -> None:
    held: Raw[T] = raw_new(1)
    raw_put(held, 0, made)
    answer = py_start(of.at, at, held)
    if answer != 0:
        raw_drop(held, 0)
        raw_free(held)
        outside_held(answer, of, wanted)


def outside_object[T](of: own[T], at: int, is_part: bool) -> PackageObject:
    held: Raw[T] = raw_new(1)
    raw_put(held, 0, of)
    return package(py_hold(at, held, is_part))


def outside_part[T](of: T, at: int, is_part: bool) -> PackageObject:
    held: Raw[T] = raw_new(1)
    raw_put(held, 0, raw_copy(of))
    return package(py_hold(at, held, is_part))


def outside_is(of: PackageObject, at: int) -> bool:
    return py_is_held(of.at, at)


def outside_record(at: int, parts: list[PackageObject]) -> PackageObject:
    return package_call(outside_type(at), parts, "")


def outside_parts(of: PackageObject, at: int, count: int, wanted: str) -> list[PackageObject]:
    if not py_is_held(of.at, at):
        not_expected(of, wanted)
    return package_parts(of, count, wanted)


def outside_value(of: PackageObject, at: int, wanted: str) -> PackageObject:
    if not py_is_held(of.at, at):
        not_expected(of, wanted)
    return package_read(of, "value")


def outside_type(at: int) -> PackageObject:
    return package(py_class_at(at))


def outside_ends[T](at: int) -> int:
    held: Raw[T] = py_address(at)
    raw_drop(held, 0)
    raw_free(held)
    return 0


def outside_repr[T](of: T) -> str:
    return repr(of)


def outside_same[T](one: T, other: T) -> bool:
    return one == other


def outside_less[T](one: T, other: T) -> bool:
    return one < other


def outside_most[T](one: T, other: T) -> bool:
    return one <= other


def outside_hash[T](of: T) -> int:
    return hash(of)


def outside_known(at: int) -> bool:
    return py_class_known(at)


def outside_made(about: list[str], parts: list[PackageObject]) -> PackageObject:
    home, hidden = package(py_home(False)), package(py_home(True))
    key = package_of_str("tt_class")
    if not package_holds(key, hidden):
        outside_run(CLASS_MADE, home, hidden)
        package_put(hidden, package_of_str("tt_base"), package(py_base()))
    maker = package_call(package_read(hidden, "get"), [key], "")
    given = [hidden, package_of_list(about), package_of_list(parts)]
    return package_call(maker, given, "")


def outside_class(at: int, about: list[str], parts: list[PackageObject], ends: own[Callable[[int], int]]) -> None:
    made = outside_made(about, parts)
    held: Raw[Callable[[int], int]] = raw_new(1)
    raw_put(held, 0, ends)
    py_class_put(at, made.at, held)


def outside_method(of: PackageObject) -> PackageObject:
    return package(py_method(of.at))
