class Gauge:
    def __init__(self) -> None:
        self.value: int | str = 1


def local(text: str) -> None:
    kept: int | str = 1
    kept = text + "!"
    print("local", kept)
    if text == "seven":
        kept = len(text)
    print("local", kept)


def field(text: str) -> None:
    gauge = Gauge()
    gauge.value = text + "?"
    print("field", gauge.value)
    gauge.value = len(text)
    print("field", gauge.value)


def item(texts: list[str]) -> None:
    held: list[int | str] = [text + "+" for text in texts]
    named: dict[str, int | str] = {text: text + "-" for text in texts}
    held[0] = len(texts)
    named["seven"] = len(texts)
    print(held, named)


def main() -> None:
    local("seven")
    local("eight")
    field("seven")
    item(["seven", "eight"])


if __name__ == "__main__":
    main()
