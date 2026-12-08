# optional-value

A `T | None` value is used where a `T` is needed. Test it with `is not None` first, which narrows it to `T`, as mypy and pyright narrow it.

## Rejected

```python
def main() -> None:
    x: int | None = None
    print(x + 1)


if __name__ == "__main__":
    main()
```

## Accepted

```python
def main() -> None:
    x: int | None = None
    if x is not None:
        print(x + 1)


if __name__ == "__main__":
    main()
```
