def quiet(k: int) -> None:
    print("quiet", k)


def loud(k: int) -> int:
    return k


def pick(k: int) -> int | None:
    if k > 1:
        return quiet(k)
    return loud(k)


def main() -> None:
    print(pick(1), pick(2))


if __name__ == "__main__":
    main()
