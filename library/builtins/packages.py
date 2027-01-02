from collections.abc import Generator, Iterator
from typing import NoReturn, Self

from typethon import inout, own

__all__ = []

LIST = 5
TUPLE = 6
DICT = 7
SET = 8
FROZENSET = 9
INDEXED = 13
WHOLE = 1
TEXT = 4


def py_import(name: str) -> int: ...


def py_part(home: int, name: str) -> int: ...


def py_read(of: int, name: str) -> int: ...


def py_write(of: int, name: str, value: int) -> int: ...


def py_call(of: int, args: Raw[PackageObject], count: int, names: str) -> int: ...


def py_call_spread(of: int, args: Raw[PackageObject], count: int, names: str) -> int: ...


def py_item(of: int, key: int) -> int: ...


def py_put(of: int, key: int, value: int) -> int: ...


def py_delete(of: int, key: int) -> int: ...


def py_slice(first: int, last: int, step: int) -> int: ...


def py_two(op: int, changes: bool, one: int, other: int) -> int: ...


def py_one(op: int, of: int) -> int: ...


def py_compare(op: int, one: int, other: int) -> int: ...


def py_calls(of: int) -> bool: ...


def py_truth(of: int) -> int: ...


def py_holds(of: int, item: int) -> int: ...


def py_size(of: int) -> int: ...


def py_next(of: int) -> int: ...


def py_format(of: int, spec: str) -> int: ...


def py_kind(of: int) -> int: ...


def py_whole(of: int) -> int: ...


def py_number(of: int) -> float: ...


def py_text(of: int) -> str: ...


def py_class(of: int) -> str: ...


def py_of_none() -> int: ...


def py_of_bool(value: bool) -> int: ...


def py_of_int(value: int) -> int: ...


def py_of_float(value: float) -> int: ...


def py_of_str(value: str) -> int: ...


def py_of_bytes(value: str) -> int: ...


def py_bytes(of: int) -> str: ...


def py_of_many(kind: int, items: Raw[PackageObject], count: int) -> int: ...


def py_of_table(keys: Raw[PackageObject], items: Raw[PackageObject], count: int) -> int: ...


def py_rows(of: int) -> int: ...


def py_at(of: int, at: int) -> int: ...


def py_share(of: int) -> int: ...


def py_end(of: int) -> int: ...


def py_raised() -> int: ...


def py_error_class(error: int, at: int) -> str: ...


def py_class_name(of: int) -> str: ...


def py_error_text(error: int, is_args: bool) -> str: ...


def py_named_error(name: str, text: str, quoted: str) -> int: ...


def py_catches(error: int, classes: int) -> int: ...


def py_thrown(of: int, cause: int) -> int: ...


def py_enter(of: int, waits: bool) -> int: ...


def py_exit(of: int, error: int, waits: bool) -> int: ...


def py_is_a(of: int, classes: int) -> int: ...


def py_find(of: int, name: int) -> int: ...


