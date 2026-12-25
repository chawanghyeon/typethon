# invalid-inout

The argument of a parameter written `inout[...]` is what the function changes: a variable, a field, a list element, or a new value that only the call holds. Such a parameter has no default other than `sys.stdin`, `sys.stdout` and `sys.stderr`, because CPython would keep the changes of one call for the next, and the result of `get` with a default is refused, because the change is lost when the key is missing.

## Rejected

```python
from typethon import inout


def grow(xs: inout[list[int]] = []) -> None:
    xs.append(1)


def main() -> None:
    grow()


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
