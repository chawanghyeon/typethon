from collections.abc import Iterator


from typethon import own


class Base:
    def pick(self, names: own[list[str]]) -> Iterator[str]:
        yield names[0]


class Last(Base):
    def pick(self, names: own[list[str]]) -> Iterator[str]:
        yield names[-1]


def main() -> None:
    held: list[Base] = [Base(), Last()]
    for one in held:
        for name in one.pick(["a", "b"]):
            print(name)


if __name__ == "__main__":
    main()
