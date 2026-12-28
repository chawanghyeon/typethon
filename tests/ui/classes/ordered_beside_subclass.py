from dataclasses import dataclass


@dataclass(order=True)
class Version:
    major: int
    minor: int = 0


class Newest(Version):
    def __lt__(self, other: "Newest") -> bool:  # type: ignore
        return (self.major, self.minor) > (other.major, other.minor)

    def __repr__(self) -> str:
        return "*" + super().__repr__()


def main() -> None:
    plain = sorted([Version(2), Version(1, 5), Version(1)])
    plain.sort()
    print([(v.major, v.minor) for v in plain], Newest(1) < Newest(2))


if __name__ == "__main__":
    main()
