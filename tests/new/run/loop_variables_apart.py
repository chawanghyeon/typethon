class Noisy:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("end of", self.name)


def made(name: str) -> Noisy:
    return Noisy(name)


def main() -> None:
    for item in [1, 2]:
        print(item + 1)
    for item in ["a", "b"]:
        print(item + "!")
    if len("a") == 1:
        kept = made("first")
        print(kept.name)
    if len("b") == 1:
        kept = made("second")
        print(kept.name)
    print("done")


if __name__ == "__main__":
    main()
