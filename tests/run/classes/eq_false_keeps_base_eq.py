from dataclasses import dataclass


@dataclass
class Tag:  # noqa: PLW1641
    name: str

    def __eq__(self, other: "Tag") -> bool:  # type: ignore
        return self.name.lower() == other.name.lower()


@dataclass(eq=False)
class Colored(Tag):
    color: str = "red"


@dataclass
class Whole(Tag):
    color: str = "red"


@dataclass
class Sized:
    size: int = 1


class Starred:
    def __repr__(self) -> str:
        return "*"


class Counted(Sized, Starred):
    pass


class Hidden(Starred, Sized):
    pass


def main() -> None:
    a = Colored("Sky", "blue")
    b = Colored("sky", "grey")
    print(a == b, a != b, a == Colored("sea"))
    print(a)
    print([a] == [b])
    print(Whole("Sky") == Whole("sky"), Whole("Sky") == Whole("Sky"))
    print(Counted(2), Hidden(3))


if __name__ == "__main__":
    main()
