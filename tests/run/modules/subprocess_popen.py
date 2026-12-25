import subprocess
import tempfile
import time
from pathlib import Path
from typing import Self

from typethon import inout


class Job:
    def __init__(self, words: list[str]) -> None:
        self.process: subprocess.Popen[str] = subprocess.Popen(words, stdout=subprocess.PIPE, text=True)

    def result(self: inout[Self]) -> str:
        out, _ = self.process.communicate()
        return out.strip()


def lines() -> None:
    script = "echo a; echo b; echo c >&2; exit 3"
    p = subprocess.Popen(["sh", "-c", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    assert p.stdout is not None
    for line in p.stdout:
        print(repr(line))
    assert p.stderr is not None
    print(repr(p.stderr.read()))
    print(p.wait(), p.returncode, p.poll(), p.args, p.pid > 0)
    first = subprocess.Popen("printf 'one\\ntwo\\nthree\\n'", shell=True, stdout=subprocess.PIPE)
    assert first.stdout is not None
    print(first.stdout.readline())
    print(first.communicate()[0])
    script = "printf '\\303\\251a\\r\\nb\\303'; sleep 0.1; printf '\\274c\\rd'"
    mixed = subprocess.Popen(script, shell=True, stdout=-1, text=True)
    if mixed.stdout is not None:
        print([mixed.stdout.read(1), mixed.stdout.readline(), mixed.stdout.read(2), mixed.stdout.read()])
    print(mixed.wait())


def pairs() -> None:
    with subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as c:
        print(c.communicate(b"hello" * 3)[0])
    print(c.returncode, c)
    big = "word " * 200000
    b = subprocess.Popen(["sh", "-c", "cat; echo done >&2"], stdin=-1, stdout=-1, stderr=-1, universal_newlines=True)
    out, err = b.communicate(big)
    print(len(out), out == big, repr(err), b)
    first = subprocess.Popen("printf 'x\\ny\\nz\\n'", shell=True, stdout=subprocess.PIPE)
    second = subprocess.Popen(["grep", "-v", "y"], stdin=first.stdout, stdout=subprocess.PIPE)
    if first.stdout is not None:
        first.stdout.close()
    print(second.communicate()[0].decode(), first.wait(), second.returncode)


def talking() -> None:
    p = subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdin is not None
    assert p.stdout is not None
    for word in ("ping", "pong"):
        p.stdin.write(word + "\n")
        p.stdin.flush()
        print(p.stdout.readline(), end="")
    p.stdin.close()
    print(repr(p.stdout.read()), p.wait())
    gone = subprocess.Popen(["true"], stdin=subprocess.PIPE)
    gone.wait()
    try:
        if gone.stdin is not None:
            gone.stdin.write(b"x" * 100000)
            gone.stdin.flush()
    except BrokenPipeError as e:
        print(e)


def ends() -> None:
    s = subprocess.Popen(["sleep", "5"])
    print(s.poll())
    try:
        s.wait(timeout=0.1)
    except subprocess.TimeoutExpired as e:
        print(e)
    s.terminate()
    print(s.wait(), s)
    s.kill()
    k = subprocess.Popen(["sleep", "5"], stdout=subprocess.PIPE, start_new_session=True)
    k.send_signal(9)
    print(k.communicate()[0], k.returncode)
    slow = subprocess.Popen(["sh", "-c", "echo early; sleep 0.4; echo late"], stdout=subprocess.PIPE, text=True)
    try:
        slow.communicate(timeout=0.1)
    except subprocess.TimeoutExpired as e:
        print(e.timeout, e.cmd)
    print(slow.communicate(timeout=5.0)[0].split())
    try:
        subprocess.Popen(["/no/such/program"])
    except FileNotFoundError as e:
        print(e)


def files() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "out.txt"
        with open(path, "w") as f:
            p = subprocess.Popen(["sh", "-c", "echo first; echo second >&2"], stdout=f, stderr=subprocess.STDOUT)
            print(p.wait())
            print(subprocess.run(["echo", "third"], stdout=f, check=True).returncode)
        print(path.read_text().split())
        with open(path, "rb") as g:
            print(subprocess.check_output(["cat"], stdin=g, text=True).split())


def main() -> None:
    lines()
    pairs()
    talking()
    ends()
    files()
    jobs = [Job(["echo", str(i)]) for i in range(3)]
    print([job.result() for job in jobs])
    time.sleep(0)


if __name__ == "__main__":
    main()
