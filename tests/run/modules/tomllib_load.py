import tempfile
import tomllib
from tomllib import load


def value(path: str) -> int:
    with open(path, "rb") as f:
        settings = tomllib.load(f)
    port: int = settings["server"]["port"]
    return port


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = folder + "/config.toml"
        with open(path, "wb") as out:
            out.write('name = "caf\u00e9"\r\n[server]\r\nport = 80\r\n'.encode())
        print(value(path))
        with open(path, "rb") as f:
            print(load(f))
        with open(path, "wb") as out:
            out.write(b"a = ")
        try:
            print(value(path))
        except tomllib.TOMLDecodeError as e:
            print(e)


if __name__ == "__main__":
    main()
