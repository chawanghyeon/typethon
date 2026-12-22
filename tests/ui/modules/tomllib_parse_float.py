import tomllib


def main() -> None:
    print(tomllib.loads("a = 1.5", parse_float=str))


if __name__ == "__main__":
    main()
