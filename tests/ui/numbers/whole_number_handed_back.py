def noted(value, log: list[str]):
    log.append("seen")
    return value


def main() -> None:
    log: list[str] = []
    print(noted(3, log))
    print(noted(2.5, log))
    print(noted(10, log), len(log))


if __name__ == "__main__":
    main()
