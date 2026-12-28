import configparser
import io
import sys


def loaded(text: str) -> configparser.ConfigParser:
    parser = configparser.ConfigParser()
    parser.read_string(text)
    return parser


class Settings:
    def __init__(self, text: str) -> None:
        self.parser: configparser.ConfigParser = loaded(text)

    def save(self) -> None:
        self.parser.write(sys.stdout)

    def text(self) -> str:
        out = io.StringIO()
        self.parser.write(out, space_around_delimiters=False)
        return out.getvalue()


def main() -> None:
    parser = loaded("[DEFAULT]\nroot = /srv\n[a]\npath: %(root)s/x\n  second\n")
    parser.set("a", "size", "3")
    parser.write(sys.stdout)
    settings = Settings("[b]\nempty =\nk = v\n")
    settings.save()
    print(repr(settings.text()))
    loaded("[c]\nx = 1\n").write(sys.stdout)


if __name__ == "__main__":
    main()
