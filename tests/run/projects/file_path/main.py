from pathlib import Path

from tool import HERE, data_file


def main() -> None:
    print(HERE.name, HERE.is_absolute(), Path(__file__).name)
    print(Path(data_file("__init__.py")).read_text().startswith("import os"))


if __name__ == "__main__":
    main()
