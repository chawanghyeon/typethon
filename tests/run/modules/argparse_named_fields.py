import argparse

FEATURES = ("fast", "safe")


def build() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fields")
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--safe", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--owner")
    return parser


def chosen(args: argparse.Namespace) -> list[str]:
    return [k for k in FEATURES if getattr(args, k)]


def main() -> None:
    parser = build()
    for argv in (["--safe", "--fast"], ["--fast", "--limit", "3"], ["--safe", "--owner", "me"]):
        args = parser.parse_args(argv)
        print(chosen(args))
        for name in ("limit", "owner"):
            value = getattr(args, name)
            if value is not None:
                print(name, value)
        for name, title in (("owner", "Owner"), ("missing", "Missing")):
            print(title, hasattr(args, name), getattr(args, name, None))


if __name__ == "__main__":
    main()
