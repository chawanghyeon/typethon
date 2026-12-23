import configparser
from configparser import ConfigParser

from typethon import inout


def lookups(cfg: ConfigParser) -> None:
    try:
        cfg.get("nope", "x")
    except configparser.NoSectionError as e:
        print(type(e).__name__, e)
    try:
        cfg.get("a", "nope")
    except configparser.NoOptionError as e:
        print(type(e).__name__, e)


def interpolation(cfg: ConfigParser) -> None:
    try:
        cfg.get("a", "bad")
    except configparser.InterpolationMissingOptionError as e:
        print(type(e).__name__, e)
    try:
        cfg.get("a", "syntax")
    except configparser.InterpolationSyntaxError as e:
        print(type(e).__name__, e)
    try:
        cfg.get("a", "loop")
    except configparser.InterpolationDepthError as e:
        print(type(e).__name__, e)
    try:
        cfg.get("a", "bad")
    except configparser.InterpolationError as e:
        print("InterpolationError", e)
    try:
        cfg.getint("a", "word")
    except ValueError as e:
        print(type(e).__name__, e)
    try:
        cfg.getboolean("a", "word")
    except ValueError as e:
        print(type(e).__name__, e)


def changes(cfg: inout[ConfigParser]) -> None:
    try:
        cfg.add_section("a")
    except configparser.DuplicateSectionError as e:
        print(type(e).__name__, e)
    try:
        cfg.add_section("DEFAULT")
    except ValueError as e:
        print(type(e).__name__, e)
    try:
        cfg.set("a", "k", "50%")
    except ValueError as e:
        print(type(e).__name__, e)
    try:
        cfg.set("zzz", "k", "v")
    except configparser.NoSectionError as e:
        print(type(e).__name__, e)
    try:
        print(cfg["zzz"].get("x"))
    except KeyError:
        print("KeyError raised")


def reading() -> None:
    try:
        ConfigParser().read_string("[a]\nx = 1\n[a]\ny = 2\n")
    except configparser.DuplicateSectionError as e:
        print(type(e).__name__, e)
    try:
        ConfigParser().read_string("[a]\nx = 1\nx = 2\n")
    except configparser.DuplicateOptionError as e:
        print(type(e).__name__, e)
    try:
        ConfigParser().read_string("x = 1\n", source="inline.ini")
    except configparser.MissingSectionHeaderError as e:
        print(type(e).__name__, e)
    try:
        ConfigParser().read_string("[a]\nx = 1\njust a line\n = nothing\n")
    except configparser.ParsingError as e:
        print(type(e).__name__, e)
    try:
        ConfigParser().read_string("[a]\nx = 1\njust a line\n")
    except configparser.Error as e:
        print(type(e).__name__, e)


def main() -> None:
    cfg = ConfigParser()
    cfg.read_string(
        "[a]\nx = 1\nbad = %(missing)s\nsyntax = 5%\nloop = %(loop)s\nword = abc\n[b]\nz = 1\ny = %(z)s %%\n"
    )
    lookups(cfg)
    interpolation(cfg)
    changes(cfg)
    reading()
    print(cfg.get("b", "y"))


if __name__ == "__main__":
    main()
