from collections.abc import Iterator
from typing import NoReturn, Self

from typethon import borrow, inout, own

__all__ = []

DEEP_COPIES = 0
VISIT = "For further information visit https://errors.pydantic.dev/2.14/v/"
SHARED = (
    "an item of an `Any` is changed in place: "
    "CPython shares it with the `Any` it was read from, typethon holds a copy"
)


@handle
class Held[T]:
    def __init__(self, item: Raw[T], holders: Raw[int]) -> None:
        self.item: Raw[T] = item
        self.holders: Raw[int] = holders

    @inner
    def __share__(self) -> Held[T]:
        if DEEP_COPIES > 0:
            return hold(raw_copy(self.read()))
        raw_put(self.holders, 0, raw_at(self.holders, 0) + 1)
        return Held(self.item, self.holders)

    @inner
    def __del__(self: inout[Self]) -> None:
        left = raw_at(self.holders, 0) - 1
        raw_put(self.holders, 0, left)
        if left == 0:
            raw_drop(self.item, 0)
            raw_free(self.item)
            raw_free(self.holders)

    @inner
    def read(self) -> borrow[T]:
        return raw_at(self.item, 0)

    @inner
    def changed(self) -> borrow[T]:
        if raw_at(self.holders, 0) > 1:
            raise TypeError(SHARED)
        return raw_at(self.item, 0)


def hold[T](given: own[T]) -> Held[T]:
    item: Raw[T] = raw_new(1)
    holders: Raw[int] = raw_new(1)
    raw_put(item, 0, given)
    raw_put(holders, 0, 1)
    return Held(item, holders)


class Kept:
    def name(self) -> str:
        return ""

    def shown(self) -> str:
        return ""

    def text(self) -> str:
        return self.shown()

    def is_same(self, other: Kept) -> bool:
        return False


class KeptAs[T](Kept):
    def __init__(self, item: own[T], kind: str) -> None:
        self.item: T = item
        self.kind: str = kind

    def name(self) -> str:
        return self.kind

    def shown(self) -> str:
        return repr(self.item)

    def text(self) -> str:
        return str(self.item)

    def is_same(self, other: Kept) -> bool:
        return isinstance(other, KeptAs[T]) and self.item == other.item


class KeptCall[F](Kept):
    def __init__(self, item: own[F]) -> None:
        self.item: F = item

    def name(self) -> str:
        return "function"

    def shown(self) -> str:
        return f"<function {raw_name(self.item)}>"


