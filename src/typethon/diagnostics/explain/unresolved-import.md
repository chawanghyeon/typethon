# unresolved-import

The module or name is neither one typethon provides nor a file of the program. The message lists the names the module provides, or modules typethon has, and gives the reason and what to write instead for common ones it lacks, such as `threading` and `pickle`. The language reference describes each module: parts of the standard library, such as `asyncio`, `collections`, `datetime`, `json`, `math`, `os`, `re` and `sqlite3`, and packages such as `fastapi`, `pydantic` and `httpx`.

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
