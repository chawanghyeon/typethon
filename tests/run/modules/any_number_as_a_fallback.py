import configparser
import csv

LOWEST = -1.7976931348623157e308


class Plain(configparser.ConfigParser):
    def optionxform(self, optionstr: str) -> str:
        return optionstr

    def number(self, name: str) -> int:
        return super().getint("range", name, fallback=-9223372036854775807)


def limit(cfg: configparser.ConfigParser, section: str, name: str) -> float:
    return cfg.getfloat(section, name, fallback=LOWEST)


def main() -> None:
    cfg = configparser.ConfigParser()
    cfg.read_string("[range]\nhigh = 2.5\n")
    for section, name in (("range", "high"), ("range", "low"), ("other", "low")):
        print(name, limit(cfg, section, name) == LOWEST)
    print(cfg.getint("range", "count", fallback=-9223372036854775807))
    print(cfg.getboolean("range", "on", fallback=False), repr(cfg.get("range", "name", fallback="")))
    for section in ("range", "other"):
        try:
            print(cfg.getfloat(section, "low"))
        except configparser.Error as e:
            print(type(e).__name__, e)
    print(Plain().number("count"))
    print(csv.field_size_limit(-9223372036854775807), csv.field_size_limit())
    try:
        print(next(csv.reader(["a,b"])))
    except csv.Error as e:
        print(e)


if __name__ == "__main__":
    main()
