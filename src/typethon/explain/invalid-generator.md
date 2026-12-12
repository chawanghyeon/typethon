# invalid-generator

A generator is written in a shape typethon does not compile: `yield` in a function not annotated `Iterator[T]`, a return type `Iterator[T]` without `yield`, a `return` with a value, a `yield` whose value is used, or a generator that makes its own iterator again. A generator's iterator is a struct of its locals, so one that holds itself would have no size.

## Rejected

```python
from collections.abc import Iterator


def upto(n: int) -> Iterator[int]:
    i = 0
    while i < n:
        yield i
        i += 1
    return n


def main() -> None:
    for i in upto(3):
        print(i)


if __name__ == "__main__":
    main()
```

## Accepted

```python
from collections.abc import Iterator


def upto(n: int) -> Iterator[int]:
    i = 0
    while i < n:
        yield i
        i += 1


def main() -> None:
    for i in upto(3):
        print(i)


if __name__ == "__main__":
    main()
```
