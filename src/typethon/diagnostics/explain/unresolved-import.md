# unresolved-import

The module or name is neither one typethon provides nor a file of the program. The message lists the names the module provides, and gives the reason and what to write instead for common ones it lacks, such as `threading` and `pickle`. The language reference has a table of the modules, with what differs from CPython and what to write in place of a refused name.

The modules it has: `__future__`, `abc`, `anyio`, `argparse`, `asyncio`, `base64`, `bcrypt`, `bisect`, `calendar`, `collections`, `collections.abc`, `configparser`, `contextlib`, `copy`, `csv`, `dataclasses`, `datetime`, `decimal`, `enum`, `fastapi`, `fnmatch`, `fractions`, `functools`, `getpass`, `glob`, `gzip`, `hashlib`, `heapq`, `hmac`, `httpx`, `io`, `itertools`, `jose`, `json`, `jwt`, `logging`, `math`, `operator`, `os`, `os.path`, `passlib.context`, `pathlib`, `platform`, `pwdlib`, `pydantic`, `pydantic_settings`, `random`, `re`, `requests`, `secrets`, `shutil`, `signal`, `sqlite3`, `sqlmodel`, `starlette`, `stat`, `statistics`, `string`, `struct`, `subprocess`, `sys`, `tempfile`, `textwrap`, `time`, `tomllib`, `typethon`, `typing`, `urllib.parse`, `urllib.request`, `uuid`, `uvicorn`, `zlib`, `zoneinfo`.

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
