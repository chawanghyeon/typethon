from configparser import ConfigParser


def main() -> None:
    cfg = ConfigParser()
    cfg.read_string("[a]\nx = 1\n")
    print(cfg.get("a", "y", fallback=None))


if __name__ == "__main__":
    main()
