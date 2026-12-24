def f(s: str) -> None:
    try:
        print(s[0])
    except GeneratorExit:
        print("none")


def main() -> None:
    f("")


if __name__ == "__main__":
    main()
