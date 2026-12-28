import os


class ConfigError(OSError):
    pass


def describe(e: OSError) -> str:
    return f"{e.errno} {e.strerror} {e.filename}"


def opened(path: str) -> str:
    try:
        with open(path) as f:
            return f.read()
    except OSError as e:
        return describe(e)


def code_of(path: str) -> int:
    try:
        os.remove(path)
    except OSError as e:
        code = e.errno
        return 1 if code is None else code
    return 0


def again(path: str) -> str:
    try:
        try:
            os.listdir(path)
        except FileNotFoundError as e:
            print(type(e).__name__, e)
            raise
    except OSError as e:
        name = e.filename
        return "" if name is None else name.upper()
    return "listed"


def made() -> None:
    for text in ["gone", ""]:
        try:
            if text == "":
                raise ConfigError("no config")
            raise OSError(text)
        except OSError as e:
            print(e.errno, e.strerror, e.filename, str(e))


def kept(path: str) -> OSError | None:
    try:
        os.makedirs(path)
    except OSError as e:
        return e
    return None


def shown() -> None:
    try:
        open("no ] such.txt")
    except OSError as err:
        print(f"{err!r} | {err} | {err.strerror}", [repr(err)])
    try:
        os.rename("missing.txt", "other.txt")
    except FileNotFoundError as err:
        print(repr(err), err)
    try:
        os.kill(2147483647, 0)
    except OSError as err:
        print(repr(err), err)
    try:
        raise OSError("[Errno 2] made up")
    except OSError as err:
        print(repr(err), err)


def main() -> None:
    print(opened("/no/such/file"))
    print(opened("/"))
    shown()
    print(code_of("/no/such/file"))
    print(again("/no/such/folder"))
    made()
    e = kept("/etc/passwd/x")
    if e is not None:
        print(e.errno is None, e.filename)
    try:
        os.listdir("it's")
    except OSError as err:
        print(err.filename, err)


if __name__ == "__main__":
    main()