@handle
class Any:
    def __init__(
        self,
        value: own[
            None
            | bool
            | int
            | float
            | str
            | Held[list[Any]]
            | Held[dict[str, Any]]
            | tuple[Any, ...]
            | Held[Kept]
        ],
    ) -> None:
        self.value: (
            None
            | bool
            | int
            | float
            | str
            | Held[list[Any]]
            | Held[dict[str, Any]]
            | tuple[Any, ...]
            | Held[Kept]
        ) = value

    @inner
    def refuse(self, what: str) -> NoReturn:
        raise TypeError(f"'{any_kind(self)}' object {what}")

    @inner
    def lacks(self, name: str) -> NoReturn:
        raise AttributeError(f"'{any_kind(self)}' object has no attribute '{name}'")

    @inner
    def rows(self, name: str) -> borrow[list[Any]]:
        if isinstance(self.value, Held[list[Any]]):
            return self.value.read()
        self.lacks(name)

    @inner
    def rows_changed(self: inout[Self], name: str) -> borrow[list[Any]]:
        if isinstance(self.value, Held[list[Any]]):
            return self.value.changed()
        self.lacks(name)

    @inner
    def table(self, name: str) -> borrow[dict[str, Any]]:
        if isinstance(self.value, Held[dict[str, Any]]):
            return self.value.read()
        self.lacks(name)

    @inner
    def table_changed(self: inout[Self], name: str) -> borrow[dict[str, Any]]:
        if isinstance(self.value, Held[dict[str, Any]]):
            return self.value.changed()
        self.lacks(name)

    def __len__(self) -> int:
        value = self.value
        if isinstance(value, Held[list[Any]]):
            return len(value.read())
        if isinstance(value, Held[dict[str, Any]]):
            return len(value.read())
        if isinstance(value, tuple[Any, ...]):
            return len(value)
        if isinstance(value, str):
            return len(value)
        raise TypeError(f"object of type '{any_kind(self)}' has no len()")

    def __bool__(self) -> bool:
        value = self.value
        if value is None:
            return False
        if isinstance(value, bool):
            return value
        if isinstance(value, int):
            return value != 0
        if isinstance(value, float):
            return value != 0.0
        return isinstance(value, Held[Kept]) or len(self) > 0

    @inner
    def __show__(self, out: inout[TextMaker]) -> None:
        value = self.value
        if value is None:
            out.add("None")
        elif isinstance(value, bool):
            raw_show(value, out)
        elif isinstance(value, int):
            raw_show(value, out)
        elif isinstance(value, float):
            raw_show(value, out)
        elif isinstance(value, str):
            raw_show(value, out)
        elif isinstance(value, Held[list[Any]]):
            raw_show(value.read(), out)
        elif isinstance(value, Held[dict[str, Any]]):
            raw_show(value.read(), out)
        elif isinstance(value, tuple[Any, ...]):
            raw_show(value, out)
        else:
            out.add(value.read().shown())

    def __str__(self) -> str:
        value = self.value
        if isinstance(value, str):
            return value
        if isinstance(value, Held[Kept]):
            return value.read().text()
        out = TextMaker()
        raw_show(self, out)
        return out.done()

    def __format__(self, spec: str) -> str:
        value = self.value
        if isinstance(value, str):
            return format(value, spec)
        if isinstance(value, bool):
            return format(value, spec)
        if isinstance(value, int):
            return format(value, spec)
        if isinstance(value, float):
            return format(value, spec)
        if spec == "":
            return str(self)
        raise TypeError(f"unsupported format string passed to {any_kind(self)}.__format__")

    def __int__(self) -> int:
        value = self.value
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(value)
        if isinstance(value, str):
            return int(value)
        kind = any_kind(self)
        raise TypeError(f"int() argument must be a string, a bytes-like object or a real number, not '{kind}'")

    def __float__(self) -> float:
        value = self.value
        if isinstance(value, bool):
            return float(value)
        if isinstance(value, int):
            return float(value)
        if isinstance(value, float):
            return value
        if isinstance(value, str):
            return float(value)
        raise TypeError(f"float() argument must be a string or a real number, not '{any_kind(self)}'")

    def __eq__(self, other: Any) -> bool:
        one = self.value
        two = other.value
        if one is None or two is None:
            return one is None and two is None
        left = any_number(self)
        right = any_number(other)
        if left is not None and right is not None:
            return left == right
        if isinstance(one, str) and isinstance(two, str):
            return one == two
        if isinstance(one, Held[list[Any]]) and isinstance(two, Held[list[Any]]):
            return one.read() == two.read()
        if isinstance(one, Held[dict[str, Any]]) and isinstance(two, Held[dict[str, Any]]):
            return one.read() == two.read()
        if isinstance(one, tuple[Any, ...]) and isinstance(two, tuple[Any, ...]):
            return one == two
        if isinstance(one, Held[Kept]) and isinstance(two, Held[Kept]):
            return one.read().is_same(two.read())
        return False

    def __contains__(self, item: Any) -> bool:
        value = self.value
        if isinstance(value, Held[list[Any]]):
            return item in value.read()
        if isinstance(value, tuple[Any, ...]):
            return item in value
        key = item.value
        if isinstance(value, Held[dict[str, Any]]):
            return isinstance(key, str) and key in value.read()
        if isinstance(value, str):
            if isinstance(key, str):
                return key in value
            raise TypeError(f"'in <string>' requires string as left operand, not {any_kind(item)}")
        raise TypeError(f"argument of type '{any_kind(self)}' is not iterable")

    def __iter__(self) -> Iterator[Any]:
        value = self.value
        if isinstance(value, Held[dict[str, Any]]):
            for key in list(value.read()):
                yield Any(key)
        elif isinstance(value, str):
            for letter in value:
                yield Any(letter)
        else:
            for at in range(len(any_parts(self))):
                yield any_parts(self)[at]

    def __getitem__(self, key: int | str) -> borrow[Any]:
        if isinstance(self.value, Held[dict[str, Any]]):
            return self.value.read()[any_key(key)]
        if isinstance(self.value, Held[list[Any]]):
            return self.value.read()[any_place(self, key)]
        if isinstance(self.value, tuple[Any, ...]):
            return self.value[any_place(self, key)]
        self.refuse("is not subscriptable")

    @inner
    def __changed__(self: inout[Self], key: int | str) -> borrow[Any]:
        if isinstance(self.value, Held[dict[str, Any]]):
            return self.value.changed()[any_key(key)]
        if isinstance(self.value, Held[list[Any]]):
            return self.value.changed()[any_place(self, key)]
        if isinstance(self.value, tuple[Any, ...]):
            return self.value[any_place(self, key)]
        self.refuse("does not support item assignment")

    def __setitem__(self: inout[Self], key: int | str, value: own[Any]) -> None:
        if isinstance(self.value, Held[dict[str, Any]]):
            self.value.changed()[any_key(key)] = value
        elif isinstance(self.value, Held[list[Any]]):
            self.value.changed()[any_place(self, key)] = value
        else:
            self.refuse("does not support item assignment")

    def __delitem__(self: inout[Self], key: int | str) -> None:
        if isinstance(self.value, Held[dict[str, Any]]):
            del self.value.changed()[any_key(key)]
        elif isinstance(self.value, Held[list[Any]]):
            del self.value.changed()[any_place(self, key)]
        else:
            self.refuse("doesn't support item deletion")

    @inner
    def __slice__(self, start: int | None, stop: int | None, step: int | None) -> Any:
        value = self.value
        if isinstance(value, str):
            return Any(value[start:stop:step])
        if isinstance(value, Held[list[Any]]):
            return Any(hold(value.read()[start:stop:step]))
        if isinstance(value, tuple[Any, ...]):
            return Any(value[start:stop:step])
        if isinstance(value, Held[dict[str, Any]]):
            raise TypeError("unhashable type: 'slice'")
        self.refuse("is not subscriptable")

    def get__1(self, key: str) -> Any:
        table = self.table("get")
        return table[key] if key in table else Any(None)

    def get__2(self, key: str, default: Any) -> Any:
        table = self.table("get")
        return table[key] if key in table else default

    def keys(self) -> list[str]:
        return list(self.table("keys"))

    def values(self) -> list[Any]:
        return list(self.table("values").values())

    def items(self) -> list[tuple[str, Any]]:
        return list(self.table("items").items())

    def update(self: inout[Self], other: Any) -> None:
        self.table_changed("update").update(any_table(other))

    def setdefault__1(self: inout[Self], key: str) -> borrow[Any]:
        return self.table_changed("setdefault").setdefault(key, Any(None))

    def setdefault__2(self: inout[Self], key: str, default: own[Any]) -> borrow[Any]:
        return self.table_changed("setdefault").setdefault(key, default)

    def append(self: inout[Self], item: own[Any]) -> None:
        self.rows_changed("append").append(item)

    def extend(self: inout[Self], items: Any) -> None:
        self.rows_changed("extend").extend(any_parts(items))

    def insert(self: inout[Self], at: int, item: own[Any]) -> None:
        self.rows_changed("insert").insert(at, item)

    def remove(self: inout[Self], item: Any) -> None:
        self.rows_changed("remove").remove(item)

    def reverse(self: inout[Self]) -> None:
        self.rows_changed("reverse").reverse()

    def clear(self: inout[Self]) -> None:
        if isinstance(self.value, Held[dict[str, Any]]):
            self.value.changed().clear()
        else:
            self.rows_changed("clear").clear()

    def count(self, item: Any) -> int:
        return any_parts(self).count(item)

    def pop__0(self: inout[Self]) -> Any:
        if isinstance(self.value, Held[dict[str, Any]]):
            raise TypeError("pop expected at least 1 argument, got 0")
        return self.rows_changed("pop").pop()

    def pop__1(self: inout[Self], key: int | str) -> Any:
        if isinstance(self.value, Held[dict[str, Any]]):
            return self.value.changed().pop(any_key(key))
        if isinstance(key, int):
            return self.rows_changed("pop").pop(key)
        raise TypeError("'str' object cannot be interpreted as an integer")

    def pop__2(self: inout[Self], key: str, default: own[Any]) -> Any:
        return self.table_changed("pop").pop(key, default)

    def copy(self) -> Any:
        if isinstance(self.value, Held[dict[str, Any]]):
            return Any(hold(self.value.read().copy()))
        return Any(hold(self.rows("copy").copy()))


