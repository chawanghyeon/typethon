# pinned-iterator

An iterator a generator call made is stored in a list, moved to another name, passed, returned or printed. Its locals may point at each other once it has started, so it stays in the variable or loop its call made, as Rust's `Pin` keeps a started future in place.

## Rejected

```python
from collections.abc import Iterator


def countdown(n: int) -> Iterator[int]:
    while n > 0:
        yield n
        n -= 1


def main() -> None:
    it = countdown(2)
    print(next(it))
    other = it
    print(next(other))


if __name__ == "__main__":
    main()
```

## Accepted

```python
from collections.abc import Iterator


def countdown(n: int) -> Iterator[int]:
    while n > 0:
        yield n
        n -= 1


def main() -> None:
    it = countdown(2)
    print(next(it))
    print(next(it))


if __name__ == "__main__":
    main()
```
