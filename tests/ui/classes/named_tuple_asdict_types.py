from typing import NamedTuple


class Link(NamedTuple):
    scheme: str
    port: int
    secure: bool
    host: str | None


class Mixed(NamedTuple):
    whole: int
    part: float


def looped(link: Link) -> None:
    for name, value in link._asdict().items():
        if value:
            print(name, value)


def by_key(link: Link) -> None:
    print(link._asdict()["port"])


def named(link: Link) -> None:
    held = link._asdict()
    for name, value in held.items():
        print(name, value)


def mixed(both: Mixed) -> None:
    held = both._asdict()
    print(held["whole"])


def main() -> None:
    link = Link("https", 443, True, None)
    looped(link)
    by_key(link)
    named(link)
    mixed(Mixed(1, 2.5))


if __name__ == "__main__":
    main()
