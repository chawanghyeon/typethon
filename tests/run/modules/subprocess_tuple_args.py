import subprocess

GREETING: tuple[str, ...] = ("echo", "constant")


def shown(command: tuple[str, ...]) -> str:
    return subprocess.run(command, capture_output=True, text=True, check=False).stdout.strip()


def failures() -> None:
    try:
        subprocess.run(("sh", "-c", "exit 3"), check=True)
    except subprocess.CalledProcessError as e:
        print(e, e.returncode)
    done = subprocess.run(("false",), check=False)
    print(done)
    try:
        done.check_returncode()
    except subprocess.CalledProcessError as e:
        print(e)
    empty: tuple[str, ...] = ()
    try:
        subprocess.run(empty, check=False)
    except IndexError as e:
        print(e)


def main() -> None:
    print(shown(GREETING), shown(("echo", "a b", "c")), shown((*GREETING, "more")))
    print(subprocess.run(("echo", "hi"), stdout=subprocess.PIPE, check=False))
    print(subprocess.check_output(("echo", "bytes")), subprocess.check_output(args=("echo", "text"), text=True).strip())
    print(subprocess.call(("true",)), subprocess.call(("false",)), subprocess.check_call(("true",)))
    with subprocess.Popen(("cat",), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as p:
        print(p.communicate("piped")[0])
    print(p, subprocess.run(["echo", "list"], stdout=subprocess.PIPE, text=True, check=False))
    failures()


if __name__ == "__main__":
    main()
