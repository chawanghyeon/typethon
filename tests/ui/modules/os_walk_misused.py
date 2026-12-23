import os


def kept(top: str) -> None:
    items = os.walk(top)
    print(items)


def rebound(top: str) -> None:
    for _, dirs, _ in os.walk(top):
        dirs = [d for d in dirs if d != ".git"]


def reported(top: str) -> None:
    for root, _, files in os.walk(top, onerror=print):
        print(root, files)


def main() -> None:
    kept(".")
    rebound(".")
    reported(".")


if __name__ == "__main__":
    main()
