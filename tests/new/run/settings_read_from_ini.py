import configparser
import tempfile
from pathlib import Path


def main() -> None:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.ini"
        p.write_text("[a]\nx = 1\n[b]\ny=%(x)s\nx=3")
        cfg = configparser.ConfigParser()
        print(len(cfg.read(p)), len(cfg.read(str(p))), cfg.read([str(p), "/no/such"]) == [str(p)], cfg.read("/no/such"))
        print(cfg.get("a", "z", fallback=None), cfg.getint("a", "z", fallback=None), cfg.getint("a", "x", fallback=None))
        print([(name, dict(part)) for name, part in cfg.items()], list(cfg), cfg.keys() == cfg.keys())
        raw = configparser.ConfigParser(interpolation=None)
        raw.read_string("[a]\nx=%d")
        print(raw["a"]["x"], "a" in raw, "c" in raw)
        print(raw.default_section, dict(cfg["b"]), dict(raw["a"]), {**cfg["a"]})


if __name__ == "__main__":
    main()