def any_kind(x: Any) -> str:
    value = x.value
    if value is None:
        return "NoneType"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, Held[list[Any]]):
        return "list"
    if isinstance(value, Held[dict[str, Any]]):
        return "dict"
    if isinstance(value, Held[Kept]):
        return value.read().name()
    return "tuple"


def any_number(x: Any) -> int | float | None:
    value = x.value
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value
    return None


def any_key(key: int | str) -> str:
    if isinstance(key, str):
        return key
    raise KeyError(key)


def any_place(x: Any, key: int | str) -> int:
    if isinstance(key, int):
        return key
    raise TypeError(f"{any_kind(x)} indices must be integers or slices, not str")


def any_parts(x: Any) -> list[Any]:
    value = x.value
    if isinstance(value, Held[list[Any]]):
        return value.read().copy()
    if isinstance(value, tuple[Any, ...]):
        return list(value)
    if isinstance(value, Held[dict[str, Any]]):
        return [Any(key) for key in value.read()]
    if isinstance(value, str):
        return [Any(letter) for letter in value]
    raise TypeError(f"'{any_kind(x)}' object is not iterable")


def any_table(x: Any) -> dict[str, Any]:
    if isinstance(x.value, Held[dict[str, Any]]):
        return x.value.read().copy()
    pairs: dict[str, Any] = {}
    for pair in x:
        rows = any_rows(pair)
        if len(rows) != 2:
            fail_unpack(len(rows), 2, False)
        key = rows[0].value
        if not isinstance(key, str):
            raise TypeError("an `Any` holds a dict with text keys only")
        pairs[key] = rows[1]
    return pairs


