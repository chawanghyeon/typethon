# invalid-type-form

The annotation is not a type typethon knows: an unknown name, `object`, a union of types CPython cannot tell apart, such as `list[int] | list[str]`, a protocol that is not the type of a parameter, `Final` outside a constant, or a quoted annotation that does not parse.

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
