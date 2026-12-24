import json
from collections import Counter
from dataclasses import asdict, dataclass, fields
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse, urlunparse

from typethon import inout


@dataclass
class Dealer:
    name: str
    raw: Any
    n: int = 1


NAMES = list(Dealer.__dataclass_fields__)


def https(url: str) -> str:
    parts = urlparse(url)
    return urlunparse(parts._replace(scheme="https", netloc="www.x.com"))


def first(text: str) -> Any:  # noqa: ANN401
    obj, end = json.JSONDecoder().raw_decode(text[2:])
    print(end)
    return obj


def when(last: Any) -> str:  # noqa: ANN401
    return datetime.fromtimestamp(last, tz=UTC).isoformat() if isinstance(last, (int, float)) else "-"


def old(table: inout[dict[str, dict[str, int] | None]], key: str) -> Counter[str]:
    return Counter(table.pop(key, None))


def note(meta: inout[dict[str, str]]) -> None:
    meta["a"] = "b"


def main() -> None:
    print(NAMES, [f.name for f in fields(Dealer)])
    print(https("http://a.b/c?d=1"), first('x={"a": 1} tail'), when(0), when("q"))
    print(asdict(Dealer("a", {"k": [1, None]})))
    print(old({"a": {"x": 2}}, "a"), old({}, "b"))
    d = {"z": "y"}
    note(d)
    print(d)


if __name__ == "__main__":
    main()
