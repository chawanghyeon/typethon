import io
import os

from dotenv import dotenv_values, load_dotenv


def settings(path: str) -> dict[str, str | None]:
    load_dotenv(path)
    os.environ["READY"] = "1"
    print(dotenv_values(stream=io.StringIO("A=1")))
    return dotenv_values(path, encoding="latin-1")
