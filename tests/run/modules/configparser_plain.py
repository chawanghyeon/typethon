import configparser

TEXT = """
[paths]
log = %(home)s/%Y.log
rate = 50%
"""


def shown(cfg: configparser.ConfigParser) -> None:
    print(cfg.get("paths", "log"), cfg["paths"]["rate"], cfg.items("paths"))


def main() -> None:
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_string(TEXT)
    shown(cfg)
    cfg.set("paths", "rate", "75%")
    print(cfg.get("paths", "rate"))
    strict = configparser.ConfigParser(strict=False, interpolation=None)
    strict.read_string(TEXT)
    shown(strict)
    expanding = configparser.ConfigParser()
    expanding.read_string(TEXT)
    try:
        print(expanding.get("paths", "rate"))
    except configparser.InterpolationSyntaxError as e:
        print(e)
    except configparser.Error as e:
        print("other", e)
    raw = configparser.RawConfigParser(interpolation=None)
    raw.read_string(TEXT)
    print(raw.get("paths", "rate"))


if __name__ == "__main__":
    main()
