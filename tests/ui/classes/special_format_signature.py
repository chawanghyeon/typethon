class Wide:
    def __format__(self, spec: int) -> str:
        return "x" * spec


class Counted:
    def __format__(self, spec: str) -> int:
        return len(spec)


class Loose:
    def __format__(self, spec) -> str:
        return "loose" + spec


class Bare:
    def __format__(self) -> str:
        return "bare"


def main() -> None:
    print(f"{Wide()} {Counted()} {Loose()} {Bare()}")


if __name__ == "__main__":
    main()
