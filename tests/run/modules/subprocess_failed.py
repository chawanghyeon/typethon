import subprocess

SCRIPT = r"printf 'a\r\nb\rc\n'; printf 'e\r\n' >&2; exit 3"


def checked(command: str, shell: bool) -> None:
    done = subprocess.run(command, shell=shell, capture_output=True, text=True, check=False)
    try:
        done.check_returncode()
    except subprocess.CalledProcessError as e:
        print(e, repr(e.output), repr(e.stderr))


def raised() -> None:
    try:
        subprocess.run(["sh", "-c", SCRIPT], capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as e:
        print(repr(e.output), repr(e.stderr), e.returncode)
    try:
        subprocess.check_output(["sh", "-c", SCRIPT], stderr=subprocess.STDOUT, text=True)
    except subprocess.CalledProcessError as e:
        print(len(e.output.splitlines()), repr(e.output))
    try:
        subprocess.run(["printf '\\351'; exit 1"], shell=True, capture_output=True, check=True, errors="ignore")
    except subprocess.CalledProcessError as e:
        print(e, repr(e.output))
    try:
        subprocess.run(["printf '\\351'; exit 1"], shell=True, capture_output=True, check=True, text=True)
    except UnicodeDecodeError as e:
        print(e)


def main() -> None:
    checked("exit 3", True)
    checked("echo 'a b'; echo no >&2; exit 1", True)
    checked("echo fine", True)
    checked("false", False)
    print(subprocess.run("exit 4", shell=True, check=False), subprocess.run(["exit 4"], shell=True, check=False))
    raised()
    try:
        subprocess.run(["exit 5"], shell=True, check=False).check_returncode()
    except subprocess.CalledProcessError as e:
        print(e)
    with subprocess.Popen("exit 6", shell=True) as p:
        print(p.wait(), p, p.args)
    with subprocess.Popen(["exit 7"], shell=True) as p:
        print(p.wait(), p)


if __name__ == "__main__":
    main()
