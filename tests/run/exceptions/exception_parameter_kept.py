def keep(exc: ValueError) -> list[ValueError]:
    return [exc]


def main() -> None:
    try:
        raise ValueError("x")
    except ValueError as err:
        print(keep(err))


if __name__ == "__main__":
    main()
