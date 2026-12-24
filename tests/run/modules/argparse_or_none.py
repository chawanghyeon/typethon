import argparse


def cleaned(text: str) -> str | None:
    return text.strip() or None


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--file")
    args = p.parse_args([])
    print(args.file or None, cleaned(" "), cleaned("a"))
    print(p.parse_args(["--file", "q"]).file or None)


if __name__ == "__main__":
    main()
