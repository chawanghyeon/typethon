from configparser import ConfigParser


def main() -> None:
    cfg = ConfigParser()
    cfg.read_string("[a]\nx = 1\n")
    cfg["a"]["x"] = "2"
    print(cfg.get("a", "x"))


if __name__ == "__main__":
    main()
