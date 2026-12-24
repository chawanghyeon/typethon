class Registry:
    known = {}

    def size(self) -> int:
        return len(self.known)


def main() -> None:
    print(Registry().size())


if __name__ == "__main__":
    main()
