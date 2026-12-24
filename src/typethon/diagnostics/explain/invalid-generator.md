# invalid-generator

A generator is written in a shape typethon does not compile: `yield` in a function annotated with a type other than `Iterator[T]` or `Generator[T, None, R]` (`AsyncIterator[T]` or `AsyncGenerator[T]` for an `async def`), such a return type without `yield`, a `return` with a value under `Iterator[T]`, a `yield` whose value is used, `yield from` inside a larger expression, or `send`, `throw` or `close` of a generator.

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
from collections.abc import Generator, Iterator


def upto(n: int) -> Generator[int, None, int]:
    i = 0
    while i < n:
        yield i
        i += 1
    return n


def counted() -> Iterator[int]:
    n = yield from upto(3)
    print("count", n)


def main() -> None:
    for i in counted():
        print(i)


if __name__ == "__main__":
    main()
```