def any_rows(x: Any) -> list[Any]:
    return [one for one in x]


def any_is(x: Any, wanted: bool) -> bool:
    value = x.value
    return isinstance(value, bool) and value == wanted


def seen_rows(x: Any) -> borrow[list[Any]]:
    return x.rows("read")


def seen_table(x: Any) -> borrow[dict[str, Any]]:
    return x.table("read")


def changed_rows(x: inout[Any]) -> borrow[list[Any]]:
    return x.rows_changed("change")


def changed_table(x: inout[Any]) -> borrow[dict[str, Any]]:
    return x.table_changed("change")


def seen_int(x: Any) -> int:
    value = x.value
    if isinstance(value, bool):
        raise TypeError("this `Any` holds a bool where the program reads an int: test `bool` before `int`")
    if isinstance(value, int):
        return value
    raise TypeError(f"'{any_kind(x)}' object is no int")


def seen_number(x: Any) -> int | float:
    value = x.value
    if isinstance(value, float):
        return value
    return seen_int(x)


def rows_as[T, U](xs: list[T]) -> list[U]:
    rows: list[U] = []
    for x in xs:
        rows.append(x)
    return rows


def table_as[T, U](xs: dict[str, T]) -> dict[str, U]:
    table: dict[str, U] = {}
    for key, x in xs.items():
        table[key] = x
    return table


def any_of_rows(rows: own[list[Any]]) -> Any:
    return Any(hold(rows))


def any_kept[T](item: own[T], kind: str) -> Any:
    kept: Kept = KeptAs(item, kind)
    return Any(hold(kept))


def any_called[F](item: own[F]) -> Any:
    kept: Kept = KeptCall(item)
    return Any(hold(kept))


def any_whole[T](item: own[T]) -> Any:
    return item


@handle
class Given:
    def __init__(self, held: Any) -> None:
        self.held: Any = held


def given[T](item: own[T]) -> Given:
    return Given(any_whole(item))


def kept_as[T](x: Any, wanted: str) -> T:
    value = x.value
    if isinstance(value, Held[Kept]):
        kept = value.read()
        if isinstance(kept, KeptAs[T]):
            return raw_copy(kept.item)
    raise TypeError(f"expected {wanted}, got {any_kind(x)}")


def call_as[F](x: Any, wanted: str) -> F:
    value = x.value
    if isinstance(value, Held[Kept]):
        kept = value.read()
        if isinstance(kept, KeptCall[F]):
            return raw_copy(kept.item)
    raise TypeError(f"expected {wanted}, got {any_kind(x)}")


