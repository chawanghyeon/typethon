import math
from typing import NewType, TypeVar

from typethon import borrow

WEB_CACHE: dict[str, int] = {}
WEB_HITS = 0
WEB_LEVEL = 2 if math.pi > 3 else 1
WebhookId = NewType("WebhookId", int)
UrlText = NewType("UrlText", str)
SqlValue = TypeVar("SqlValue")
HttpCodes = dict[int, str]


def remember(key: str, value: int) -> None:
    global WEB_CACHE, WEB_HITS
    WEB_CACHE[key] = value
    WEB_HITS += 1


def shown(number: WebhookId, url: UrlText) -> str:
    WEB_HITS = "local"
    return f"{number}: {url} {WEB_HITS}"


def first(values: list[SqlValue]) -> borrow[SqlValue]:
    return values[0]


def main() -> None:
    codes: HttpCodes = {200: "OK"}
    remember("a", 1)
    remember("b", 2)
    print(WEB_CACHE, WEB_HITS, WEB_LEVEL, codes)
    print(shown(WebhookId(3), UrlText("/hook")), first(["x", "y"]), [WEB_HITS for WEB_HITS in range(2)])


if __name__ == "__main__":
    main()
