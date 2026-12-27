# invalid-import

A name of `contextlib` or `typethon` is imported under its own name, so that every reader, and the compiler, knows what `contextmanager` or `inout` means without following an alias. A name of any other module, and one of another file of the program, may take an alias. The whole program is compiled at once, so an import inside a function is accepted where it could stand at the top of the file: every use of its names follows it in the same block, and loading its file shows and computes nothing. The fix moves any other one to the top. The code also names an import CPython would refuse, such as a relative import outside a package or an import cycle that reaches a name before it is defined, and a file that a module of `[tool.typethon] modules` imports, that is not listed itself and that would be loaded twice with a difference: once by Python and once in the compiled module.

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