def any_of_table(table: own[dict[str, Any]]) -> Any:
    return Any(hold(table))


def any_of_list[T](xs: list[T]) -> Any:
    rows: list[Any] = []
    for x in xs:
        rows.append(x)
    return Any(hold(rows))


def any_of_many[T](xs: tuple[T, ...]) -> Any:
    rows: list[Any] = []
    for x in xs:
        rows.append(x)
    return Any(tuple(rows))


def any_of_dict[T](xs: dict[str, T]) -> Any:
    table: dict[str, Any] = {}
    for key, x in xs.items():
        table[key] = x
    return Any(hold(table))


class Faults:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.places: list[str] = []

    def add(self: inout[Self], x: Any, text: str, kind: str) -> None:
        shown = repr(x)
        if len(shown) > 50:
            shown = f"{shown[:25]}...{shown[-24:]}"
        place = "".join([f"{place}\n" for place in self.places])
        end = f"[type={kind}, input_value={shown}, input_type={any_kind(x)}]\n    {VISIT}{kind}"
        self.lines.append(f"{place}  {text} {end}")

    def enter(self: inout[Self], place: str) -> None:
        self.places.append(place)

    def leave(self: inout[Self]) -> None:
        self.places.pop()

    def count(self) -> int:
        return len(self.lines)

    def passes(self: inout[Self], before: int, start: int) -> bool:
        if len(self.lines) > before:
            return False
        self.cut(start)
        return True

    def cut(self: inout[Self], start: int) -> None:
        del self.lines[start:]

    def finish(self, title: str) -> None:
        count = len(self.lines)
        if count > 0:
            many = "" if count == 1 else "s"
            lines = "\n".join(self.lines)
            raise ValueError(f"{count} validation error{many} for {title}\n{lines}")


def new_faults() -> Faults:
    return Faults()


def finish_faults(faults: Faults, title: str) -> None:
    faults.finish(title)


def enter_part(faults: inout[Faults], place: str) -> None:
    faults.enter(place)


def leave_part(faults: inout[Faults]) -> None:
    faults.leave()


def count_faults(faults: Faults) -> int:
    return faults.count()


def passes(faults: inout[Faults], before: int, start: int) -> bool:
    return faults.passes(before, start)


def any_is_kind(x: Any, kind: str) -> bool:
    return any_kind(x) == kind


def to_none(x: Any, faults: inout[Faults]) -> None:
    if x.value is not None:
        faults.add(x, "Input should be None", "none_required")


def to_bool(x: Any, faults: inout[Faults]) -> bool:
    value = x.value
    if isinstance(value, bool):
        return value
    number = any_number(x)
    if number is not None and (number == 0 or number == 1):
        return number == 1
    if isinstance(value, str):
        text = value.lower()
        if text in ("1", "true", "t", "yes", "y", "on"):
            return True
        if text in ("0", "false", "f", "no", "n", "off"):
            return False
    if isinstance(value, str) or isinstance(value, int) or (isinstance(value, float) and value % 1.0 == 0.0):
        faults.add(x, "Input should be a valid boolean, unable to interpret input", "bool_parsing")
    else:
        faults.add(x, "Input should be a valid boolean", "bool_type")
    return False


def to_int(x: Any, faults: inout[Faults]) -> int:
    value = x.value
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value % 1.0 == 0.0:
            return int(value)
        text = "Input should be a valid integer, got a number with a fractional part"
        faults.add(x, text, "int_from_float")
    elif isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            text = "Input should be a valid integer, unable to parse string as an integer"
            faults.add(x, text, "int_parsing")
    else:
        faults.add(x, "Input should be a valid integer", "int_type")
    return 0


def to_float(x: Any, faults: inout[Faults]) -> float:
    value = x.value
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, int):
        return float(value)
    if isinstance(value, float):
        return value
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            text = "Input should be a valid number, unable to parse string as a number"
            faults.add(x, text, "float_parsing")
    else:
        faults.add(x, "Input should be a valid number", "float_type")
    return 0.0


def to_str(x: Any, faults: inout[Faults]) -> str:
    value = x.value
    if isinstance(value, str):
        return value
    faults.add(x, "Input should be a valid string", "string_type")
    return ""


