# unresolved-import

The module or name is neither one typethon provides nor a file of the program. The message lists the names the module provides, and gives the reason and what to write instead for common ones it lacks, such as `threading` and `pickle`. The language reference has a table of the modules, with what differs from CPython and what to write in place of a refused name.

The modules it has: `__future__`, `abc`, `anyio`, `argparse`, `ast`, `asyncio`, `atexit`, `base64`, `bcrypt`, `binascii`, `bisect`, `calendar`, `codecs`, `collections`, `collections.abc`, `configparser`, `contextlib`, `contextvars`, `copy`, `csv`, `dataclasses`, `datetime`, `decimal`, `difflib`, `dotenv`, `email`, `email.encoders`, `email.errors`, `email.header`, `email.message`, `email.mime.application`, `email.mime.base`, `email.mime.multipart`, `email.mime.text`, `email.utils`, `enum`, `errno`, `fastapi`, `fnmatch`, `fractions`, `functools`, `getpass`, `glob`, `gzip`, `hashlib`, `heapq`, `hmac`, `html`, `html.parser`, `http`, `http.client`, `http.server`, `httpx`, `httpx2`, `importlib.metadata`, `inspect`, `io`, `ipaddress`, `itertools`, `jose`, `json`, `jwt`, `keyword`, `locale`, `logging`, `math`, `mimetypes`, `operator`, `os`, `os.path`, `passlib.context`, `pathlib`, `platform`, `posixpath`, `pprint`, `pwdlib`, `pydantic`, `pydantic_settings`, `random`, `re`, `requests`, `requests.auth`, `requests.exceptions`, `requests.models`, `requests.sessions`, `secrets`, `shlex`, `shutil`, `signal`, `smtplib`, `socket`, `sqlite3`, `sqlmodel`, `ssl`, `starlette`, `stat`, `statistics`, `string`, `struct`, `subprocess`, `sys`, `tarfile`, `tempfile`, `textwrap`, `time`, `tomllib`, `typethon`, `typing`, `unicodedata`, `urllib.error`, `urllib.parse`, `urllib.request`, `urllib.robotparser`, `uuid`, `uvicorn`, `warnings`, `webbrowser`, `xml.etree.ElementTree`, `xml.sax.saxutils`, `zipfile`, `zlib`, `zoneinfo`.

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