def error_named(name: str) -> BaseException | None:
    match name:
        case "ArithmeticError":
            return ArithmeticError()
        case "AssertionError":
            return AssertionError()
        case "AttributeError":
            return AttributeError()
        case "BaseException":
            return BaseException()
        case "BlockingIOError":
            return BlockingIOError()
        case "BrokenPipeError":
            return BrokenPipeError()
        case "BufferError":
            return BufferError()
        case "BytesWarning":
            return BytesWarning()
        case "ChildProcessError":
            return ChildProcessError()
        case "ConnectionAbortedError":
            return ConnectionAbortedError()
        case "ConnectionError":
            return ConnectionError()
        case "ConnectionRefusedError":
            return ConnectionRefusedError()
        case "ConnectionResetError":
            return ConnectionResetError()
        case "DeprecationWarning":
            return DeprecationWarning()
        case "EOFError":
            return EOFError()
        case "EncodingWarning":
            return EncodingWarning()
        case "Exception":
            return Exception()
        case "FileExistsError":
            return FileExistsError()
        case "FileNotFoundError":
            return FileNotFoundError()
        case "FloatingPointError":
            return FloatingPointError()
        case "FutureWarning":
            return FutureWarning()
        case "GeneratorExit":
            return GeneratorExit()
        case "ImportError":
            return ImportError()
        case "ImportWarning":
            return ImportWarning()
        case "IndentationError":
            return IndentationError()
        case "IndexError":
            return IndexError()
        case "InterruptedError":
            return InterruptedError()
        case "IsADirectoryError":
            return IsADirectoryError()
        case "KeyError":
            return KeyError()
        case "KeyboardInterrupt":
            return KeyboardInterrupt()
        case "LookupError":
            return LookupError()
        case "MemoryError":
            return MemoryError()
        case "ModuleNotFoundError":
            return ModuleNotFoundError()
        case "NameError":
            return NameError()
        case "NotADirectoryError":
            return NotADirectoryError()
        case "NotImplementedError":
            return NotImplementedError()
        case "OSError":
            return OSError()
        case "OverflowError":
            return OverflowError()
        case "PendingDeprecationWarning":
            return PendingDeprecationWarning()
        case "PermissionError":
            return PermissionError()
        case "ProcessLookupError":
            return ProcessLookupError()
        case "RecursionError":
            return RecursionError()
        case "ReferenceError":
            return ReferenceError()
        case "ResourceWarning":
            return ResourceWarning()
        case "RuntimeError":
            return RuntimeError()
        case "RuntimeWarning":
            return RuntimeWarning()
        case "StopAsyncIteration":
            return StopAsyncIteration()
        case "StopIteration":
            return StopIteration()
        case "SyntaxError":
            return SyntaxError()
        case "SyntaxWarning":
            return SyntaxWarning()
        case "SystemError":
            return SystemError()
        case "TabError":
            return TabError()
        case "TimeoutError":
            return TimeoutError()
        case "TypeError":
            return TypeError()
        case "UnboundLocalError":
            return UnboundLocalError()
        case "UnicodeError":
            return UnicodeError()
        case "UnicodeWarning":
            return UnicodeWarning()
        case "UserWarning":
            return UserWarning()
        case "ValueError":
            return ValueError()
        case "Warning":
            return Warning()
        case "ZeroDivisionError":
            return ZeroDivisionError()
        case _:
            return None


def py_error_linked(of: int, is_cause: bool) -> int: ...


def py_error_hides(of: int) -> bool: ...


def error_from(origin: int) -> BaseException:
    error = error_read(origin)
    cause = py_error_linked(origin, True)
    if cause != 0:
        error.__cause__ = error_from(cause)
    context = py_error_linked(origin, False)
    if context != 0:
        error.__context__ = error_from(context)
    error.__suppress_context__ = py_error_hides(origin)
    return error


def error_read(origin: int) -> BaseException:
    kind = py_error_kind(origin)
    if py_is_group(origin):
        return group_read(PackageObject(origin))
    if kind >= 0:
        return error_of_way(PackageObject(origin), raw_at(py_error_way(kind), 0))
    at = 0
    error = error_named(py_error_class(origin, at))
    while error is None:
        at += 1
        error = error_named(py_error_class(origin, at))
    error._BaseException__text = py_error_text(origin, False)
    quoted = py_error_text(origin, True)
    error._BaseException__quoted = None if quoted == f"({error._BaseException__text!r},)" else quoted
    error._BaseException__origin = Origin(origin, py_class_name(origin))
    if isinstance(error, OSError):
        system_read(error, PackageObject(py_share(origin)))
    return error


def py_is_group(of: int) -> bool: ...


def group_read(of: PackageObject) -> BaseException:
    parts = [error_from(py_share(part.at)) for part in package_rows(package_read(of, "exceptions"), TUPLE, "tuple")]
    made = ExceptionGroup(package_text(package_read(of, "message")), only_errors(parts))
    made._BaseException__origin = Origin(py_share(of.at), py_class_name(of.at))
    return made


def group_sent(error: ExceptionGroup) -> PackageObject:
    parts = package_of_list([package_error(part) for part in error.exceptions])
    kind = package_part("builtins", "builtins", "ExceptionGroup")
    return package_call(kind, [package_of_str(error.message), parts], "")


def raise_package() -> NoReturn:
    raise error_from(py_raised())


def package(at: int) -> PackageObject:
    if at == 0:
        raise_package()
    return PackageObject(at)


def system_args(error: OSError) -> str | None:
    first, other = error.filename, error.filename2
    if error.errno is None or first is None:
        return error._BaseException__quoted
    names = f"{first!r}" if other is None else f"{first!r}, None, {other!r}"
    return f"({error.errno}, {error.strerror!r}, {names})"


