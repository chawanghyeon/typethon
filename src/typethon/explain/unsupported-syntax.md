# unsupported-syntax

The construct is valid Python that typethon does not compile, such as `nonlocal`, `**kwargs` or a `return` inside `finally`. Write it with the constructs typethon supports.

## Rejected

```python
def first(xs: list[int]) -> int:
    try:
        return xs[0]
    finally:
        return 0


def main() -> None:
    print(first([1]))


if __name__ == "__main__":
    main()
```

## Accepted

```python
def first(xs: list[int]) -> int:
    try:
        return xs[0]
    except IndexError:
        return 0


def main() -> None:
    print(first([1]))


if __name__ == "__main__":
    main()
```
