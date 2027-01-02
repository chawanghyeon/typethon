import importlib.metadata
from importlib.resources import files


def main() -> None:
    print(importlib.metadata.version("typethon"))
    print(files("typethon"))


if __name__ == "__main__":
    main()
