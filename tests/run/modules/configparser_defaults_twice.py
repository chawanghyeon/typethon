import configparser


def main() -> None:
    twice = {"Name": "first", "name": "second"}
    try:
        print(configparser.ConfigParser(twice).defaults())
    except configparser.DuplicateOptionError as error:
        print(error, "|", error.section, error.option, error.source, error.lineno)
    try:
        print(configparser.ConfigParser(twice, default_section="base", interpolation=None).defaults())
    except configparser.DuplicateOptionError as error:
        print(error)
    loose = configparser.ConfigParser(twice, strict=False)
    loose.read_string("[a]\nx = %(NAME)s\n")
    print(loose.defaults(), loose.get("a", "x"))
    print(configparser.RawConfigParser(twice).defaults())
    print(configparser.ConfigParser({"Name": "first", "Other": "second"}).defaults())


if __name__ == "__main__":
    main()
