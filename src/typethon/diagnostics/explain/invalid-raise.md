# invalid-raise

`raise` takes an exception class, a call of it or an exception value, and `from` an exception or `None`. A builtin exception holds at most one argument: a str message, the missing key of a `KeyError`, or the exit code of a `SystemExit`; an exception class of the program takes what its `__init__` does. A bare `raise` belongs inside `except`.

## Rejected

```python
def f() -> None:
    raise


def main() -> None:
    f()


if __name__ == "__main__":
    main()
```

## Accepted

```python
def f() -> None:
    raise ValueError("bad")


def main() -> None:
    try:
        f()
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
```
