import configparser
import io
import os
import tempfile


def load(path: str) -> configparser.ConfigParser:
    parser = configparser.ConfigParser()
    with open(path) as fh:
        parser.read_file(fh)
    return parser


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "app.ini")
        with open(path, "w") as out:
            out.write("[server]\nhost = example.org\nport = 80\n")
        parser = load(path)
        print(parser.get("server", "host"), parser.getint("server", "port"))
    broken = configparser.ConfigParser()
    text = io.StringIO("host = x\n")
    try:
        broken.read_file(text, "broken.ini")
    except configparser.MissingSectionHeaderError as e:
        print(e)
    again = io.StringIO("host = x\n")
    try:
        broken.read_file(again)
    except configparser.MissingSectionHeaderError as e:
        print(e)


if __name__ == "__main__":
    main()