def system_read(error: inout[OSError], of: PackageObject) -> None:
    code, text, first, other = [package_read(of, name) for name in ("errno", "strerror", "filename", "filename2")]
    error.errno = int_of_package(code, "int") if py_kind(code.at) == WHOLE else None
    error.strerror = str_of_package(text, "str") if py_kind(text.at) == TEXT else None
    error.filename = str_of_package(first, "str") if py_kind(first.at) == TEXT else None
    error.filename2 = str_of_package(other, "str") if py_kind(other.at) == TEXT else None


def package_error(error: BaseException) -> PackageObject:
    origin = error._BaseException__origin.at
    if origin != 0:
        return PackageObject(py_share(origin))
    quoted = system_args(error) if isinstance(error, OSError) else error._BaseException__quoted
    if isinstance(error, ExceptionGroup):
        return group_sent(error)
    made = error_sent(error)
    if made is not None:
        return made
    return package(py_named_error(type(error).__name__, error._BaseException__text, "" if quoted is None else quoted))


def package_catches(error: BaseException, classes: PackageObject) -> bool:
    made = package_error(error)
    return package_done(py_catches(made.at, classes.at)) != 0


def package_thrown(of: PackageObject) -> BaseException:
    made = package(py_thrown(of.at, 0))
    return error_from(py_share(made.at))


def package_thrown_from(of: PackageObject, cause: PackageObject) -> BaseException:
    made = package(py_thrown(of.at, cause.at))
    return error_from(py_share(made.at))


def package_done(answer: int) -> int:
    if answer < 0:
        raise_package()
    return answer


@handle
class PackageObject:
    def __init__(self, at: int) -> None:
        self.at: int = at

    @inner
    def __share__(self) -> PackageObject:
        return PackageObject(py_share(self.at))

    @inner
    def __del__(self: inout[Self]) -> None:
        py_end(self.at)

    def __getitem__(self, key: PackageObject) -> PackageObject:
        return package(py_item(self.at, key.at))

    def __enter__(self) -> PackageObject:
        return package(py_enter(self.at, False))

    def __exit__(self, error: BaseException | None, same: BaseException | None, trace: BaseException | None) -> bool:
        if error is None:
            package(py_exit(self.at, 0, False))
            return False
        made = package_error(error)
        return bool(package(py_exit(self.at, made.at, False)))

    def __await__(self) -> Generator[None, None, PackageObject]:
        return (yield from package_awaited(self))

    async def __aenter__(self) -> PackageObject:
        return await package(py_enter(self.at, True))

    async def __aexit__(self, error: BaseException | None, same: BaseException | None, trace: BaseException | None) -> bool:
        return await package_exited(self, error)

    def __aiter__(self) -> PackageObject:
        return package_call(package_read(self, "__aiter__"), [], "")

    async def __anext__(self) -> PackageObject:
        return await package_call(package_read(self, "__anext__"), [], "")

    def __len__(self) -> int:
        return package_done(py_size(self.at))

    def __bool__(self) -> bool:
        return package_done(py_truth(self.at)) != 0

    def __contains__(self, item: PackageObject) -> bool:
        return package_done(py_holds(self.at, item.at)) != 0

    def __iter__(self) -> Iterator[PackageObject]:
        rows = package(py_one(8, self.at))
        while True:
            item = py_next(rows.at)
            if item == -1:
                return
            yield package(item)

    def __str__(self) -> str:
        return package_text(package(py_one(6, self.at)))

    def __repr__(self) -> str:
        return package_text(package(py_one(7, self.at)))

    def __format__(self, spec: str) -> str:
        return package_text(package(py_format(self.at, spec)))

    def __int__(self) -> int:
        return int_of_package(package(py_one(4, self.at)), "int")

    def __float__(self) -> float:
        return float_of_package(package(py_one(5, self.at)), "float")


def package_text(of: PackageObject) -> str:
    return str_of_package(of, "str")


def package_import(load: str, module: str) -> PackageObject:
    loaded = package(py_import(load))
    return loaded if load == module else package(py_import(module))


def package_part(load: str, module: str, name: str) -> PackageObject:
    home = package_import(load, module)
    return package(py_part(home.at, name))


def package_read(of: PackageObject, name: str) -> PackageObject:
    return package(py_read(of.at, name))


def package_write(of: PackageObject, name: str, value: PackageObject) -> None:
    package_done(py_write(of.at, name, value.at))


def package_put(of: PackageObject, key: PackageObject, value: PackageObject) -> None:
    package_done(py_put(of.at, key.at, value.at))


def package_delete(of: PackageObject, key: PackageObject) -> None:
    package_done(py_delete(of.at, key.at))


