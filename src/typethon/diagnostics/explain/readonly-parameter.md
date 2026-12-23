# readonly-parameter

A parameter is read-only: the first line of a function says what it does to the values it is given, so a caller knows without reading the body. A function that changes a parameter in place writes `inout[...]`, a method that changes its object writes `self: inout[Self]`, and a function that keeps a parameter, in a field, a list or a new object, writes `own[...]`. `typethon check --fix` writes these. Giving a parameter such as a list a whole new value changes nothing for the caller in CPython, so the new value takes a name of its own.

## Rejected

```python
def add_total(xs: list[int]) -> None:
    xs.append(sum(xs))


def main() -> None:
    xs = [3, 1, 2]
    add_total(xs)
    print(xs)


if __name__ == "__main__":
    main()
```

## Accepted

```python
from typethon import inout


def add_total(xs: inout[list[int]]) -> None:
    xs.append(sum(xs))


def main() -> None:
    xs = [3, 1, 2]
    add_total(xs)
    print(xs)


if __name__ == "__main__":
    main()
```
