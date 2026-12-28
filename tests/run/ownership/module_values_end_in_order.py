class Guard:
    def __init__(self, at: int) -> None:
        self.at: int = at

    def __del__(self) -> None:
        print("close", label(self.at))


KEPT: list[Guard] = []
NAMES = ["first", "second"]


def label(at: int) -> str:
    return NAMES[at].upper()


def main() -> None:
    global KEPT
    KEPT.append(Guard(1))
    print("end", label(0), len(KEPT))


if __name__ == "__main__":
    main()
