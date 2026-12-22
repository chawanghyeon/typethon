import io
from contextlib import redirect_stderr


def main() -> None:
    with redirect_stderr(io.StringIO()):
        print("x")


if __name__ == "__main__":
    main()
