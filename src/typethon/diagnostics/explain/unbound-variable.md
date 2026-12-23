# unbound-variable

The variable may be read before any assignment reaches it, as when a loop runs no time, or after CPython deleted it, as a caught exception's name at the end of its `except` block; in `__init__`, a field may be unassigned when `__init__` returns, or `self` is used whole before every field is assigned. A path that ends in a call of a function annotated `-> NoReturn` does not count.

## Rejected

```python
def main() -> None:
    xs: list[int] = []
    for x in xs:
        y = x
    print(y)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    xs: list[int] = []
    y = 0
    for x in xs:
        y = x
    print(y)


if __name__ == "__main__":
    main()
```
