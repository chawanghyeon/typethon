# lent-function

A function value is used where typethon cannot keep it safe or cannot know its types: a lambda or a builtin with no `Callable[...]` to take its parameter types from, a generator, a coroutine, a function with an `inout` parameter or one that returns `borrow[...]` used as a value, a generic function used as a value, a method kept for later of an object the function only borrows, or a function value declared `inout`. A function value is owned like any other value, made from a `def`, a nested function, a lambda, a class, a method or a builtin such as `len` where a `Callable[...]` is expected; it is lent to a `Callable[...]` parameter as Rust lends a closure as `&dyn Fn`.

## Rejected

```python
def main() -> None:
    double = lambda n: n * 2
    print(double(2))


if __name__ == "__main__":
    main()
```

## Accepted

```python
from collections.abc import Callable


def main() -> None:
    double: Callable[[int], int] = lambda n: n * 2
    print(double(2))


if __name__ == "__main__":
    main()
```
