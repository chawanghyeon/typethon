def f(s: str) -> None:
    try:
        print(len(s))
    finally:
        print("done")


def main() -> None:
    f("")


if __name__ == "__main__":
    main()
