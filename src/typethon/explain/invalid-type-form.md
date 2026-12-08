# invalid-type-form

The annotation is not a type typethon knows: an unknown name, a union other than `T | None`, `Final` outside a module constant, or a quoted annotation that does not parse.

## Rejected

```python
def f(n: Number) -> int:
    return n


def main() -> None:
    print(f(1))


if __name__ == "__main__":
    main()
```

## Accepted

```python
def f(n: int) -> int:
    return n


def main() -> None:
    print(f(1))


if __name__ == "__main__":
    main()
```
