from dataclasses import dataclass, field

from typethon import inout


@dataclass
class Client:
    queued: list[list[int]] = field(default_factory=list)
    names: dict[str, list[str]] = field(default_factory=dict)


def end(client: inout[Client]) -> int:
    requests = client.queued
    client.queued = []
    return sum(len(r) for r in requests)


def swept(client: inout[Client]) -> list[str]:
    held = client.names["a"]
    client.names["a"] = ["new"]
    return sorted(held)


def main() -> None:
    client = Client([[1], [2, 3]], {"a": ["y", "x"]})
    print(end(client), client.queued, swept(client), client.names)


if __name__ == "__main__":
    main()
