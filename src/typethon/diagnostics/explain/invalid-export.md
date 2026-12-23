# invalid-export

A function an extension module exports must take arguments Python can pass: an `inout` parameter that is not a class instance cannot show its change to the Python caller, since the module converts the caller's list into a value of its own at the call.

## Rejected

```python module
from typethon import inout


def grow(xs: inout[list[int]]) -> None:
    xs.append(1)
```

## Accepted

```python module
def grown(xs: list[int]) -> list[int]:
    ys = xs.copy()
    ys.append(1)
    return ys
```
