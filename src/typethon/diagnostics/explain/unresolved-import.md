# unresolved-import

The module or name is not one typethon provides. A typethon program imports only `copy`, `math`, `from __future__ import annotations`, `from dataclasses import dataclass`, `from typethon import inout, own` and `from typing import Final, Optional, Self, Union`.

## Rejected

```python
import ctypes


def main() -> None:
    print(1)


if __name__ == "__main__":
    main()
```

## Accepted

```python
import math


def main() -> None:
    print(math.floor(1.5))


if __name__ == "__main__":
    main()
```