def to_one_of(x: Any, options: list[Any], faults: inout[Faults]) -> Any:
    if x in options:
        return x
    shown = ", ".join([repr(one) for one in options[:-1]])
    last = repr(options[-1])
    faults.add(x, f"Input should be {last if shown == '' else f'{shown} or {last}'}", "literal_error")
    return options[0]


def to_list[T](x: Any, faults: inout[Faults]) -> list[T]:
    rows: list[T] = []
    value = x.value
    if isinstance(value, Held[list[Any]]) or isinstance(value, tuple[Any, ...]):
        for at, item in enumerate(any_parts(x)):
            faults.enter(str(at))
            rows.append(raw_read(item, faults, rows))
            faults.leave()
    else:
        faults.add(x, "Input should be a valid list", "list_type")
    return rows


def to_set[T](x: Any, faults: inout[Faults]) -> set[T]:
    rows: set[T] = set()
    value = x.value
    if isinstance(value, Held[list[Any]]) or isinstance(value, tuple[Any, ...]):
        for at, item in enumerate(any_parts(x)):
            faults.enter(str(at))
            rows.add(raw_read(item, faults, rows))
            faults.leave()
    else:
        faults.add(x, "Input should be a valid set", "set_type")
    return rows


def to_many[T](x: Any, faults: inout[Faults]) -> tuple[T, ...]:
    rows: list[T] = []
    value = x.value
    if isinstance(value, Held[list[Any]]) or isinstance(value, tuple[Any, ...]):
        for at, item in enumerate(any_parts(x)):
            faults.enter(str(at))
            rows.append(raw_read(item, faults, rows))
            faults.leave()
    else:
        faults.add(x, "Input should be a valid tuple", "tuple_type")
    return tuple(rows)


def to_dict[T](x: Any, faults: inout[Faults]) -> dict[str, T]:
    table: dict[str, T] = {}
    if isinstance(x.value, Held[dict[str, Any]]):
        for key, item in any_table(x).items():
            faults.enter(key)
            table[key] = raw_read(item, faults, table)
            faults.leave()
    else:
        faults.add(x, "Input should be a valid dictionary", "dict_type")
    return table


def to_parts(x: Any, count: int, faults: inout[Faults]) -> list[Any]:
    value = x.value
    parts: list[Any] = []
    if isinstance(value, Held[list[Any]]) or isinstance(value, tuple[Any, ...]):
        parts = any_parts(x)
        for at in range(len(parts), count):
            faults.enter(str(at))
            faults.add(x, "Field required", "missing")
            faults.leave()
        if len(parts) > count:
            text = f"Tuple should have at most {count} items after validation, not {len(parts)}"
            faults.add(x, text, "too_long")
    else:
        faults.add(x, "Input should be a valid tuple", "tuple_type")
    while len(parts) < count:
        parts.append(None)
    return parts


def keys_read(x: Any, known: str, faults: inout[Faults]) -> str:
    value = x.value
    if not isinstance(value, Held[dict[str, Any]]):
        faults.add(x, "Input should be a valid dictionary", "dict_type")
        return "?"
    order = ""
    names = key_list(known)
    for key, item in value.read().items():
        order += key + ";"
        if key not in names:
            faults.enter(key)
            faults.add(item, "Extra inputs are not permitted", "extra_forbidden")
            faults.leave()
    return order


def key_read(x: Any, key: str) -> Any:
    value = x.value
    if isinstance(value, Held[dict[str, Any]]) and key in value.read():
        return value.read()[key]
    return Any(None)


def key_there(order: str, key: str) -> bool:
    return key in key_list(order)


def key_checked(order: str, key: str, faults: inout[Faults], before: int) -> None:
    if not key_there(order, key):
        faults.cut(before)
        if order == "?":
            return
        faults.enter(key)
        faults.add(Any(None), "Field required", "missing")
        faults.leave()


def copies_deep(by: int) -> None:
    global DEEP_COPIES
    DEEP_COPIES += by


def is_copied_deep() -> bool:
    return DEEP_COPIES > 0


def any_apart(x: Any) -> Any:
    copies_deep(1)
    made = raw_copy(x)
    copies_deep(-1)
    return made
