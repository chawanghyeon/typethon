class Counter:
    count = 0

    def bump(self) -> int:
        self.count += 1
        return self.count


def main() -> None:
    print(Counter().bump())


if __name__ == "__main__":
    main()
