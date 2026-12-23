# invalid-import

A name is imported under its own name, so that every reader, and the compiler, knows what `contextmanager` or `inout` means without following an alias.

## Rejected

```python
from contextlib import contextmanager as cm


def main() -> None:
    print(1)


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
