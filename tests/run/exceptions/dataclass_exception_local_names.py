from dataclasses import dataclass


@dataclass
class BadLine(Exception):
    text: str
    line: int

    def __post_init__(self) -> None:
        text = self.text.strip()
        super().__init__(f"line {self.line}: {text}")


def main() -> None:
    try:
        raise BadLine(" x ", 3)
    except BadLine as e:
        print(e, f"[{e.text}]", e.line)


if __name__ == "__main__":
    main()
