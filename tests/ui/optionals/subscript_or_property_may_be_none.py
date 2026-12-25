import re


class Account:
    def __init__(self, names: list[str]) -> None:
        self.names = names

    @property
    def first(self) -> str | None:
        return self.names[0] if self.names else None


def upper(text: str) -> str:
    return text.upper()


def code_of(text: str) -> str:
    m = re.match(r"(?P<code>\d+)?", text)
    assert m is not None
    return upper(m["code"])


def first_of(account: Account) -> str:
    return upper(account.first)


def main() -> None:
    print(code_of("12"), first_of(Account(["ann"])))


if __name__ == "__main__":
    main()
