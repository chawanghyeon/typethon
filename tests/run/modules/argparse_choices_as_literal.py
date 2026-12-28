import argparse
from dataclasses import dataclass
from typing import Literal

Style = Literal["none", "brace", "printf"]
STYLES = ("none", "brace", "printf")


@dataclass
class Filters:
    field: Literal["create", "update"] = "update"


def shown(style: Style, wide: bool) -> str:
    if style == "none":
        return "plain"
    return style.upper() if wide else style


def order(by: Literal["name", "size"] | None) -> str:
    return "as given" if by is None else f"by {by}"


def run(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="tool")
    parser.add_argument("--style", choices=STYLES, default="brace")
    parser.add_argument("--order", choices=["name", "size"])
    parser.add_argument("--output", choices=["json", "text"], required=True)
    parser.add_argument("--wide", action="store_true")
    commands = parser.add_subparsers(dest="command")
    export = commands.add_parser("export")
    export.add_argument("--since-field", choices=("create", "update"), default="update")
    args = parser.parse_args(argv)
    output: Literal["json", "text"] = args.output
    print(shown(args.style, args.wide), order(args.order), output, args.style == "printf")
    if args.command == "export":
        print(Filters(field=args.since_field))


def sized(argv: list[str]) -> str:
    parser = argparse.ArgumentParser(prog="sizes")
    parser.add_argument("--size", choices=["none", "brace"])
    parser.add_argument("--kind", choices=["create", "update"], default="create")
    args = parser.parse_args(argv)
    size = args.size
    if size is None:
        size = "medium"
    match args.kind:
        case "create":
            kind = "new"
        case "update":
            kind = "old"
        case _:
            kind = "unknown"
    return f"{size} {kind}"


def beside_texts(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="texts")
    parser.add_argument("--style", choices=["none", "brace"])
    parser.add_argument("--kind", choices=["create", "update"], default="create")
    parser.add_argument("--by", choices=["name", "size"])
    args = parser.parse_args(argv)
    print(f"style: {args.style or 'default'}", "forced" if args.kind == "update" else args.kind)
    names = [args.kind]
    names.append("other")
    counts: dict[str, int] = {}
    counts[args.kind] = 1
    counts["other"] = 2
    held = {args.kind: 1}
    held["other"] = 2
    print(names, counts, held, order(args.by or "name"))


def main() -> None:
    run(["--output", "json"])
    run(["--output=text", "--style", "printf", "--order", "size", "--wide", "export", "--since-field", "create"])
    run(["--output", "text", "--style", "none", "export"])
    print(sized([]), sized(["--size", "none", "--kind", "update"]))
    beside_texts([])
    beside_texts(["--style", "none", "--kind", "update", "--by", "size"])


if __name__ == "__main__":
    main()
