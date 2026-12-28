import configparser


def main() -> None:
    cfg = configparser.ConfigParser()
    cfg.read_string("[DEFAULT]\nhost = localhost\n[web]\nurl = http://%(host)s:%(port)s\n")
    print(cfg.defaults(), cfg.has_option("web", "port"))
    base = cfg.defaults()
    base["port"] = "8080"
    print(cfg.get("web", "url"), cfg.options("web"))
    base = cfg.defaults()
    base["host"] = "example.org"
    print(base, len(base))
    print(cfg.get("web", "url"), cfg.has_option("web", "port"))
    kept = cfg.defaults().copy()
    cfg.set("DEFAULT", "host", "other")
    print(kept["host"], cfg.defaults()["host"])


if __name__ == "__main__":
    main()
