# invalid-raise

`raise` takes an exception class or one call of it with at most one message, a bare `raise` belongs inside `except`, and a `KeyError` holds a key.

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
