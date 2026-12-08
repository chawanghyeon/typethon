# readonly-parameter

A parameter without `inout[...]` is read-only: CPython would show the change to the caller, so a function that changes its argument says so in its signature.

## Rejected

```python
def grow(xs: list[int]) -> None:
    xs.append(1)


def main() -> None:
    ys: list[int] = []
    grow(ys)
    print(ys)


if __name__ == "__main__":
    main()
```

## Accepted

```python
from typethon import inout


def grow(xs: inout[list[int]]) -> None:
    xs.append(1)


def main() -> None:
    ys: list[int] = []
    grow(ys)
    print(ys)


if __name__ == "__main__":
    main()
```
