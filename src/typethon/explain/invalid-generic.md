# invalid-generic

A type variable, an abstract collection or a generic class is used where typethon cannot make a copy of the function or class for each type it is used with. A generic function names a type variable, `T = TypeVar("T")`, or takes a `Sequence[...]` or an `Iterable[...]` parameter. typethon checks its body once, with `T` standing for every type, so the body may only move, pass, return, store, compare with `==` and print a `T`, as mypy allows for an unbounded type variable; a `T` bound to a class, `TypeVar("T", bound=Shape)`, also reads its fields and calls its methods. It then compiles one copy for each set of argument types a call passes, as Rust compiles a generic function. The argument types say what `T` is, so `T` must appear in a parameter, and a type variable cannot be called, tested with `isinstance` or used outside such a function. An `Iterable` is only looped over. A generic class, `class Stack(Generic[T])`, is compiled once per set of type arguments, so an annotation names them, `Stack[int]`, and a call names them or takes them from its arguments or from the variable it fills; a class extends a copy, `class IntStack(Stack[int])`, or stays generic, `class NamedStack(Stack[T])`, and never the bare class. A method that takes a type variable of its own is generic as a function is, but it is not called on an object lent as its base, whose subclasses each compile their own copies, and `__init__` takes none, as each field has one type.

## Rejected

```python
from collections.abc import Iterable


def average(xs: Iterable[int]) -> int:
    return sum(xs) // len(xs)


def main() -> None:
    print(average([1, 2, 3]))


if __name__ == "__main__":
    main()
```

## Accepted

```python
from typing import TypeVar

T = TypeVar("T")


def count(xs: list[T], target: T) -> int:
    n = 0
    for x in xs:
        if x == target:
            n += 1
    return n


def main() -> None:
    print(count([1, 2, 1], 1), count(["a"], "b"))


if __name__ == "__main__":
    main()
```
