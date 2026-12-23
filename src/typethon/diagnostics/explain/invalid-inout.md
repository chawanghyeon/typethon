# invalid-inout

The argument of a parameter written `inout[...]` is a place the caller can see change: a variable, a field or a list element, never a temporary value or a default. A parameter whose body changes it without that annotation takes a temporary value too.

## Rejected

```python
from typethon import inout


def grow(xs: inout[list[int]]) -> None:
    xs.append(1)


def main() -> None:
    grow([1])


if __name__ == "__main__":
    main()
```

## Accepted

```python
from typethon import inout


def grow(xs: inout[list[int]]) -> None:
    xs.append(1)


def main() -> None:
    ys = [1]
    grow(ys)
    print(ys)


if __name__ == "__main__":
    main()
```
