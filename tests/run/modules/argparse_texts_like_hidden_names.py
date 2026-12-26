import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="named", description="ttw__text and $text")
    parser.add_argument("--prefix", default="ttw__x")
    args = parser.parse_args([])
    print(args.prefix, len(args.prefix), parser.format_help())


if __name__ == "__main__":
    main()
