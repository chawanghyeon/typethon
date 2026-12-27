# move-out-of-borrow

A field, a list element, a borrowed variable or a parameter the function only reads cannot give away its value, since its owner still holds it. Copy it, or declare the parameter `own[...]`. A function that returns a part of what it was given, or of a module value, declares the result `borrow[...]`, and its caller then borrows what it passed or the module value. A new list of items that belong to someone else has no such form, so the function returns `copy.deepcopy(...)` of it. In a generic function a value of type `T` follows the same rule, whatever types the calls pass, because `T` stands for every type.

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