def package_call(of: PackageObject, args: list[PackageObject], names: str) -> PackageObject:
    return package(py_call(of.at, args.items, args.size, names))


def package_call_spread(of: PackageObject, args: list[PackageObject], names: str) -> PackageObject:
    return package(py_call_spread(of.at, args.items, args.size, names))


def package_is_a(of: PackageObject, classes: PackageObject) -> bool:
    return package_done(py_is_a(of.at, classes.at)) != 0


def package_has(of: PackageObject, name: PackageObject) -> bool:
    found = py_find(of.at, name.at)
    if found == -1:
        return False
    package(found)
    return True


def package_find(of: PackageObject, name: PackageObject, other: PackageObject) -> PackageObject:
    found = py_find(of.at, name.at)
    return other if found == -1 else package(found)


def package_holds(item: PackageObject, of: PackageObject) -> bool:
    return item in of


def package_taken[T](given: own[T]) -> PackageObject:
    return raw_object(given)


def package_two(op: int, changes: bool, one: PackageObject, other: PackageObject) -> PackageObject:
    return package(py_two(op, changes, one.at, other.at))


def package_one(op: int, of: PackageObject) -> PackageObject:
    return package(py_one(op, of.at))


def package_compare(op: int, one: PackageObject, other: PackageObject) -> PackageObject:
    return package(py_compare(op, one.at, other.at))


def package_slice(first: PackageObject, last: PackageObject, step: PackageObject) -> PackageObject:
    return package(py_slice(first.at, last.at, step.at))


def package_is(one: PackageObject, other: PackageObject) -> bool:
    return one.at == other.at


def package_is_kind(of: PackageObject, kind: int) -> bool:
    found = py_kind(of.at)
    if kind == 1:
        return found == 1 or found == 11 or found == INDEXED
    return found == kind or (kind == 2 and found == 1)


def package_of_none() -> PackageObject:
    return package(py_of_none())


def package_of_bool(value: bool) -> PackageObject:
    return package(py_of_bool(value))


def package_of_int(value: int) -> PackageObject:
    return package(py_of_int(value))


def package_of_float(value: float) -> PackageObject:
    return package(py_of_float(value))


def package_of_str(value: str) -> PackageObject:
    return package(py_of_str(value))


def package_of_bytes(value: bytes) -> PackageObject:
    return package(py_of_bytes(value.held))


def package_of_parts(kind: int, parts: list[PackageObject]) -> PackageObject:
    return package(py_of_many(kind, parts.items, parts.size))


def package_of_list[T](given: list[T]) -> PackageObject:
    return package_of_parts(LIST, [raw_object(item) for item in given])


def package_of_many[T](given: tuple[T, ...]) -> PackageObject:
    return package_of_parts(TUPLE, [raw_object(item) for item in given])


def package_of_set[T](given: set[T]) -> PackageObject:
    return package_of_parts(SET, [raw_object(item) for item in given])


def package_of_frozenset[T](given: frozenset[T]) -> PackageObject:
    return package_of_parts(FROZENSET, [raw_object(item) for item in given])


def package_of_dict[K, V](given: dict[K, V]) -> PackageObject:
    keys: list[PackageObject] = []
    items: list[PackageObject] = []
    for key, item in given.items():
        keys.append(raw_object(key))
        items.append(raw_object(item))
    return package(py_of_table(keys.items, items.items, keys.size))


def package_of_rows(rows: list[PackageObject]) -> PackageObject:
    keys, items = rows[::2], rows[1::2]
    return package(py_of_table(keys.items, items.items, keys.size))


def not_expected(of: PackageObject, wanted: str) -> NoReturn:
    raise TypeError(f"expected {wanted}, got {py_class(of.at)}")


def package_calls(of: PackageObject) -> bool:
    return py_calls(of.at)


def package_callable(of: PackageObject, wanted: str) -> PackageObject:
    if not py_calls(of.at):
        not_expected(of, wanted)
    return PackageObject(py_share(of.at))


def nothing_given(wanted: str) -> NoReturn:
    raise TypeError(f"expected {wanted}, got None")


def none_of_package(of: PackageObject, wanted: str) -> None:
    if py_kind(of.at) != 0:
        not_expected(of, wanted)


def bool_of_package(of: PackageObject, wanted: str) -> bool:
    if py_kind(of.at) != 3:
        not_expected(of, wanted)
    return py_truth(of.at) != 0


