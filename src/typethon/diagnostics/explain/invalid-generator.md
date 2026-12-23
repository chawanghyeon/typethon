# invalid-generator

A generator is written in a shape typethon does not compile: `yield` in a function annotated with a type other than `Iterator[T]` or `Generator[T]` (`AsyncIterator[T]` or `AsyncGenerator[T]` for an `async def`), a return type `Iterator[T]` without `yield`, a `return` with a value, or a `yield` whose value is used.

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
