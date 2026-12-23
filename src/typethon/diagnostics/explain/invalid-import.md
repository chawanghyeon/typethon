# invalid-import

A name of `contextlib`, `typethon` or a library module such as `itertools` is imported under its own name, so that every reader, and the compiler, knows what `contextmanager` or `inout` means without following an alias. A name of `typing`, `datetime`, `enum`, `dataclasses`, `decimal`, `uuid` or `collections.abc`, and one of another file of the program, may take an alias. The code also names an import CPython would refuse, such as a relative import outside a package or an import cycle that reaches a name before it is defined.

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
