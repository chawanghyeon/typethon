from typing import Any


def rev(events: Any, rows: list[Any]) -> list[Any]:  # noqa: ANN401
    out: list[Any] = []
    for e in reversed(events):
        out.append(e["t"])
    return out + [e["t"] for e in reversed(rows)]


class Kinds:
    UUID = "u"
    NAME = "n"

    def show(self) -> str:
        return self.UUID + Kinds.NAME


def main() -> None:
    rows = [{"t": 1}, {"t": "b"}]
    print(rev(rows, list(rows)), Kinds().show())
    a, b, c = list(reversed("abc"))
    print(a, b, c)


if __name__ == "__main__":
    main()