def int_of_package(of: PackageObject, wanted: str) -> int:
    kind = py_kind(of.at)
    if kind == INDEXED:
        return int_of_package(package(py_one(9, of.at)), wanted)
    if kind == 11:
        raise OverflowError("this int of a package does not fit in 64 bits")
    if kind != 1:
        not_expected(of, wanted)
    return py_whole(of.at)


def float_of_package(of: PackageObject, wanted: str) -> float:
    kind = py_kind(of.at)
    if kind == 1:
        return float(py_whole(of.at))
    if kind != 2:
        not_expected(of, wanted)
    return py_number(of.at)


def str_of_package(of: PackageObject, wanted: str) -> str:
    kind = py_kind(of.at)
    if kind == 12:
        raise UnicodeError("this str of a package holds half of a surrogate pair")
    if kind != 4:
        not_expected(of, wanted)
    return py_text(of.at)


def bytes_of_package(of: PackageObject, wanted: str) -> bytes:
    if py_kind(of.at) != 10:
        not_expected(of, wanted)
    return bytes(py_bytes(of.at))


def package_rows(of: PackageObject, kind: int, wanted: str) -> list[PackageObject]:
    if py_kind(of.at) != kind:
        not_expected(of, wanted)
    return package_items(package(py_rows(of.at)))


def package_items(rows: PackageObject) -> list[PackageObject]:
    return [package(py_at(rows.at, at)) for at in range(py_size(rows.at))]


def package_parts(of: PackageObject, count: int, wanted: str) -> list[PackageObject]:
    parts = package_rows(of, TUPLE, wanted)
    if len(parts) != count:
        raise TypeError(f"expected {wanted}, got a tuple of {len(parts)} item(s)")
    return parts


def list_of_package[T](of: PackageObject, wanted: str) -> list[T]:
    rows: list[T] = []
    for item in package_rows(of, LIST, wanted):
        rows.append(raw_typed(item, rows))
    return rows


def many_of_package[T](of: PackageObject, wanted: str) -> tuple[T, ...]:
    rows: list[T] = []
    for item in package_rows(of, TUPLE, wanted):
        rows.append(raw_typed(item, rows))
    return tuple_of(rows)


def set_of_package[T](of: PackageObject, wanted: str) -> set[T]:
    rows: set[T] = set()
    for item in package_rows(of, SET, wanted):
        rows.add(raw_typed(item, rows))
    return rows


def frozenset_of_package[T](of: PackageObject, wanted: str) -> frozenset[T]:
    rows: set[T] = set()
    for item in package_rows(of, FROZENSET, wanted):
        rows.add(raw_typed(item, rows))
    return frozen(rows)


def dict_of_package[K, V](of: PackageObject, wanted: str) -> dict[K, V]:
    keys: list[K] = []
    items: list[V] = []
    table: dict[K, V] = {}
    for row in package_rows(of, DICT, wanted):
        parts = package_items(row)
        table[raw_typed(parts[0], keys)] = raw_typed(parts[1], items)
    return table


def package_of_any(x: Any) -> PackageObject:
    value = x.value
    if value is None:
        return package_of_none()
    if isinstance(value, bool):
        return package_of_bool(value)
    if isinstance(value, int):
        return package_of_int(value)
    if isinstance(value, float):
        return package_of_float(value)
    if isinstance(value, str):
        return package_of_str(value)
    if isinstance(value, Held[list[Any]]):
        return package_of_list(value.read())
    if isinstance(value, Held[dict[str, Any]]):
        return package_of_dict(value.read())
    if isinstance(value, Held[Kept]):
        raise TypeError(f"a {value.read().name()} inside an `Any` does not go into Python")
    return package_of_many(value)


def any_of_package(of: PackageObject, wanted: str) -> Any:
    kind = py_kind(of.at)
    if kind == 0:
        return Any(None)
    if kind == 1 or kind == INDEXED:
        return Any(int_of_package(of, wanted))
    if kind == 2:
        return Any(float_of_package(of, wanted))
    if kind == 3:
        return Any(py_truth(of.at) != 0)
    if kind == 4 or kind == 12:
        return Any(str_of_package(of, wanted))
    if kind == LIST:
        return any_of_rows(list_of_package(of, wanted))
    if kind == TUPLE:
        many: tuple[Any, ...] = many_of_package(of, wanted)
        return Any(many)
    if kind == DICT:
        return any_of_table(dict_of_package(of, wanted))
    if kind == 11:
        int_of_package(of, wanted)
    raise TypeError(f"expected a value of JSON, got {py_class(of.at)}")
