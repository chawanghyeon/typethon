from configparser import ConfigParser


def main() -> None:
    cfg = ConfigParser()
    cfg.read_string("[a]\nx = 1\n")
    print(cfg.getint("a", "y", fallback="7"))
    print(cfg.getfloat("a", "y", fallback=2))
    print(cfg.getboolean("a", "y", fallback=None))
    cfg.set("a", "x")


if __name__ == "__main__":
    main()
