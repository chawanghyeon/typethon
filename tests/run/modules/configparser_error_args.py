import configparser


def read(text: str, option: str) -> str:
    cfg = configparser.ConfigParser()
    cfg.read_string(text)
    return cfg.get("a", option)


def added(name: str) -> None:
    cfg = configparser.ConfigParser()
    cfg.add_section(name)
    cfg.add_section(name)


def lookups(text: str) -> None:
    try:
        read(text, "x")
    except configparser.InterpolationMissingOptionError as e:
        print("missing", e.args)
    except configparser.InterpolationSyntaxError as e:
        print("syntax", e.args)
    except configparser.InterpolationDepthError as e:
        print("depth", e.args)
    except configparser.NoSectionError as e:
        print("section", e.args)
    except configparser.NoOptionError as e:
        print("option", e.args)


def layouts(text: str) -> None:
    try:
        read(text, "x")
    except configparser.DuplicateOptionError as e:
        print("option", e.args)
    except configparser.DuplicateSectionError as e:
        print("section", e.args)
    except configparser.MissingSectionHeaderError as e:
        print("header", e.args)
    except configparser.ParsingError as e:
        print("parsing", e.args, len(e.errors))


def main() -> None:
    for text in ("[a]\nx = %(no)s\n", "[a]\nx = %q\n", "[a]\nx = %(x)s\n", "[b]\n", "[a]\n"):
        lookups(text)
    for text in ("[a]\nx = 1\nx = 2\n", "[a]\n[a]\n", "x = 1\n", "[a]\nnothing here\nx = 1\n!!\n"):
        layouts(text)
    try:
        added("a")
    except configparser.DuplicateSectionError as e:
        print(e.args, e)


if __name__ == "__main__":
    main()
