# deprecated-alias

`typing.List`, `Dict`, `Set` and `Tuple` are deprecated since Python 3.9 (PEP 585); the builtin `list`, `dict`, `set` and `tuple` take type arguments themselves.

## Rejected

```python
from typing import List


def total(xs: List[int]) -> int:
    return sum(xs)


def main() -> None:
    print(total([1, 2]))


if __name__ == "__main__":
    main()
```

## Accepted

```python
def total(xs: list[int]) -> int:
    return sum(xs)


def main() -> None:
    print(total([1, 2]))


if __name__ == "__main__":
    main()
```
