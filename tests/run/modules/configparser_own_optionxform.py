import configparser

TEXT = "[DEFAULT]\nRoot = /srv\n[s]\nKey = Upper\nkey = lower\nBoth = %(Key)s-%(key)s\nPath = %(Root)s/%%(Key)s\n"


class Exact(configparser.ConfigParser):
    def optionxform(self, optionstr: str) -> str:
        return optionstr


class Dashed(configparser.ConfigParser):
    def optionxform(self, optionstr: str) -> str:
        return optionstr.replace("-", "_")


def main() -> None:
    cfg = Exact({"Base": "1", "base": "2"})
    cfg.read_string(TEXT)
    print(cfg.options("s"), cfg.defaults())
    print(cfg.get("s", "Key"), cfg.get("s", "key"), cfg.get("s", "Both"), cfg.items("s"))
    section = cfg["s"]
    print(section["Key"], section["key"], "KEY" in section, "Key" in section, section.get("BOTH", "none"))
    print(section["Both"], section["Path"], section["Base"], section["base"])
    print(list(section.items()), list(section.values()))
    try:
        print(section["KEY"])
    except KeyError as e:
        print("no", e)
    lowered = configparser.ConfigParser({"Base": "1"})
    lowered.read_string("[s]\nKey = %(BASE)s\n")
    print(lowered["s"]["KEY"], "Base" in lowered["s"], lowered.get("s", "key"), lowered.defaults())
    dashed = Dashed()
    dashed.read_string("[s]\nlog-level = 3\nshown = <%(log-level)s>\n")
    print(dashed.options("s"), dashed.get("s", "log-level"), dashed.get("s", "shown"))
    part = dashed["s"]
    print([part[name] for name in part], part.getint("log_level"))


if __name__ == "__main__":
    main()
