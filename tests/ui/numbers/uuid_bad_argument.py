from uuid import UUID


def main() -> None:
    print(UUID(5))
    print(UUID("a").foo)


if __name__ == "__main__":
    main()
