# lent-function

A function value is used where typethon cannot keep it safe: stored in a variable, a list or a field, returned, printed, or declared `inout` or `own`. A function value is lent to the call it is passed to, as Rust lends a closure as `&dyn Fn`: it points at the variables it reads in the function that made it, so it lives no longer than that call, and a `Callable[...]` is only the type of a parameter.

## Rejected

```python
from collections.abc import Callable


def twice(f: Callable[[int], int], x: int) -> int:
    g = f
    return g(g(x))


def main() -> None:
    step = 3

    def add(n: int) -> int:
        return n + step

    print(twice(add, 1))


if __name__ == "__main__":
    main()
```

## Accepted

```python
from collections.abc import Callable


def twice(f: Callable[[int], int], x: int) -> int:
    return f(f(x))


def main() -> None:
    step = 3

    def add(n: int) -> int:
        return n + step

    print(twice(add, 1))


if __name__ == "__main__":
    main()
```
