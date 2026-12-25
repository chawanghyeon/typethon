import os
import tempfile


def shells() -> None:
    print("first", flush=True)
    print(os.system("echo second"), os.waitstatus_to_exitcode(os.system("exit 3")))
    for status in (0, 256, 9, 0x117F, 1 << 40):
        try:
            print(os.waitstatus_to_exitcode(status))
        except (ValueError, OverflowError) as e:
            print(type(e).__name__, e)
    kinder = True
    try:
        kinder = os.nice(1) >= os.nice(0) - 1
    except PermissionError:
        kinder = True
    print(kinder)


def owners() -> None:
    with tempfile.TemporaryDirectory() as base:
        path = os.path.join(base, "owned")
        with open(path, "w") as f:
            f.write("x")
        os.chown(path, -1, -1)
        os.chown(path, os.getuid(), -1)
        print(os.stat(path).st_uid == os.getuid())
        try:
            os.chown(os.path.join(base, "none"), -1, -1)
        except FileNotFoundError as e:
            print(e.errno, str(e).replace(base, "BASE"))
        for uid, gid in ((-2, -1), (-1, 1 << 40)):
            try:
                os.chown(path, uid, gid)
            except OverflowError as e:
                print(e)


def sizes() -> None:
    size = os.terminal_size((80, 24))
    columns, lines = size
    print(size, size.columns, size.lines, size[0], columns * lines)
    try:
        print(os.get_terminal_size(-1))
    except OSError as e:
        print(e)


def replaced() -> None:
    nothing: list[str] = []
    try:
        os.execv("/no/such/program", ["program"])
    except FileNotFoundError as e:
        print(e)
    try:
        os.execve("/no/such/program", ("program", "x"), {"A": "1"})
    except FileNotFoundError as e:
        print(e)
    try:
        os.execvp("no-such-program-typethon", ("no-such-program-typethon",))
    except FileNotFoundError as e:
        print(e)
    try:
        os.execvpe("/no/such/program", ["program"], os.environ)
    except FileNotFoundError as e:
        print(e)
    try:
        os.execv("/bin/echo", nothing)
    except ValueError as e:
        print(e)
    try:
        os.execve("/bin/echo", [""], {})
    except ValueError as e:
        print(e)


def main() -> None:
    shells()
    owners()
    sizes()
    replaced()
    print("last", flush=True)
    os.execvpe("sh", ("sh", "-c", 'echo "$GREETING" "$0"'), {"GREETING": "hello", "PATH": "/usr/bin:/bin"})


if __name__ == "__main__":
    main()
