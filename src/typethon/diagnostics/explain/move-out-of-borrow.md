# move-out-of-borrow

A field, a list element, a borrowed variable or a parameter the function only reads cannot give away its value, since its owner still holds it. Copy it, or declare the parameter `own[...]`.

## Rejected

```python
from typethon import own


def keep(xs: own[list[int]]) -> int:
    return len(xs)


def count(rows: list[list[int]]) -> int:
    return keep(rows[0])


def main() -> None:
    print(count([[1]]))


if __name__ == "__main__":
    main()
```

## Accepted

```python
from typethon import own


def keep(xs: own[list[int]]) -> int:
    return len(xs)


def count(rows: list[list[int]]) -> int:
    return keep(rows[0].copy())


def main() -> None:
    print(count([[1]]))


if __name__ == "__main__":
    main()
```
