from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Url:
    path: str | None = None
    host: str | None = None

    def fill(self: inout[Self], rest: str, marks: list[str]) -> str:
        self.path = self.path or ""
        for mark in marks:
            if mark in rest:
                self.path = rest.partition(mark)[0]
                break
        if self.path.startswith("/"):  # noqa: FURB188
            self.path = self.path[1:]
        while self.path.endswith("/"):
            self.path = self.path[:-1]
        return self.path.upper()


@dataclass
class Trail:
    path: str | None = None
    steps: int = 2

    def step(self: inout[Self]) -> bool:
        self.steps -= 1
        return self.steps >= 0

    def walk(self: inout[Self]) -> str:
        self.path = self.path or "a/"
        while self.path is not None and self.path.endswith("/") and self.step():
            self.path = None if self.steps == 0 else "b/"
        return "gone" if self.path is None else self.path


def renamed(names: list[str | None]) -> list[str]:
    url = Url(host="first")
    url.host = url.host or "none"
    found = [url.host.upper()]
    for name in names:
        url = Url(host=name)
        found.append(url.host.upper() if url.host else "none")
    return found


def named(url: inout[Url], wanted: bool) -> int:
    url.host = url.host if url.host else "localhost"  # noqa: FURB110
    if wanted:
        url.host = url.host + ".example"
    return len(url.host)


def main() -> None:
    url = Url()
    first = url.fill("/a/b//?q", ["#", "?"])
    print(first, url)
    second = url.fill("none", ["#"])
    print(second, url)
    print(named(url, True))
    print(named(url, False), url)
    print(Trail().walk(), Trail("c").walk(), renamed(["x", None]))
    empty = Url(host="h")
    print(empty.fill("", []) == "", empty)


if __name__ == "__main__":
    main()
