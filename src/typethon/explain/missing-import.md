# missing-import

A name CPython looks up must be imported where CPython looks it up: `dataclass`, `inout`, `own`, `Self`, `Final`, `copy` and `math` each need their import, or CPython raises `NameError`.

## Rejected

```python
@dataclass
class P:
    x: int


def main() -> None:
    print(P(1).x)


if __name__ == "__main__":
    main()
```

## Accepted

```python
from dataclasses import dataclass


@dataclass
class P:
    x: int


def main() -> None:
    print(P(1).x)


if __name__ == "__main__":
    main()
```
