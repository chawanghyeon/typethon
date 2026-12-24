import os
from pathlib import Path

from dotenv import dotenv_values, find_dotenv, load_dotenv


def main() -> None:
    folder = Path(__file__).parent
    path = folder / "case.env"
    for key, value in dotenv_values(path).items():
        print(repr(key), repr(value))
    print(dotenv_values(str(path), interpolate=False)["TT_D"])
    os.environ["TT_A"] = "held"
    print(load_dotenv(path), os.environ["TT_A"], os.environ["TT_M"], "TT_F" in os.environ)
    print(load_dotenv(dotenv_path=path, override=True), os.environ["TT_A"], repr(os.environ["TT_M"]))
    print(load_dotenv(folder / "missing.env"), len(dotenv_values("missing")), len(dotenv_values("")))
    print(repr(find_dotenv("no-such-file-anywhere")), repr(find_dotenv("no-such-file", usecwd=True)))
    print(Path(find_dotenv("case.env")).name)
    try:
        find_dotenv("no-such-file-anywhere", raise_error_if_not_found=True)
    except OSError as err:
        print(err)


if __name__ == "__main__":
    main()
