# invalid-export

A function an extension module exports must take arguments Python can pass. An `inout` list, dict or set is copied into the module and written back into the caller's object after the call, so its items must be values that never change, such as numbers, texts and tuples of them: written back, a list inside a list would be a new list, and a name the caller has for the old one would miss the change. An `inout` number or text cannot reach the caller's variable at all. A `Callable` parameter takes any Python callable, and a function of the module may be returned to Python unless its `Callable` has `inout` or `own`.

## Rejected

```python module
from typethon import inout


def grow(rows: inout[list[list[int]]]) -> None:
    rows.append([1])
```

## Accepted

```python module
from typethon import inout


def grow(row: inout[list[int]]) -> None:
    row.append(1)
```
