from dataclasses import dataclass


@dataclass
class Loud:
    name: str
    size: int

    def __del__(self) -> None:
        print("del", self.name)


def make(size: int) -> Loud:
    return Loud(f"loud {size}", size)


def checked(size: int) -> bool:
    if size > 2:
        raise ValueError(f"too big: {size}")
    return size == 2


def tried(size: int) -> str:
    word = "none"
    try:
        match make(size):
            case Loud(size=k) if checked(k):
                word = "two"
            case Loud(name=x):
                word = x
        print("matched")
    except ValueError as e:
        print("caught", e)
    print("leaving", size)
    return word


def repeated() -> None:
    for size in (3, 1, 4):
        try:
            try:
                match make(size):
                    case Loud(size=k) if checked(k):
                        print("two")
                    case Loud(name=x):
                        print("other", x)
            except KeyError:
                print("never")
        except ValueError as e:
            print("caught", e)
        print("after", size)


def main() -> None:
    for size in (1, 2, 3):
        print(tried(size))
    repeated()
    print("end")


if __name__ == "__main__":
    main()
