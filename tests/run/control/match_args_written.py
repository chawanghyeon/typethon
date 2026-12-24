from dataclasses import dataclass


class Version:
    __match_args__ = ("major", "minor")

    def __init__(self, major: int, minor: int, label: str) -> None:
        self.label: str = label
        self.major: int = major
        self.minor: int = minor


class Named(Version):
    __match_args__ = ("label",)


@dataclass
class Point:
    __match_args__ = ("y",)

    x: int
    y: int


def shown(v: Version) -> str:
    match v:
        case Version(1):
            return "first"
        case Version(major, 0):
            return f"start of {major}"
        case Version(major, minor, label=label):
            return f"{major}.{minor} {label}"


def named(n: Named) -> str:
    match n:
        case Named("beta"):
            return "a beta"
        case Named(label):
            return label


def main() -> None:
    print(shown(Version(1, 5, "a")), shown(Version(2, 0, "b")), shown(Version(3, 4, "c")))
    print(named(Named(1, 2, "beta")), named(Named(1, 2, "final")))
    match Point(1, 2):
        case Point(y):
            print(y)
    print(Version(0, 1, "d").__class__.__name__)


if __name__ == "__main__":
    main()
