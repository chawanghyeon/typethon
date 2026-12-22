import tomllib


def main() -> None:
    with open("config.toml") as f:
        print(tomllib.load(f))


if __name__ == "__main__":
    main()
