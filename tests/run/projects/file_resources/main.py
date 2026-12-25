import importlib.resources
from importlib.resources import files

from app import store


def main() -> None:
    print(store.greeting())
    print(store.rows())
    print(files("app").joinpath("data", "greeting.txt").read_text().strip())
    print((importlib.resources.files("app.data") / "rows.csv").read_bytes())
    print(sorted(p.name for p in files("app.data").iterdir()))
    print(files("app").joinpath("missing.txt").is_file())


if __name__ == "__main__":
    main()
