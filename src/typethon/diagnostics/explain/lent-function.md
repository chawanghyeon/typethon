# lent-function

A function value is used where typethon cannot keep it safe or cannot know its types: a lambda with no `Callable[...]` to take its parameter types from, a builtin such as `len`, a method, a generator or a coroutine used as a value, or a function value declared `inout`. A function value is owned like any other value, made from a `def`, a nested function or a lambda where a `Callable[...]` is expected; it is lent to a `Callable[...]` parameter as Rust lends a closure as `&dyn Fn`.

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
