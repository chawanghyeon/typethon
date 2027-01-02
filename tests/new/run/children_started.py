import os
import subprocess
import sys
from pathlib import Path


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True)


def kind(words: list[str], quiet: bool) -> int:
    return subprocess.run(words, stdout=subprocess.DEVNULL if quiet else None).returncode


def main() -> None:
    print(git("--version").stdout.split()[:2])
    print(kind(["echo", "x"], True))
    print(subprocess.run(["ls", Path("/usr/bin/true")], stdout=subprocess.PIPE).stdout)
    print(subprocess.run(["sh", "-c", "echo $A $HOME"], env={**os.environ, "A": "b"}, text=True, capture_output=True).stdout.startswith("b /"))
    print(subprocess.run(["pwd"], cwd=Path("/"), text=True, stdout=subprocess.PIPE).stdout)
    try:
        subprocess.run(["sh", "-c", "echo bad >&2; exit 2"], capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as e:
        print(e.returncode, e.stderr, e.stdout, e.output is None)
    with subprocess.Popen(["sort"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1) as p:
        assert p.stdin is not None and p.stdout is not None
        for word in ["b", "a"]:
            p.stdin.write(f"{word}\n")
        p.stdin.close()
        print([line.rstrip() for line in p.stdout])
    print(p.returncode)
    r = subprocess.run(["echo", "q"], text=False, capture_output=True)
    print(r.stdout.decode().strip(), r)
    a = subprocess.Popen(["sh", "-c", "exit 7"])
    while a.poll() is None:
        pass
    print(a.returncode, a.wait())
    print(subprocess.run(["sh", "-c", "echo $0"], executable="/bin/bash", capture_output=True, text=True).stdout)
    sys.stdout.flush()
    subprocess.run(["echo", "to my own output"], stdout=sys.stdout)
    subprocess.run("echo a; echo b | cat", shell=True, stderr=sys.stdout)
    print(subprocess.check_output("exit 0", shell=True))
    yes = subprocess.Popen(["yes"], stdout=subprocess.PIPE)
    head = subprocess.run(["head", "-1"], stdin=yes.stdout, capture_output=True, text=True)
    yes.kill()
    print(head.stdout, yes.wait(), subprocess.run(["sh", "-c", "yes | head -1"], text=True, capture_output=True))
    uncaught = subprocess.run(["true"])
    try:
        print(len(uncaught.stdout))
    except (TypeError, ValueError):
        print("not captured")
    try:
        subprocess.run([], check=True)
    except IndexError as e:
        print("IndexError", e)
    try:
        subprocess.run(["/etc/hosts"])
    except PermissionError as e:
        print(e, e.filename)


if __name__ == "__main__":
    main()
