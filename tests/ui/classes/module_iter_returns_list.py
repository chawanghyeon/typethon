class Words:
    def __init__(self, text: str) -> None:
        self.text: str = text

    def __iter__(self) -> list[str]:
        return self.text.split()
