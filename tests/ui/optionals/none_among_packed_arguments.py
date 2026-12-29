import argparse
import os
from pathlib import Path


def shown(*parts: str) -> str:
    return "/".join(parts)


def given(flag: str | None) -> int:
    xs: list[str] = [flag]
    return len(xs)


def keyed(flag: str | None) -> int:
    found: dict[str, str] = {"a": flag}
    return len(found)


def opened(args: argparse.Namespace) -> str:
    return Path("x", args.path).name


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path")
    args = parser.parse_args(["--path", "a/b.txt"])
    path = Path(args.path)
    print(path.name, opened(args))
    print(given("a"), keyed("b"))
    home = os.environ.get("PATH")
    print(len(shown("a", home)) > 2)
    print(shown(1))


if __name__ == "__main__":
    main()
